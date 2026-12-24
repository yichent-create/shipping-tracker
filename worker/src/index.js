// 网页报价录入：Cloudflare Worker。只能新增一行到 scraper/data/quotes/company.csv，不能删除或修改。
// 环境：GITHUB_TOKEN（Secret，细粒度令牌：仅本仓库 Contents + Actions 读写）、QUOTES_KV（KV，限流计数）。
import { csvLine, newId, validate } from './validate.js';

export const CONFIG = {
  repo: 'yichent-create/shipping-tracker',
  path: 'scraper/data/quotes/company.csv', // 写死，不受请求参数影响
  branch: 'main',
  workflow: 'scrape.yml',
  origin: 'https://yichent-create.github.io',
  maxBody: 2048,
  perIpHour: 20,
  perDay: 100,
};

const cors = () => ({
  'Access-Control-Allow-Origin': CONFIG.origin,
  'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type',
  'Vary': 'Origin',
});
const json = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json; charset=utf-8', ...cors() } });

export const todayCST = (now = Date.now()) => new Date(now + 8 * 3600e3).toISOString().slice(0, 10);

const b64decode = (b64) => new TextDecoder().decode(Uint8Array.from(atob(b64.replace(/\n/g, '')), (c) => c.charCodeAt(0)));
const b64encode = (text) => { let s = ''; for (const x of new TextEncoder().encode(text)) s += String.fromCharCode(x); return btoa(s); };

async function gh(env, method, url, body) {
  return fetch(`https://api.github.com/repos/${CONFIG.repo}${url}`, {
    method,
    headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: 'application/vnd.github+json', 'User-Agent': 'shipping-tracker-quote-worker', 'X-GitHub-Api-Version': '2022-11-28' },
    body: body ? JSON.stringify(body) : undefined,
  });
}

async function appendLine(env, line) {
  for (let attempt = 0; attempt < 4; attempt++) {
    const r = await gh(env, 'GET', `/contents/${CONFIG.path}?ref=${CONFIG.branch}`);
    if (!r.ok) throw new Error(`读取报价表失败 ${r.status}`);
    const f = await r.json();
    let text = b64decode(f.content);
    if (!text.endsWith('\n')) text += '\n';
    const put = await gh(env, 'PUT', `/contents/${CONFIG.path}`, {
      message: `网页表单新增报价（${new Date().toISOString()}）`, // 不写 IP
      content: b64encode(text + line + '\n'),
      sha: f.sha, // 防止并发覆盖
      branch: CONFIG.branch,
    });
    if (put.ok) return;
    if (put.status !== 409 && put.status !== 422) throw new Error(`写入报价表失败 ${put.status}`);
    await new Promise((res) => setTimeout(res, 300 * (attempt + 1)));
  }
  throw new Error('写入冲突，请稍后重试');
}

async function bump(env, key, ttl) {
  const n = Number((await env.QUOTES_KV.get(key)) || 0) + 1;
  await env.QUOTES_KV.put(key, String(n), { expirationTtl: ttl });
  return n;
}

export async function handle(request, env, now = Date.now()) {
  const url = new URL(request.url);
  if (request.method === 'OPTIONS') return new Response(null, { status: 204, headers: cors() });
  const today = todayCST(now);
  const dayKey = `day:${today}`;
  if (request.method === 'GET' && url.pathname === '/stats') {
    const used = Number((await env.QUOTES_KV.get(dayKey)) || 0);
    return json({ today, used, limit: CONFIG.perDay, full: used >= CONFIG.perDay });
  }
  if (request.method !== 'POST' || url.pathname !== '/quote') return json({ ok: false, error: '不支持的请求' }, 404);
  const len = Number(request.headers.get('Content-Length') || 0);
  if (len > CONFIG.maxBody) return json({ ok: false, error: '内容过长' }, 413);
  const raw = await request.text();
  if (new TextEncoder().encode(raw).length > CONFIG.maxBody) return json({ ok: false, error: '内容过长' }, 413);
  let body;
  try { body = JSON.parse(raw); } catch { return json({ ok: false, error: '请求格式错误' }, 400); }
  const v = validate(body, today);
  if (!v.ok) return json({ ok: false, error: v.error }, 400);
  if (Number((await env.QUOTES_KV.get(dayKey)) || 0) >= CONFIG.perDay) return json({ ok: false, error: `今天全站已录入 ${CONFIG.perDay} 条，达到上限，请明天再试` }, 429);
  const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
  const hour = new Date(now).toISOString().slice(0, 13);
  const ipKey = `ip:${ip}:${hour}`; // 1 小时后自动过期删除
  if (Number((await env.QUOTES_KV.get(ipKey)) || 0) >= CONFIG.perIpHour) return json({ ok: false, error: '提交太频繁，请一小时后再试' }, 429);
  const id = newId();
  try {
    await appendLine(env, csvLine(v.row, id));
  } catch (e) {
    return json({ ok: false, error: String(e.message || e) }, 502);
  }
  await bump(env, ipKey, 3600);
  await bump(env, dayKey, 2 * 86400);
  // 触发抓取工作流，几分钟内网页即可显示（失败不影响已写入的数据）
  await gh(env, 'POST', `/actions/workflows/${CONFIG.workflow}/dispatches`, { ref: CONFIG.branch }).catch(() => {});
  return json({ ok: true, id });
}

export default { fetch: (request, env) => handle(request, env) };
