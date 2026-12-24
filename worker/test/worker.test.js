// 运行：cd worker && node --test test/    （全部为虚构数据）
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { CONFIG, handle, todayCST } from '../src/index.js';
import { csvLine, validate } from '../src/validate.js';

const TODAY = '2026-12-24';
const good = () => ({ pol: 'cnsha', pod: 'DEHAM', container: '40hq', price: '1,111', currency: 'usd', carrier: '示例船司A', valid_from: '2026-12-20', valid_to: '2027-01-05', by: 'ZS', website: '' });

test('正常提交', () => {
  const v = validate(good(), TODAY);
  assert.equal(v.ok, true);
  assert.deepEqual(v.row, { pol: 'CNSHA', pod: 'DEHAM', container: '40HQ', price: '1111', currency: 'USD', carrier: '示例船司A', valid_from: '2026-12-20', valid_to: '2027-01-05', entered: TODAY, by: 'ZS' });
  assert.equal(csvLine(v.row, 'WABC'), 'CNSHA,DEHAM,40HQ,1111,USD,示例船司A,2026-12-20,2027-01-05,2026-12-24,ZS,WABC,');
});

test('字段非法', () => {
  const cases = [
    [{ pol: 'SHANGHAI' }, 'LOCODE'], [{ container: '99XX' }, '箱型'], [{ price: 'abc' }, '价格'], [{ price: '0' }, '价格'],
    [{ currency: 'US' }, '币种'], [{ valid_from: '2026/12/01' }, '日期'], [{ valid_to: '2026-02-30' }, '日期'],
    [{ valid_from: '2027-02-01' }, '晚于'], [{ valid_from: '2026-12-01', valid_to: '2026-12-10' }, '过期'],
    [{ by: '' }, '录入人'], [{ by: '1380013800' }, '手机号'], [{ carrier: 'A,B' }, '不允许的字符'],
    [{ carrier: 'x"; rm -rf /' }, '不允许的字符'], [{ carrier: '$(whoami)' }, '不允许的字符'], [{ by: '`id`' }, '不允许的字符'],
    [{ carrier: 'a\nb' }, '不允许的字符'], [{ carrier: 'X'.repeat(31) }, '30'],
  ];
  for (const [patch, msg] of cases) {
    const v = validate({ ...good(), ...patch }, TODAY);
    assert.equal(v.ok, false, JSON.stringify(patch));
    assert.match(v.error, new RegExp(msg), JSON.stringify(patch));
  }
});

test('公式注入', () => {
  for (const bad of ['=HYPERLINK("x")', '+1', '-2', '@SUM(A1)']) {
    const v = validate({ ...good(), carrier: bad }, TODAY);
    assert.equal(v.ok, false);
    assert.match(v.error, /= \+ - @/);
  }
});

test('蜜罐字段被填写', () => {
  const v = validate({ ...good(), website: 'http://spam' }, TODAY);
  assert.equal(v.ok, false);
  assert.equal(v.honeypot, true);
});

// ---- 处理流程：模拟 KV 和 GitHub API ----
function fakeEnv() {
  const kv = new Map();
  return { GITHUB_TOKEN: 'test-token', QUOTES_KV: { get: async (k) => kv.get(k) ?? null, put: async (k, v, o) => { kv.set(k, v); kv.ttl = { ...(kv.ttl || {}), [k]: o?.expirationTtl }; } }, kv };
}
function fakeGitHub(initial = '起运港,目的港,箱型,价格,币种,船公司,有效期起,有效期止,录入日期,录入人,编号,已删除\n', conflicts = 0) {
  const state = { text: initial, sha: 's0', calls: [] };
  globalThis.fetch = async (url, opt) => {
    state.calls.push([opt.method, url]);
    if (opt.method === 'GET') return new Response(JSON.stringify({ sha: state.sha, content: Buffer.from(state.text).toString('base64') }), { status: 200 });
    if (opt.method === 'PUT') {
      const b = JSON.parse(opt.body);
      assert.ok(url.endsWith(`/contents/${CONFIG.path}`));
      if (conflicts-- > 0) return new Response('{}', { status: 409 });
      assert.equal(b.sha, state.sha);
      assert.ok(!/\d+\.\d+\.\d+\.\d+/.test(b.message), '提交信息不能含 IP');
      state.text = Buffer.from(b.content, 'base64').toString('utf8');
      state.sha = 's' + state.calls.length;
      return new Response('{}', { status: 200 });
    }
    return new Response('', { status: 204 }); // workflow dispatch
  };
  return state;
}
const NOW = Date.parse('2026-12-24T02:00:00Z');
const post = (body, ip = '203.0.113.5', raw) => new Request('https://w.example/quote', { method: 'POST', body: raw ?? JSON.stringify(body), headers: { 'Content-Type': 'application/json', 'CF-Connecting-IP': ip } });

test('写入路径固定、追加一行、触发工作流、IP 计数 1 小时过期', async () => {
  const env = fakeEnv();
  const gh = fakeGitHub(undefined, 1);
  const r = await handle(post({ ...good(), path: 'docs/index.html' }), env, NOW);
  const j = await r.json();
  assert.equal(r.status, 200, JSON.stringify(j));
  assert.match(j.id, /^W[A-Z0-9]{8}$/);
  const lines = gh.text.trim().split('\n');
  assert.equal(lines.length, 2);
  assert.ok(lines[1].startsWith('CNSHA,DEHAM,40HQ,1111,USD,'));
  assert.ok(gh.calls.some(([m, u]) => m === 'POST' && u.endsWith('/actions/workflows/scrape.yml/dispatches')));
  assert.ok(gh.calls.every(([, u]) => !u.includes('docs/index.html')));
  assert.equal(env.kv.ttl['ip:203.0.113.5:2026-12-24T02'], 3600);
  assert.equal(r.headers.get('Access-Control-Allow-Origin'), 'https://yichent-create.github.io');
});

test('请求体超过 2KB', async () => {
  fakeGitHub();
  const r = await handle(post(null, undefined, JSON.stringify({ ...good(), carrier: 'x'.repeat(3000) })), fakeEnv(), NOW);
  assert.equal(r.status, 413);
});

test('超过全站每日上限 / 单个 IP 每小时上限', async () => {
  const env = fakeEnv();
  fakeGitHub();
  env.kv.set(`day:${todayCST(NOW)}`, String(CONFIG.perDay));
  let r = await handle(post(good()), env, NOW);
  assert.equal(r.status, 429);
  assert.match((await r.json()).error, /上限/);
  const s = await (await handle(new Request('https://w.example/stats'), env, NOW)).json();
  assert.equal(s.full, true);
  const env2 = fakeEnv();
  env2.kv.set('ip:198.51.100.7:2026-12-24T02', String(CONFIG.perIpHour));
  r = await handle(post(good(), '198.51.100.7'), env2, NOW);
  assert.equal(r.status, 429);
});

test('不能删除或修改：只接受 POST /quote', async () => {
  fakeGitHub();
  for (const [m, p] of [['DELETE', '/quote'], ['PUT', '/quote'], ['POST', '/delete'], ['GET', '/quote']]) {
    const r = await handle(new Request('https://w.example' + p, { method: m }), fakeEnv(), NOW);
    assert.equal(r.status, 404, m + p);
  }
});
