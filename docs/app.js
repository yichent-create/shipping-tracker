/* 航运数据看板前端：纯静态，零外部依赖（ECharts 已放在 vendor/ 目录） */
(function () {
  'use strict';
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = (v, d = 2) => (v == null || isNaN(v) ? '—' : Number(v).toLocaleString('zh-CN', { maximumFractionDigits: d }));
  const bust = () => '?t=' + Math.floor(Date.now() / 600000); // 10 分钟缓存

  let DATA = null;
  const HIST = {};
  const charts = [];

  async function j(url) {
    const r = await fetch(url + bust());
    if (!r.ok) throw new Error(url + ' ' + r.status);
    return r.json();
  }
  async function hist(name) {
    if (!(name in HIST)) HIST[name] = await j('data/history/' + name + '.json').catch(() => ({ series: {} }));
    return HIST[name];
  }

  function chg(cur, prev, pct = true) {
    if (cur == null || prev == null || prev === 0) return '';
    const d = cur - prev;
    const p = (d / prev) * 100;
    const cls = d > 0 ? 'up' : d < 0 ? 'down' : '';
    const arrow = d > 0 ? '▲' : d < 0 ? '▼' : '—';
    return `<span class="${cls}">${arrow} ${fmt(Math.abs(d))}${pct ? `（${p > 0 ? '+' : ''}${p.toFixed(1)}%）` : ''}</span>`;
  }

  /* 来源 + 抓取时间 + 是否过期 */
  // 数据期过旧提示：周更指数超过 10 天、月度准班率超过 75 天
  function periodStale(period) {
    if (!period) return '';
    const monthly = /^\d{4}-\d{2}$/.test(period);
    const d = new Date((monthly ? period + '-01' : period) + 'T00:00:00+08:00');
    const days = (Date.now() - d.getTime()) / 86400000;
    const limit = monthly ? 75 : 10;
    return days > limit ? ` <span style="color:#c98a00">● 数据期已超过 ${Math.floor(days)} 天，来源可能停更</span>` : '';
  }
  function srcLine(statusKey, url, label, period) {
    const st = (DATA.status || {})[statusKey] || {};
    let state;
    if (st.ok) state = `<span class="ok">● 正常</span>（自动定期检查）· 上次数据变化 ${esc(st.time)}`;
    else if (st.time) state = `<span class="bad">● 过期</span> 最近一次抓取失败（${esc(st.time)}），显示的是 ${esc(st.last_ok || '更早')} 的数据`;
    else state = '<span class="muted">尚未抓取</span>';
    return `<div class="muted" style="margin:-4px 0 10px">来源：<a href="${esc(url)}" target="_blank" rel="noopener">${esc(label)}</a>${period ? ' · 数据期：' + esc(period) : ''} · ${state}${statusKey.startsWith('sse') || statusKey === 'drewry' || statusKey === 'sino' ? periodStale(period) : ''}</div>`;
  }

  function lineChart(el, seriesMap, names, opts = {}) {
    if (!window.echarts || !el) return;
    const dates = [...new Set(names.flatMap((n) => Object.keys(seriesMap[n] || {})))].sort();
    const c = echarts.init(el);
    charts.push(c);
    if (dates.length === 0) {
      el.innerHTML = '<div class="empty">暂无历史数据，将从上线后逐周累积</div>';
      return;
    }
    c.setOption({
      tooltip: { trigger: 'axis' },
      legend: { type: 'scroll', top: 0 },
      grid: { left: 50, right: 16, top: 36, bottom: 30 },
      xAxis: { type: 'category', data: dates, boundaryGap: false },
      yAxis: { type: 'value', scale: true },
      series: names.map((n) => ({
        name: n, type: 'line', smooth: true, showSymbol: dates.length < 30,
        data: dates.map((d) => (seriesMap[n] || {})[d] ?? null), connectNulls: true,
      })),
      ...opts,
    });
  }

  function tableHtml(rows, opts = {}) {
    if (!rows || !rows.length) return '<div class="empty">暂无数据</div>';
    const head = rows[0];
    const body = rows.slice(1);
    const isNum = (s) => /^[-+]?[\d,]+(\.\d+)?%?$/.test(s);
    return `<div class="tablebox"><table><thead><tr>${head.map((h) => `<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${body
      .map((r) => `<tr>${r.map((c, i) => {
        let cls = isNum(c) ? 'n' : '';
        if (opts.changeCol && i === r.length - 1 && isNum(c)) cls += parseFloat(c) > 0 ? ' up' : parseFloat(c) < 0 ? ' down' : '';
        return `<td class="${cls}">${esc(c)}</td>`;
      }).join('')}</tr>`).join('')}</tbody></table></div>`;
  }

  /* ---------- 公共 ---------- */
  const PORT_CN = { CNSHA: '上海', CNSGH: '上海', CNNGB: '宁波', CNYTN: '深圳盐田', CNSHK: '深圳蛇口', CNTAO: '青岛', CNTXG: '天津', CNXMN: '厦门' };
  const ORIGINS = ['CNSHA', 'CNNGB', 'CNYTN', 'CNSHK', 'CNTAO', 'CNTXG', 'CNXMN'];
  const SHA = new Set(['CNSHA', 'CNSGH', 'CNSHG']);
  const samePort = (a, b) => a === b || (SHA.has(a) && SHA.has(b));
  let PORTNAME = {}; // LOCODE -> 中文名（基本港表）
  const pn = (c) => (PORT_CN[c] || PORTNAME[c] ? `${PORT_CN[c] || PORTNAME[c]} ${c}` : c || '');
  const dt = (s) => (s ? s.replace('T', ' ').slice(0, 16) : '—');
  const rng = (r) => (r ? `${fmt(r[0], 0)} – ${fmt(r[1], 0)}` : '<span class="muted">暂无</span>');
  const days = (r) => (r ? `${r[0]}–${r[1]} 天` : '—');
  const pct = (v) => (v == null ? '—' : `<span class="${v > 0 ? 'up' : v < 0 ? 'down' : ''}">${v > 0 ? '+' : ''}${Number(v).toFixed(1)}%</span>`);
  const provTag = (cn) => (cn === '实测' ? '<span class="tag">实测</span>' : `<span class="tag est-tag">${esc(cn || '未知')}</span>`);
  const pendingLine = (t) => `<div class="pending">· ${esc(t)}</div>`;
  const schedConfigured = () => Object.values(DATA.schedules || {}).filter((v) => v.configured);

  /* ---------- 1a. 本公司报价（人工录入的 CSV） ---------- */
  function quotesBlock(pol, pod) {
    const q = DATA.quotes;
    const head = '<div class="qhead"><b>本公司报价</b>';
    if (!q) return `${head} <span class="muted">暂无（报价表还没有生成）</span></div>`;
    const bad = q.skipped && q.skipped.length
      ? `<div class="qbad">报价表有 ${q.skipped.length} 行格式错误，未显示：${q.skipped.slice(0, 5).map((s) => `第 ${s.line} 行（${esc(s.reason)}）`).join('；')}${q.skipped.length > 5 ? ' 等' : ''}</div>` : '';
    const note = `<span class="muted">人工或网页录入，未经验证${q.latest_entry ? '，最近录入 ' + esc(q.latest_entry) : ''}，以实际询价为准</span>`;
    if (!q.rows.length) return `${head} ${note}</div><div class="muted">还没有录入报价，<a href="#quote-form-box" data-openqf="1">点这里录入报价</a>。</div>${bad}`;
    const today = new Date().toLocaleDateString('sv-SE');  // 浏览器本地日期 YYYY-MM-DD
    const ago = (d) => (Date.parse(today) - Date.parse(d)) / 86400000;
    const rows = q.rows.filter((r) => r.pol === pol && (!pod || r.pod === pod))
      .map((r) => ({ ...r, expired: r.valid_to < today, stale: ago(r.entered) > 7 }))
      .sort((a, b) => a.expired - b.expired);
    const where = `${esc(pn(pol))} → ${pod ? esc(pn(pod)) : '全部目的港'}`;
    if (!rows.length) return `${head} ${note}</div><div class="muted">${where}：暂无本公司报价，下方为国家级参考价。</div>${bad}`;
    const money = (r) => `${r.price.toLocaleString('en-US')} ${esc(r.currency)}`;
    return `${head} ${note}</div>
      <div class="tablebox"><table><thead><tr><th>航线</th><th>箱型</th><th class="n">价格</th><th>船公司</th><th>有效期</th><th>录入</th></tr></thead><tbody>${rows.slice(0, 50).map((r) =>
        `<tr${r.expired ? ' class="expired"' : ''}><td>${esc(pn(r.pol))} → ${esc(pn(r.pod))}</td><td>${esc(r.container)}</td><td class="n">${money(r)}</td><td>${esc(r.carrier || '—')}</td><td>${esc(r.valid_from)} 至 ${esc(r.valid_to)}${r.expired ? ' <span class="tag gray">已过期</span>' : ''}</td><td>${esc(r.entered)} ${esc(r.by)}${r.stale && !r.expired ? ' <span class="tag warn">录入超过 7 天</span>' : ''}</td></tr>`).join('')}</tbody></table></div>
      ${rows.length > 50 ? `<div class="muted">共 ${rows.length} 条，只显示前 50 条</div>` : ''}${bad}`;
  }

  /* ---------- 1b. 网页录入报价（Cloudflare Worker，只能新增；删除请在 GitHub 上把“已删除”列填“是”） ---------- */
  const QUOTE_API = 'https://quotes.shipping-tracker.com';
  const QUOTE_BOXES = ['20GP', '40GP', '40HQ', '45HQ', '20RF', '40RF', '40NOR', '20OT', '40OT', '20FR', '40FR', '20TK'];
  function renderQuoteForm() {
    const box = $('#quote-form-box');
    const today = new Date().toLocaleDateString('sv-SE');
    // 目的港按国家分组（国家名取自参考价数据），组内按港名
    const cname = Object.fromEntries(((DATA.sino || {}).rows || []).map((r) => [r.slug, r.name]));
    const groups = Object.entries(DATA.base_ports || {}).filter(([, l]) => l && l.length)
      .map(([slug, l]) => [cname[slug] || slug, [...l].sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'))])
      .sort((a, b) => a[0].localeCompare(b[0], 'zh-CN'));
    const d0 = new Date();
    const monthEnd = new Date(d0.getFullYear(), d0.getMonth() + 1, 0).toLocaleDateString('sv-SE');
    box.innerHTML = `<details class="qform"><summary>＋ 录入报价</summary>
      ${QUOTE_API ? '' : '<div class="qbad">录入功能还在开通中（需要先完成 Cloudflare 设置），暂时不能提交。</div>'}
      <form id="qf" autocomplete="off">
        <label>起运港 <select name="pol">${ORIGINS.map((c) => `<option value="${c}">${esc(pn(c))}</option>`).join('')}</select></label>
        <label>目的港 <select name="pod">${groups.map(([c, l]) => `<optgroup label="${esc(c)}">${l.map((p) => `<option value="${esc(p.locode)}">${esc(p.name)} ${esc(p.locode)}</option>`).join('')}</optgroup>`).join('')}</select></label>
        <label>箱型 <select name="container">${QUOTE_BOXES.map((b) => `<option>${b}</option>`).join('')}</select></label>
        <label>价格 <input name="price" inputmode="decimal" required placeholder="例如 1850" size="8"></label>
        <label>币种 <select name="currency"><option>USD</option><option>CNY</option><option>EUR</option></select></label>
        <label>船公司 <input name="carrier" maxlength="30" size="10" placeholder="可空"></label>
        <label>有效期 <input type="date" name="valid_from" required value="${today}"> 至 <input type="date" name="valid_to" required value="${monthEnd}"></label>
        <label>录入人 <input name="by" maxlength="10" size="6" required placeholder="缩写"></label>
        <input name="website" class="hp" tabindex="-1" aria-hidden="true">
        <button class="btn" ${QUOTE_API ? '' : 'disabled'}>提交</button>
      </form>
      <div id="qf-msg" class="muted">打开时会自动带入上面选中的起运港和目的港，有效期默认到本月底。提交后几分钟内显示。网页只能新增报价；如需删除或修改，请联系管理员。录入人只填缩写，不要填姓名或手机号。</div>
    </details>`;
    // 空报价提示里的链接也能展开表单（事件委托，quotesBlock 会重绘）
    document.addEventListener('click', (ev) => {
      const a = ev.target.closest && ev.target.closest('a[data-openqf]');
      if (!a) return;
      ev.preventDefault();
      const d = box.querySelector('details');
      if (!d.open) d.open = true;
      d.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    // 展开表单时带入海运区当前选择的起运港 / 目的港
    const qf = $('#qf');
    box.querySelector('details').addEventListener('toggle', (ev) => {
      if (!ev.target.open) return;
      const pol = $('#sea-pol') && $('#sea-pol').value;
      const pod = (($('#sea-pod') && $('#sea-pod').value) || '').split('|')[1];
      if (pol) qf.pol.value = pol;
      if (pod && [...qf.pod.options].some((o) => o.value === pod)) qf.pod.value = pod;
    });
    $('#qf').onsubmit = async (e) => {
      e.preventDefault();
      if (!QUOTE_API) return;
      const body = Object.fromEntries(new FormData(e.target).entries());
      const msg = $('#qf-msg');
      body.price = String(body.price || '').replace(/[,，\s]/g, '');
      if (body.valid_to && body.valid_from && body.valid_to < body.valid_from) { msg.innerHTML = '<span class="bad">有效期止早于有效期起，请检查日期</span>'; return; }
      msg.textContent = '提交中…';
      try {
        const r = await fetch(QUOTE_API + '/quote', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
        const j = await r.json();
        msg.innerHTML = j.ok ? `<span class="ok">已提交（编号 ${esc(j.id)}），几分钟后刷新页面即可看到。</span>` : `<span class="bad">未提交：${esc(j.error || r.status)}</span>`;
        if (j.ok) { const keep = { pol: qf.pol.value, pod: qf.pod.value, by: qf.by.value }; e.target.reset(); qf.pol.value = keep.pol; qf.pod.value = keep.pod; qf.by.value = keep.by; }
      } catch (err) {
        msg.innerHTML = `<span class="bad">提交失败：${esc(err.message)}。请稍后重试。</span>`;
      }
    };
    if (QUOTE_API) fetch(QUOTE_API + '/stats').then((r) => r.json()).then((s) => { if (s.full) $('#qf-msg').insertAdjacentHTML('afterbegin', `<div class="qbad">今天全站已录入 ${s.limit} 条，达到上限，请明天再试。</div>`); }).catch(() => {});
  }

  /* ---------- 1. 海运价格 ---------- */
  function renderSea() {
    const el = $('#sea-body');
    const d = DATA.sino;
    const ports = DATA.base_ports || {};
    for (const lst of Object.values(ports)) for (const p of lst) PORTNAME[p.locode] = p.name;
    if (!d) { el.innerHTML = srcLine('sino', 'https://www.sino-shipping.com/zh/lane-tracker/', 'SINO Shipping Lane Tracker') + '<div class="empty">暂无数据</div>'; return; }
    // 实测在前，再按中文名排序
    const rows = d.rows.filter((r) => r.sea_20gp || r.sea_40gp).sort((a, b) => (a.provenance_cn === '实测' ? 0 : 1) - (b.provenance_cn === '实测' ? 0 : 1) || a.name.localeCompare(b.name, 'zh-CN'));
    const bySlug = Object.fromEntries(rows.map((r) => [r.slug, r]));
    // 目的港选项：每个国家的常用基本港；没有海港的国家按国家列出
    const dests = [];
    for (const r of rows) {
      const lst = ports[r.slug];
      if (lst && lst.length) lst.forEach((p) => dests.push({ v: `${r.slug}|${p.locode}`, slug: r.slug, country: r.name, port: p.name, code: p.locode }));
      else dests.push({ v: `${r.slug}|`, slug: r.slug, country: r.name, port: '', code: '' });
    }
    const routes = schedConfigured().flatMap((v) => v.routes || []);
    el.innerHTML = `
      <div class="notice"><b>本公司报价</b>：我们自己录入的报价。<b>国家级参考价</b>：货代 SINO Shipping 每月公布的“中国 → 目的国”价格区间，国内各港相同，不是船公司报价，只供参考，实际以询价为准。</div>
      ${srcLine('sino', d.page, 'SINO Shipping Lane Tracker', d.month)}
      <div class="toolbar">
        <label>起运港 <select id="sea-pol">${ORIGINS.map((c) => `<option value="${c}">${esc(pn(c))}</option>`).join('')}</select></label>
        <label>目的港 <select id="sea-pod"></select></label>
        <input id="sea-q" placeholder="搜港口或国家，如 汉堡、DEHAM">
        <label><input type="checkbox" id="sea-measured"> 只看实测</label>
      </div>
      <div class="muted" style="margin:-4px 0 8px">起运港用于筛选本公司报价和"直达 / 中转"船期，不影响下方国家级参考价。</div>
      <div id="sea-quotes" class="quotes"></div>
      <div id="quote-form-box"></div>
      <div class="qhead"><b>国家级参考价</b> <span class="muted">SINO Shipping 月度基准</span></div>
      <div id="sea-result"></div>
      <div class="muted" style="margin-top:8px">许可（原文）：${esc(d.license)}</div>`;
    const fillSelect = () => {
      const q = $('#sea-q').value.trim().toLowerCase();
      const only = $('#sea-measured').checked;
      const cur = $('#sea-pod').value;
      const list = dests.filter((x) => (!q || `${x.country} ${x.port} ${x.code} ${x.slug}`.toLowerCase().includes(q)) && (!only || bySlug[x.slug].provenance_cn === '实测'));
      const groups = {};
      list.forEach((x) => (groups[x.country] = groups[x.country] || []).push(x));
      $('#sea-pod').innerHTML = `<option value="">全部（${list.length}）</option>` + Object.entries(groups).map(([c, xs]) =>
        `<optgroup label="${esc(c)}">${xs.map((x) => `<option value="${esc(x.v)}"${x.v === cur ? ' selected' : ''}>${x.code ? `${esc(x.port)} ${esc(x.code)}` : `${esc(c)}（内陆国 / 无常用基本港）`}</option>`).join('')}</optgroup>`).join('');
      return list;
    };
    const transit = (pol, pod) => {
      if (!pod) return '';
      if (!schedConfigured().length) return '<span class="muted">暂无该航线的船期数据</span>';
      const rs = routes.filter((r) => samePort(r.pol, pol) && samePort(r.pod, pod));
      if (!rs.length) return '<span class="muted">已开通的船公司暂无该航线船期</span>';
      return rs.slice(0, 4).map((r) => `${dt(r.departure).slice(0, 10)} 开：${r.transshipments === 0 ? '直达' : '中转 ' + esc((r.via || []).map(pn).join('、'))}（${esc(r.carrier)}，${r.transit_days ?? '—'} 天）`).join('<br>');
    };
    const draw = () => {
      const list = fillSelect();
      const v = $('#sea-pod').value;
      const pol = $('#sea-pol').value;
      $('#sea-quotes').innerHTML = quotesBlock(pol, v ? v.split('|')[1] : '');
      if (v) {
        const x = dests.find((y) => y.v === v);
        const r = bySlug[x.slug];
        const est = r.provenance_cn !== '实测';
        $('#sea-result').innerHTML = `<div class="result${est ? ' est' : ''}">
          <div class="rt">${esc(pn(pol))} → ${x.code ? `${esc(x.port)} ${esc(x.code)}` : esc(x.country)}（${esc(x.country)}） ${provTag(r.provenance_cn)}</div>
          <div class="rgrid">
            <div><div class="l">20GP（美元/箱）</div><div class="v">${rng(r.sea_20gp)}</div><div class="muted">环比 ${pct(r.mom_20gp)}</div></div>
            <div><div class="l">40GP（美元/箱）</div><div class="v">${rng(r.sea_40gp)}</div><div class="muted">环比 ${pct(r.mom_40gp)}</div></div>
            <div><div class="l">大约航程</div><div class="v">${days(r.transit_sea)}</div><div class="muted">沿用上月数据</div></div>
            <div><div class="l">有效期</div><div class="v sm">${esc(d.month)} 月度基准价</div><div class="muted">非确定报价</div></div>
          </div>
          <div class="rline"><span class="l">直达 / 中转：</span>${x.code ? transit(pol, x.code) : '<span class="muted">内陆国，需经邻国港口中转</span>'}</div>
          <div class="muted">价格为中国→${esc(x.country)}国家级统一基准，未分港口。${est ? '该国本月为"推算"数据（无实测），仅供参考。' : ''}</div></div>`;
        return;
      }
      const slugs = [...new Set(list.map((x) => x.slug))];
      $('#sea-result').innerHTML = slugs.length ? `<div class="tablebox wide-only"><table><thead><tr><th>目的国</th><th>常用基本港</th><th class="n">20GP</th><th class="n">40GP</th><th class="n">大约航程</th><th>数据性质</th></tr></thead><tbody>${slugs.map((s) => {
        const r = bySlug[s];
        const ps = (ports[s] || []).map((p) => `${p.name} ${p.locode}`).join('、') || '内陆国 / 无常用基本港';
        return `<tr${r.provenance_cn === '实测' ? '' : ' class="est"'}><td>${esc(r.name)}</td><td>${esc(ps)}</td><td class="n">${rng(r.sea_20gp)}</td><td class="n">${rng(r.sea_40gp)}</td><td class="n">${days(r.transit_sea)}</td><td>${provTag(r.provenance_cn)}</td></tr>`;
      }).join('')}</tbody></table></div><div class="cards">${slugs.map((s) => {
        const r = bySlug[s];
        const ps = (ports[s] || []).map((p) => `${p.name} ${p.locode}`).join('、') || '内陆国 / 无常用基本港';
        return `<div class="pcard${r.provenance_cn === '实测' ? '' : ' est'}"><div class="pc1"><b>${esc(r.name)}</b> ${provTag(r.provenance_cn)}</div><div class="pc2"><span>20GP <b>${rng(r.sea_20gp)}</b></span><span>40GP <b>${rng(r.sea_40gp)}</b></span></div><div class="pc3">航程 ${days(r.transit_sea)} · ${esc(ps)}</div></div>`;
      }).join('')}${slugs.length > 20 ? `<button class="btn ghost more-cards" type="button">展开全部 ${slugs.length} 个国家</button>` : ''}</div><div class="muted" style="margin-top:6px">单位：美元/箱；有效期：${esc(d.month)} 月度基准价，非确定报价。灰色斜体为推算数据。</div>` : '<div class="empty">没有符合条件的目的港</div>';
    };
    $('#sea-result').addEventListener('click', (ev) => {
      const b = ev.target.closest('.more-cards');
      if (!b) return;
      b.parentElement.classList.add('all');
      b.remove();
    });
    renderQuoteForm(draw);
    $('#sea-q').oninput = draw;
    $('#sea-measured').onchange = draw;
    $('#sea-pod').onchange = draw;
    $('#sea-pol').onchange = draw;
    draw();
  }

  /* ---------- 2. 空运价格 ---------- */
  function kplLine() {
    const k = DATA.kpl;
    if (!k) return pendingLine('航司报价：kplsha.com 运价表尚未抓取。');
    return `<div style="margin-top:10px">${srcLine('kpl', k.url, 'kplsha.com 运价表（第三方货代公开报价）', '')}<div class="muted" style="margin-top:-6px">航司报价共 ${k.total} 条，覆盖 ${Object.keys(k.by_pod || {}).length} 个目的地；页面未注明币种，以询价为准。</div></div>`;
  }
  function kplBlock(iata) {
    const k = DATA.kpl;
    if (!k) return '';
    const g = (k.by_pod || {})[iata];
    if (!g) return `<div class="result"><div class="rline"><span class="l">航司报价（kplsha.com）：</span>该运价表暂无 PVG → ${esc(iata)} 的报价。</div></div>`;
    let html = `<div class="result"><div class="rt">航司报价（kplsha.com 运价表） <span class="muted">抓取于 ${esc(k.fetched)}，未注明币种</span></div>
      <div class="rline"><span class="l">报价条数：</span>${g.count} 条　<span class="l">航司：</span>${esc(g.airlines.join('、'))}</div>
      <div class="rline"><span class="l">时效：</span>${esc(g.transit.join('、'))}　<span class="l">生效日期：</span>${esc(g.effective.join('、'))}</div>`;
    if (k.publish_prices && g.rows) {
      html += `<div class="tablebox"><table><thead><tr><th>航司</th><th>班期</th><th>时效</th>${['45', '100', '300', '500', '1000', '2000'].map((b) => `<th class="n">+${b}kg</th>`).join('')}<th>生效</th><th>备注</th></tr></thead><tbody>${g.rows.map((x) => `<tr><td>${esc(x.airline)}</td><td>${esc(x.frequency)}</td><td>${esc(x.transit)}</td>${['45', '100', '300', '500', '1000', '2000'].map((b) => `<td class="n">${x.rates[b] == null ? '—' : fmt(x.rates[b])}</td>`).join('')}<td>${esc(x.effective)}</td><td>${esc(x.remark)}</td></tr>`).join('')}</tbody></table></div>`;
    } else {
      html += `<div class="muted">具体价格：需该货代同意后才在本站公开，可先到 <a href="${esc(k.url)}" target="_blank" rel="noopener">来源网页</a> 查看。</div>`;
    }
    return html + '</div>';
  }

  async function renderAir() {
    const el = $('#air-body');
    const d = DATA.sino;
    const aps = await j('data/airports.json').catch(() => []);
    const czh = {};
    (d ? d.rows : []).forEach((r) => (czh[r.slug] = r));
    el.innerHTML = `
      ${d ? srcLine('sino', d.page, 'SINO Shipping Lane Tracker', d.month) : ''}
      <div class="toolbar">
        <label>起运地 <span class="fixed">PVG 上海浦东国际机场</span></label>
        <input id="air-q" placeholder="城市、国家或三字码，如 法兰克福、LAX">
        <label>目的地 <select id="air-dest"></select></label>
      </div>
      <div id="air-result"></div>
      ${kplLine()}
      <div class="muted">机场数据：OurAirports（公共领域），${aps.length} 个国际大型机场（不含中国境内）。</div>`;
    if (!aps.length) { $('#air-result').innerHTML = '<div class="empty">机场列表尚未生成，下一次自动抓取后显示</div>'; return; }
    const hasAir = (a) => czh[a.country] && czh[a.country].air_perkg != null;
    const label = (a) => `${a.iata} ${a.city_zh || a.city}${a.city_zh && a.city ? ' ' + a.city : ''}（${(czh[a.country] || {}).name || a.iso}${hasAir(a) ? '' : '，无报价'}）`;
    const fill = () => {
      const q = $('#air-q').value.trim().toLowerCase();
      const cur = $('#air-dest').value;
      const list = aps.filter((a) => !q || `${a.iata} ${a.city_zh} ${a.city} ${a.name} ${(czh[a.country] || {}).name || ''} ${a.country}`.toLowerCase().includes(q));
      $('#air-dest').innerHTML = `<option value="">请选择目的地（${list.length}）</option>` + list.slice(0, 400).map((a) => `<option value="${a.iata}"${a.iata === cur ? ' selected' : ''}>${esc(label(a))}</option>`).join('');
      if (list.length === 1) $('#air-dest').value = list[0].iata;
    };
    const draw = () => {
      const code = $('#air-dest').value;
      const a = aps.find((x) => x.iata === code);
      if (!a) { $('#air-result').innerHTML = '<div class="muted hint">↑ 在上面搜城市或机场代码（例如 法兰克福、LAX），选好目的地后显示空运基准价和航司报价。</div>'; return; }
      const r = czh[a.country];
      const has = r && r.air_perkg != null;
      const est = has && r.provenance_air_cn !== '实测';
      $('#air-result').innerHTML = `<div class="result${est ? ' est' : ''}">
        <div class="rt">PVG 上海浦东 → ${esc(a.iata)} ${esc(a.name)}${has ? ' ' + provTag(r.provenance_air_cn) : ''}</div>
        ${has ? `<div class="rgrid">
          <div><div class="l">空运价格（美元/公斤）</div><div class="v">${fmt(r.air_perkg)}</div><div class="muted">国家级基准，非该机场报价</div></div>
          <div><div class="l">大约时效</div><div class="v">${days(r.transit_air)}</div></div>
          <div><div class="l">环比</div><div class="v">${pct(r.mom_air)}</div></div>
          <div><div class="l">有效期</div><div class="v sm">${esc(d.month)} 月度基准价</div><div class="muted">非确定报价</div></div>
        </div>` : `<div class="muted">该国家/地区暂无空运基准价。</div>`}
        <div class="muted">城市：${esc(a.city_zh || '')} ${esc(a.city)}；国家/地区：${esc((r || {}).name || a.iso)}。</div></div>` + kplBlock(a.iata);
    };
    $('#air-q').oninput = () => { fill(); draw(); };
    $('#air-dest').onchange = draw;
    fill();
    draw();
  }

  /* ---------- 3. 船名查询 ---------- */
  function renderVessel() {
    const el = $('#vessel-body');
    const conf = schedConfigured();
    const calls = conf.flatMap((v) => v.port_calls || []);
    el.innerHTML = `
      <div class="toolbar"><input id="ves-q" placeholder="输入船名，如 EVER GIVEN"><button id="ves-go" class="btn">查询</button></div>
      <div id="ves-result"></div>
      <div class="muted">船舶实时位置请到 <a href="https://www.shipxy.com/" target="_blank" rel="noopener" data-vcopy="1">船讯网</a> 或 <a href="https://www.weiyun001.com/shipLocate" target="_blank" rel="noopener" data-vcopy="1">维运网 · 船舶定位</a> 查看：点查询后船名会自动复制，到那里粘贴即可（第三方网站，本站只提供链接）。</div>
`;
    const copyName = (name) => {
      if (!name || !(navigator.clipboard && window.isSecureContext)) return Promise.resolve(false);
      return navigator.clipboard.writeText(name).then(() => true, () => false);
    };
    el.querySelectorAll('a[data-vcopy]').forEach((a) => { a.onclick = () => { copyName($('#ves-q').value.trim()); }; });
    const go = () => {
      const q = $('#ves-q').value.trim().toLowerCase();
      if (!q) { $('#ves-result').innerHTML = ''; return; }
      const raw = $('#ves-q').value.trim();
      const shipxy = (ok) => `<div class="rline">${ok ? `<span class="ok">已复制船名 ${esc(raw)}</span>，` : ''}到 <a href="https://www.shipxy.com/" target="_blank" rel="noopener">船讯网</a> 或 <a href="https://www.weiyun001.com/shipLocate" target="_blank" rel="noopener">维运网 · 船舶定位</a> 粘贴船名即可看到实时位置。</div>`;
      if (!conf.length) { copyName(raw).then((ok) => { $('#ves-result').innerHTML = `<div class="result">本站还没有接入船期数据。${shipxy(ok)}</div>`; }); return; }
      const rows = calls.filter((c) => (c.vessel || '').toLowerCase().includes(q)).sort((a, b) => String(a.eta).localeCompare(String(b.eta)));
      $('#ves-result').innerHTML = rows.length
        ? `<div class="tablebox"><table><thead><tr><th>船名</th><th>港口</th><th>靠泊码头</th><th>预计到港</th><th>预计离港</th><th>航次</th><th>船公司</th></tr></thead><tbody>${rows.map((c) => `<tr><td>${esc(c.vessel)}</td><td>${esc(pn(c.port))}</td><td>${esc(c.terminal || '—')}${c.area ? ` <span class="tag">${esc(c.area)}</span>` : ''}</td><td>${dt(c.eta)}</td><td>${dt(c.etd)}</td><td>${esc(c.voyage_out || c.voyage_in || '—')}</td><td>${esc(c.carrier)}</td></tr>`).join('')}</tbody></table></div>`
        : `<div class="muted">已开通的船公司（${esc(conf.map((v) => v.carrier || '').filter(Boolean).join('、') || '马士基')}）未来 ${esc((DATA.config || {}).port_days || 7)} 天船期中没有找到该船。</div>`;
    };
    $('#ves-go').onclick = go;
    $('#ves-q').onkeydown = (e) => { if (e.key === 'Enter') go(); };
  }

  /* ---------- 4. 通关查询 ---------- */
  const CARRIERS = {
    Maersk: ['马士基 Maersk', 'https://www.maersk.com/'], MSC: ['地中海航运 MSC', 'https://www.msc.com/'],
    CMA: ['达飞 CMA CGM', 'https://www.cma-cgm.com/'], COSCO: ['中远海运 COSCO', 'https://lines.coscoshipping.com/'],
    OOCL: ['东方海外 OOCL', 'https://www.oocl.com/'], EMC: ['长荣 Evergreen', 'https://www.evergreen-line.com/'],
    HL: ['赫伯罗特 Hapag-Lloyd', 'https://www.hapag-lloyd.com/'], ONE: ['海洋网联 ONE', 'https://www.one-line.com/'],
    YML: ['阳明 Yang Ming', 'https://www.yangming.com/'], ZIM: ['以星 ZIM', 'https://www.zim.com/'], HMM: ['现代商船 HMM', 'https://www.hmm21.com/'],
    SITC: ['海丰国际 SITC', 'https://www.sitcline.com/'],
  };
  // 箱主代码 / 提单 SCAC 前缀 -> 船公司
  const PREFIX = { MSKU: 'Maersk', MRKU: 'Maersk', MRSU: 'Maersk', MAEU: 'Maersk', SUDU: 'Maersk', MSCU: 'MSC', MEDU: 'MSC', CMAU: 'CMA', CGMU: 'CMA', APZU: 'CMA', CMDU: 'CMA', COSU: 'COSCO', CBHU: 'COSCO', CCLU: 'COSCO', CSNU: 'COSCO', OOLU: 'OOCL', OOCU: 'OOCL', EGLV: 'EMC', EGHU: 'EMC', EMCU: 'EMC', EISU: 'EMC', HLXU: 'HL', HLBU: 'HL', HLCU: 'HL', ONEY: 'ONE', ONEU: 'ONE', YMLU: 'YML', YMMU: 'YML', ZIMU: 'ZIM', HDMU: 'HMM', SITU: 'SITC', SITG: 'SITC' };  // SITG：海丰提单号常见开头（按 Tang 提供的样例）
  function iso6346ok(no) {
    if (!/^[A-Z]{3}[UJZ]\d{7}$/.test(no)) return false;
    const val = (ch) => { if (/\d/.test(ch)) return +ch; let v = 10 + ch.charCodeAt(0) - 65; v += Math.floor((v - 1) / 10); return v; }; // 跳过 11 的倍数
    let sum = 0;
    for (let i = 0; i < 10; i++) sum += val(no[i]) * 2 ** i;
    return (sum % 11) % 10 === +no[10];
  }
  const SW_QSP = 'https://swapp.singlewindow.cn/qspserver/sw/qsp/query/view/export?ngBasePath=https://swapp.singlewindow.cn:443/qspserver/';
  const CUS_TGLZZT = 'https://online.customs.gov.cn/ociswebserver/pages/tglzzt/index.html'; // 海关总署政务服务平台·通关流转状态（报关单号 + 图片验证码，无需登录）
  function renderCustoms() {
    const el = $('#customs-body');
    el.innerHTML = `
      <div class="toolbar">
        <label><select id="cus-type"><option value="ctn">箱号</option><option value="bl">提单号</option><option value="dec">报关单号</option></select></label>
        <input id="cus-no" placeholder="箱号 / 提单号 / 报关单号">
        <button id="cus-go" class="btn">查询</button>
      </div>
      <div class="muted" style="margin:-4px 0 8px">号码只在你的浏览器里处理，不会上传到任何服务器。点下方链接时会自动复制号码，到官方网站直接粘贴即可；单一窗口的滑块验证、海关总署的图片验证码都需要你自己完成（本站不能代做）。</div>
      <div id="cus-result"></div>
      <div id="cus-copied" class="muted"></div>`;
    const go = () => {
      const type = $('#cus-type').value;
      const no = $('#cus-no').value.trim().toUpperCase().replace(/[\s-]/g, '');
      if (!no) { $('#cus-result').innerHTML = ''; return; }
      const notes = [];
      const A = (href, text) => `<a href="${href}" target="_blank" rel="noopener" data-copy="1">${text}</a>`;
      if (type === 'dec') {
        const ok = /^\d{18}$/.test(no);
        $('#cus-result').innerHTML = `<div class="result">${ok
          ? `<div class="rline"><span class="l">去官方查询（点链接会自动复制报关单号 ${esc(no)}）：</span><br>· ${A(CUS_TGLZZT, '海关总署 · 通关流转状态')}（粘贴报关单号，自己输入图片验证码即可，不用登录）<br>· ${A(SW_QSP, '单一窗口 · 通关全流程状态查询')}（也能按报关单号查，需要自己完成滑块验证）</div>`
          : `<div class="bad">报关单号应为 18 位数字（现在是 ${no.length} 位${/\D/.test(no) ? '，含有非数字字符' : ''}），请核对</div>`}</div>`;
        $('#cus-copied').textContent = '';
        $('#cus-result').querySelectorAll('a[data-copy]').forEach((a) => { a.onclick = () => copyNo(no); });
        return;
      }
      if (type === 'ctn') notes.push(iso6346ok(no) ? '<span class="ok">箱号格式和校验位正确</span>' : '<span class="bad">箱号格式或校验位不正确，请核对（标准格式：4 个字母 + 7 位数字）</span>');
      const c = CARRIERS[PREFIX[no.slice(0, 4)]];
      const links = [];
      if (c) links.push(`${A(c[1], esc(c[0]) + ' 官网')}（首页"货物追踪 / Tracking"）`);
      links.push(`${A('https://tracking.4portun.com/', '四港物流宝')}（可按箱号或提单号查海放 / 码放 / 装船 / 靠泊）`);
      links.push(`${A(SW_QSP, '单一窗口 · 通关全流程状态查询')}（支持进口 / 出口，可只填提单号或报关单号；查询时需要自己完成滑块验证；不能按箱号查询${type === 'ctn' ? '。请先在船公司官网用箱号查到提单号，再到单一窗口查询' : ''}）`);
      $('#cus-result').innerHTML = `<div class="result">${notes.map((n) => `<div>${n}</div>`).join('')}
        <div>${c ? `按号码前缀判断船公司：<b>${esc(c[0])}</b>` : '无法从前缀判断船公司，请到对应船公司官网查询。'}</div>
        <div class="rline"><span class="l">去官方查询（点链接会自动复制号码 ${esc(no)}）：</span><br>${links.map((l) => '· ' + l).join('<br>')}</div></div>`;
      $('#cus-copied').textContent = '';
      $('#cus-result').querySelectorAll('a[data-copy]').forEach((a) => { a.onclick = () => copyNo(no); });
    };
    const copyNo = (no) => {
      const done = (ok) => { $('#cus-copied').innerHTML = ok ? `<span class="ok">已复制 ${esc(no)}，到打开的网站里粘贴（Ctrl+V）即可</span>` : `复制失败，请手动复制：${esc(no)}`; };
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(no).then(() => done(true), () => done(false));
      else done(false);
    };
    // 按输入自动切换类型；用户手动改过下拉框后不再自动切换（直到清空输入）
    let manual = false;
    $('#cus-type').onchange = () => { manual = true; };
    $('#cus-no').oninput = () => {
      const t = window.ST.guessCusType($('#cus-no').value);
      if (!t) { manual = false; return; }
      if (!manual) $('#cus-type').value = t;
    };
    $('#cus-go').onclick = go;
    $('#cus-no').onkeydown = (e) => { if (e.key === 'Enter') go(); };
  }

  /* ---------- 税率查询：税率来自《进出口税则（2026）》官方原件（离线数据，点查询时才加载） ---------- */
  const YMT = 'https://www.yunmaotong.net';
  const HS = { index: null, ch: {} };
  const hsJson = async (path) => { const r = await fetch(path, { cache: 'no-cache' }); if (!r.ok) throw new Error(`${path} ${r.status}`); return r.json(); };
  const hsIndex = async () => (HS.index = HS.index || await hsJson('data/hs/index.json'));
  const hsChapter = async (ch) => (HS.ch[ch] = HS.ch[ch] || await hsJson(`data/hs/ch/${ch}.json`));
  const pctTxt = (r) => (r == null || r === '' ? '' : `${esc(r)}%`);
  function rateCell(x) {
    if (!x) return '—';
    const parts = [];
    if (x.rate != null) parts.push(pctTxt(x.rate));
    if (x.provisional != null) parts.push(`<b>暂定 ${pctTxt(x.provisional)}</b>`);
    if (x.notes) parts.push(...x.notes.map((n) => `<span class="muted">${esc(n)}</span>`));
    return parts.join('<br>') || '—';
  }
  const LKC = 'https://www.likecha.com/tools';
  function ymtLinks(code10, code8) {
    // 立刻查：不登录可看完整申报要素和监管条件；其《法律声明》禁止未经书面同意转载，但官方提供免费查询框（提交到其网站），所以本站只做跳转链接
    const ok10 = /^\d{10}$/.test(code10 || '');
    const ok8 = /^\d{8}$/.test(code8 || '');
    let lk;
    if (ok10) lk = `<a href="${LKC}/hscode/${code10}.html" target="_blank" rel="noopener">立刻查 · ${code10} 申报要素和监管条件</a>（不用登录）。如果打开后是空白，说明这个 10 位编码在 2026 年已不存在，请点 <a href="${LKC}/hscode.html?code=${code8}&name=" target="_blank" rel="noopener">按 ${code8} 列出现行 10 位编码</a> 重新选择`;
    else if (ok8) lk = `<a href="${LKC}/hscode.html?code=${code8}&name=" target="_blank" rel="noopener">立刻查 · ${code8} 下的 10 位编码</a>（不用登录），在列表里点“申报要素 · 查看”`;
    else lk = `<a href="${LKC}/hscode.html" target="_blank" rel="noopener">立刻查 · HS 编码查询</a>（不用登录）`;
    const y = code10 ? `<a href="${YMT}/hsCode/details?hs=${code10}&tn=${code8}" target="_blank" rel="noopener">云贸通</a>` : `<a href="${YMT}/IntelligentClassification" target="_blank" rel="noopener">云贸通</a>`;
    return `<div class="rline"><span class="l">申报要素、监管条件：</span>${lk}。<br><span class="muted">立刻查（苏州立刻电子商务）、${y}（备用，需登录）都是第三方平台，内容版权归各平台，本站只提供链接、不复制其内容；以海关最新规定为准。</span></div>`;
  }
  function hsCard(it, meta, code10) {
    const agr = it.agreements.length ? `<table class="mini"><tbody>${it.agreements.map((a) => `<tr><td class="n">${rateCell(a)}</td><td>${esc(a.parties)}</td></tr>`).join('')}</tbody></table>` : '—';
    const exs = (it.ex || []).map((x) => `<div>· ex：${esc(x.name)}　${rateCell(x)}</div>`).join('');
    const exp = (it.export || []).map((x) => `<div>${x.ex ? 'ex：' + esc(x.name) + '　' : ''}${rateCell(x)}</div>`).join('') || '<span class="muted">税则未列出口税率（不征出口关税）</span>';
    return `<div class="result">
      <div class="rt">${esc(it.code.slice(0, 4))}.${esc(it.code.slice(4))}　${esc(it.name)}</div>
      <div class="muted" style="margin:-6px 0 8px">${it.path.map(esc).join(' › ')}</div>
      <div class="tablebox"><table><tbody>
        <tr><th>最惠国税率</th><td>${rateCell(it.mfn)}${exs ? `<div class="muted" style="margin-top:4px">部分商品暂定税率：</div>${exs}` : ''}</td></tr>
        <tr><th>协定税率</th><td>${agr}</td></tr>
        <tr><th>特惠税率</th><td>${it.special ? `${rateCell(it.special)}　${esc(it.special.parties)}` : '—'}</td></tr>
        <tr><th>普通税率</th><td>${rateCell(it.general)}</td></tr>
        <tr><th>出口税率</th><td>${exp}</td></tr>
      </tbody></table></div>
      ${ymtLinks(code10, it.code)}
      <div class="muted">来源：<a href="${esc(meta.source_page || meta.source_url)}" target="_blank" rel="noopener">${esc(meta.source)}</a>（财政部关税司公告页，原件 PDF 约 70MB，在公告页底部的附件里下载），${esc(meta.version)} 起实施。税则按 8 位税号列税率，海关申报用 10 位编码：同一个 8 位税号下，不同 10 位编码可能适用不同的暂定税率或出口税率，以 10 位编码对应的海关规定为准。暂定税率年中可能调整，以海关最新公告为准。</div>
    </div>`;
  }
  function renderHs() {
    const el = $('#hs-body');
    el.innerHTML = `
      <div class="toolbar">
        <input id="hs-q" placeholder="编码或品名，如 3926909090、塑料">
        <button id="hs-go" class="btn">查询</button>
      </div>
      <div class="muted" style="margin:-4px 0 8px">输入商品编码或中文品名，显示《进出口税则（2026）》里的进口、出口税率（8 位税号）。申报要素和监管条件点结果下方的“立刻查”链接查看（第三方网站，不用登录）。</div>
      <div id="hs-result"></div>`;
    const out = (h) => { $('#hs-result').innerHTML = h; };
    const showCode = async (code) => {
      const c8 = code.slice(0, 8);
      out('<div class="empty">加载中…</div>');
      let d;
      try { d = await hsChapter(c8.slice(0, 2)); } catch (e) { out(`<div class="empty">没有第 ${esc(c8.slice(0, 2))} 章的数据（${esc(e.message)}）</div>`); return; }
      const it = d.items[c8];
      if (!it) {
        const near = Object.keys(d.items).filter((k) => k.startsWith(c8.slice(0, 6))).slice(0, 20);
        out(`<div class="result"><div>税则里没有 ${esc(c8)} 这个 8 位税号。</div>${near.length ? `<div class="rline">同一子目下的税号：${near.map((k) => `<a href="#" data-hs="${k}">${k}</a>`).join('、')}</div>` : ''}${ymtLinks('', c8)}</div>`);
        bind();
        return;
      }
      out(hsCard(it, d.meta, code.length === 10 ? code : ''));
    };
    const showName = async (q) => {
      out('<div class="empty">加载中…</div>');
      const idx = await hsIndex();
      const hits = window.ST.hsRank(idx, q);
      if (!hits.length) { out(`<div class="result">税则里没有找到包含“${esc(q)}”的商品名称。${ymtLinks('', '')}</div>`); return; }
      out(`<div class="muted">找到 ${hits.length} 个税号${hits.length > 50 ? '，只显示最相关的前 50 个，可输入更具体的名称' : ''}（按相关程度排序：品名或品目标题含关键词的在前，同一章的排在一起）${(window.ST.SYN[q] || []).length ? `；已按税则用词“${esc(window.ST.SYN[q].join('、'))}”一并搜索` : ''}：</div>
        <div class="tablebox"><table><tbody>${hits.slice(0, 50).map(([c, n, p]) => `<tr><td><a href="#" data-hs="${c}">${c.slice(0, 4)}.${c.slice(4)}</a></td><td>${esc(n)}</td><td class="muted">${esc(p)}</td></tr>`).join('')}</tbody></table></div>`);
      bind();
    };
    const showPrefix = async (pre) => {
      out('<div class="empty">加载中…</div>');
      const idx = await hsIndex();
      const hits = idx.items.filter(([c]) => c.startsWith(pre));
      const head = (idx.headings || {})[pre.slice(0, 4)];
      if (!hits.length) { out(`<div class="result">税则里没有以 ${esc(pre)} 开头的税号，请核对。</div>`); return; }
      out(`<div class="muted">${esc(pre.length > 4 ? pre.slice(0, 4) + '.' + pre.slice(4) : pre)}${head ? '（品目：' + esc(head) + '）' : ''}：共 ${hits.length} 个 8 位税号，点编码看税率和申报要素链接：</div>
        <div class="tablebox"><table><tbody>${hits.map(([c, n, p]) => `<tr><td><a href="#" data-hs="${c}">${c.slice(0, 4)}.${c.slice(4)}</a></td><td>${esc(n)}</td><td class="muted">${esc(p)}</td></tr>`).join('')}</tbody></table></div>`);
      bind();
    };
    const bind = () => $('#hs-result').querySelectorAll('a[data-hs]').forEach((a) => { a.onclick = (e) => { e.preventDefault(); $('#hs-q').value = a.dataset.hs; showCode(a.dataset.hs); }; });
    const go = () => {
      const raw = $('#hs-q').value.trim();
      const code = raw.replace(/[\s.]/g, '');
      if (!raw) { out(''); return; }
      if (/^\d+$/.test(code)) {
        if (code.length === 8 || code.length === 10) showCode(code);
        else if (code.length === 4 || code.length === 6) showPrefix(code).catch((e) => out(`<div class="empty">加载失败：${esc(e.message)}</div>`));
        else out(`<div class="result"><div class="bad">请输入 4、6、8 或 10 位商品编码（现在是 ${code.length} 位）</div></div>`);
      } else showName(raw).catch((e) => out(`<div class="empty">加载失败：${esc(e.message)}</div>`));
    };
    $('#hs-go').onclick = go;
    $('#hs-q').onkeydown = (e) => { if (e.key === 'Enter') go(); };
  }

  /* ---------- 更多数据（折叠区） ---------- */
  let moreDone = false;
  async function renderMore() {
    if (moreDone) return;
    moreDone = true;
    await renderGroup('集装箱', $('#more-index'));
    await renderTerminals();
    charts.forEach((c) => c.resize());
  }

  /* ---------- 指数分组页 ---------- */
  async function renderGroup(group, el) {
    const s = DATA.sse || {};
    let html = '';
    const list = Object.values(s).filter((x) => x.group === group);
    if (group === '集装箱' && DATA.drewry) {
      const d = DATA.drewry;
      html += `<div class="card"><h3>Drewry WCI 世界集装箱指数（美元/40尺）</h3>${srcLine('drewry', d.url, 'Drewry', d.period)}
        <div class="grid2" style="margin:0"><div>${tableHtml([['航线', '运价 (USD/FEU)'], ['综合指数', fmt(d.composite, 0)], ...Object.entries(d.routes || {}).map(([k, v]) => [k, fmt(v, 0)])])}</div>
        <div id="ch-wci" class="chart"></div></div>
        <details style="margin-top:8px"><summary>Drewry 本周市场评论（英文原文）</summary>${(d.commentary || []).map((p) => `<p>${esc(p)}</p>`).join('')}</details></div>`;
    }
    for (const ix of list) {
      html += `<div class="card"><h3>${esc(ix.name)}</h3>${srcLine('sse:' + ix.code, ix.url, '上海航运交易所', ix.period)}
        ${(ix.tables || []).map((t) => tableHtml(t, { changeCol: true })).join('<div style="height:10px"></div>')}
        ${Object.keys(ix.values || {}).length ? `<div id="ch-${ix.code}" class="chart" style="margin-top:10px"></div>` : ''}</div>`;
    }
    if (!html) html = '<div class="card empty">暂无数据</div>';
    el.innerHTML = html;
    if (group === '集装箱' && DATA.drewry) {
      const hw = await hist('drewry_wci');
      lineChart($('#ch-wci'), hw.series, Object.keys(hw.series));
    }
    for (const ix of list) {
      if (!Object.keys(ix.values || {}).length) continue;
      const h = await hist('sse_' + ix.code);
      lineChart($('#ch-' + ix.code), h.series, Object.keys(h.series).slice(0, 8));
    }
  }

  /* ---------- 码头目录 ---------- */
  let TERMS = null;
  async function renderTerminals() {
    if (!TERMS) TERMS = await j('data/terminals.json').catch(() => []);
    const draw = () => {
      const q = $('#term-q').value.trim().toLowerCase();
      const cn = $('#term-cn').checked;
      const rows = TERMS.filter((t) => (!cn || t.port.startsWith('CN') || t.port.startsWith('HK') || t.port.startsWith('TW')) && (!q || `${t.port} ${t.alt_port} ${t.code} ${t.name} ${t.company}`.toLowerCase().includes(q)));
      $('#term-count').textContent = `（共 ${TERMS.length} 个，当前显示 ${Math.min(rows.length, 500)}）`;
      $('#term-table').innerHTML = `<thead><tr><th>港口代码</th><th>码头代码</th><th>码头名称</th><th>运营商</th><th>坐标</th><th>官网</th></tr></thead><tbody>${rows.slice(0, 500).map((t) => `<tr><td>${esc(pn(t.port))}${t.alt_port ? ` <span class="muted">/${esc(t.alt_port)}</span>` : ''}</td><td>${esc(t.code)}</td><td>${esc(t.name)}</td><td>${esc(t.company)}</td><td class="muted">${esc(t.lat)}${t.lat ? ', ' : ''}${esc(t.lon)}</td><td>${t.website ? `<a href="${esc(t.website)}" target="_blank" rel="noopener">官网</a>` : ''}</td></tr>`).join('')}</tbody>`;
    };
    $('#term-q').oninput = draw;
    $('#term-cn').onchange = draw;
    draw();
    if (!$('#term-src')) $('#term-table').closest('.card').querySelector('h3').insertAdjacentHTML('afterend', `<div id="term-src">${srcLine('terminals', 'https://github.com/smdg-org/Terminal-Code-List', 'SMDG 码头代码表')}</div>`);
  }


  function renderStatus() {
    const st = DATA.status || {};
    $('#status-table').innerHTML = `<table class="plain"><tr><th>数据项</th><th>状态</th><th>时间</th><th>说明</th></tr>${Object.entries(st).sort().map(([k, v]) => `<tr><td>${esc(k)}</td><td>${k.startsWith('schedule:') && !((DATA.schedules || {})[k.slice(9)] || {}).configured ? '<span class="muted">未配置 API Key</span>' : v.ok ? '<span class="ok">正常</span>' : '<span class="bad">失败</span>'}</td><td>${esc(v.time)}</td><td class="muted">${esc(v.error || '')}</td></tr>`).join('')}</table>`;
  }

  window.addEventListener('resize', () => charts.forEach((c) => c.resize()));
  $('#more').addEventListener('toggle', () => { if ($('#more').open) renderMore().catch(console.error); });

  j('data/latest.json')
    .then(async (d) => {
      DATA = d;
      $('#updated').textContent = d.updated_at ? `数据最近更新：${d.updated_at}（北京时间）` : '';
      for (const [name, fn] of [['status', renderStatus], ['sea', renderSea], ['air', renderAir], ['vessel', renderVessel], ['hs', renderHs], ['customs', renderCustoms]]) {
        try { await fn(); } catch (e) { console.error(name, e); }
      }
      if ($('#more').open) renderMore().catch(console.error);
    })
    .catch((e) => {
      $('#updated').textContent = '数据加载失败';
      $('#sea-body').innerHTML = `<div class="empty">数据加载失败：${esc(e.message)}</div>`;
    });
})();
