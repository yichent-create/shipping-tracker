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
    if (st.ok) state = `<span class="ok">● 正常</span> 数据更新于 ${esc(st.time)}`;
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

  /* ---------- 总览 ---------- */
  function kpi(label, v, prev, unit, sub) {
    return `<div class="kpi"><div class="l">${esc(label)}</div><div class="v">${fmt(v)}</div><div class="d">${chg(v, prev)} <span class="muted">${esc(unit || '')} ${esc(sub || '')}</span></div></div>`;
  }
  function firstVal(ix) {
    if (!ix || !ix.values) return [null, null];
    const k = Object.keys(ix.values)[0];
    return [ix.values[k], (ix.prev_values || {})[k]];
  }
  async function renderOverview() {
    const s = DATA.sse || {};
    const items = [];
    for (const [code, label] of [['ccfi', 'CCFI 中国出口集装箱'], ['scfi', 'SCFI 上海出口集装箱'], ['cicfi', 'CICFI 中国进口集装箱'], ['seafi', 'SEAFI 东南亚集装箱']]) {
      const [v, p] = firstVal(s[code]);
      if (v != null) items.push(kpi(label, v, p, '点', s[code].period));
    }
    if (s.scfis && s.scfis.values) for (const [k, v] of Object.entries(s.scfis.values)) items.push(kpi('SCFIS ' + k.replace(/\s*[A-Z].*$/, ''), v, null, '点', s.scfis.period));
    const d = DATA.drewry;
    if (d) {
      const h = (await hist('drewry_wci')).series['WCI 综合指数 (美元/40尺)'] || {};
      const ds = Object.keys(h).sort();
      const prev = ds.length > 1 ? h[ds[ds.length - 2]] : null;
      items.push(kpi('Drewry WCI 世界集装箱', d.composite, prev, '美元/40尺', d.period));
    }
    $('#kpis').innerHTML = items.join('') || '<div class="empty">暂无数据</div>';

    const hc = await hist('sse_ccfi');
    lineChart($('#ch-ov-ccfi'), hc.series, Object.keys(hc.series).slice(0, 5));
    const hw = await hist('drewry_wci');
    lineChart($('#ch-ov-wci'), hw.series, Object.keys(hw.series));

    const cc = s.ccfi;
    if (cc && cc.values && window.echarts) {
      const names = Object.keys(cc.values).filter((n) => cc.prev_values && cc.prev_values[n]);
      const pct = names.map((n) => +(((cc.values[n] - cc.prev_values[n]) / cc.prev_values[n]) * 100).toFixed(2));
      const c = echarts.init($('#ch-ov-bars'));
      charts.push(c);
      c.setOption({
        tooltip: { trigger: 'axis', valueFormatter: (v) => v + '%' },
        grid: { left: 190, right: 30, top: 10, bottom: 20 },
        xAxis: { type: 'value', axisLabel: { formatter: '{value}%' } },
        yAxis: { type: 'category', data: names.map((n) => n.replace(/\s*\(.*\)/, '')), inverse: true },
        series: [{ type: 'bar', data: pct.map((v) => ({ value: v, itemStyle: { color: v >= 0 ? '#d63b3b' : '#1a9b5b' } })), label: { show: true, position: 'right', formatter: '{c}%' } }],
      });
    }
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

  /* ---------- 船期与靠泊 ---------- */
  const PORT_CN = { CNSHA: '上海', CNSGH: '上海', CNNGB: '宁波', CNYTN: '盐田', CNSHK: '蛇口', CNTAO: '青岛', CNTXG: '天津', CNXMN: '厦门', NLRTM: '鹿特丹', DEHAM: '汉堡', USLAX: '洛杉矶', USLGB: '长滩', USNYC: '纽约', SGSIN: '新加坡' };
  const pn = (c) => (PORT_CN[c] ? `${PORT_CN[c]} ${c}` : c || '');
  const dt = (s) => (s ? s.replace('T', ' ').slice(0, 16) : '—');

  function renderSchedule() {
    const el = $('#schedule-body');
    const sch = DATA.schedules || {};
    const configured = Object.entries(sch).filter(([, v]) => v.configured);
    const calls = configured.flatMap(([, v]) => v.port_calls || []);
    const routes = configured.flatMap(([, v]) => v.routes || []);
    const pending = [];
    if (!configured.length) pending.push('上海预计靠港时间、靠泊码头（外高桥 / 洋山）、航线船期与航程：需要开通船公司官方船期接口（马士基免费开发者 Key）后显示。');
    pending.push('按船名查询当前位置：需要开通付费 AIS 船位数据后显示（目前没有合规的免费来源）。');
    pending.push('按提单号 / 箱号查询通关状态（海关放行、码头装船）：需要海关单一窗口账号及后端服务，暂不提供。');
    let html = `<div class="card"><h3>待开通功能</h3>${pending.map((t) => `<div class="pending">· ${esc(t)}</div>`).join('')}</div>`;
    if (calls.length) {
      const ports = [...new Set(calls.map((c) => c.port))];
      html += `<div class="card"><h3>港口挂靠与靠泊码头（未来 ${esc((DATA.config || {}).port_days || 7)} 天）</h3>
        ${configured.map(([n, v]) => srcLine('schedule:' + n, 'https://developer.dcsa.org/', n + ' 官方船期接口', v.updated)).join('')}
        <div class="toolbar"><select id="sch-port"><option value="">全部港口</option>${ports.map((p) => `<option value="${esc(p)}">${esc(pn(p))}</option>`).join('')}</select>
        <input id="sch-q" placeholder="搜索船名 / 航次 / 码头 / 航线代码"></div><div id="sch-calls"></div></div>`;
    }
    if (routes.length) html += `<div class="card"><h3>点到点航线船期（未来 4 周）</h3><div id="sch-routes"></div></div>`;
    el.innerHTML = html;
    if (calls.length) {
      const drawCalls = () => {
        const p = $('#sch-port').value;
        const q = $('#sch-q').value.trim().toLowerCase();
        const rows = calls.filter((c) => (!p || c.port === p) && (!q || JSON.stringify(c).toLowerCase().includes(q)));
        $('#sch-calls').innerHTML = rows.length
          ? `<div class="tablebox"><table><thead><tr><th>船公司</th><th>港口</th><th>靠泊码头</th><th>船名</th><th>航次(进/出)</th><th>航线</th><th>到港</th><th>离港</th></tr></thead><tbody>${rows.map((c) => `<tr><td>${esc(c.carrier)}</td><td>${esc(pn(c.port))}</td><td>${esc(c.terminal || '—')}${c.terminal_code ? ` <span class="muted">${esc(c.terminal_code)}</span>` : ''}</td><td>${esc(c.vessel)}${c.imo ? ` <span class="muted">IMO ${esc(c.imo)}</span>` : ''}</td><td>${esc(c.voyage_in || '—')} / ${esc(c.voyage_out || '—')}</td><td>${esc(c.service || '—')}</td><td>${dt(c.eta)} <span class="muted">${esc(c.eta_type)}</span></td><td>${dt(c.etd)} <span class="muted">${esc(c.etd_type)}</span></td></tr>`).join('')}</tbody></table></div>`
          : '<div class="empty">没有符合条件的记录</div>';
      };
      $('#sch-port').onchange = drawCalls;
      $('#sch-q').oninput = drawCalls;
      drawCalls();
    }
    if (routes.length) {
      $('#sch-routes').innerHTML = `<div class="tablebox"><table><thead><tr><th>船公司</th><th>起运港</th><th>目的港</th><th>开航</th><th>抵达</th><th class="n">航程(天)</th><th>直达 / 中转地</th><th>船名</th><th>航线</th></tr></thead><tbody>${routes.map((r) => `<tr><td>${esc(r.carrier)}</td><td>${esc(pn(r.pol))}</td><td>${esc(pn(r.pod))}</td><td>${dt(r.departure)}</td><td>${dt(r.arrival)}</td><td class="n">${r.transit_days != null ? esc(r.transit_days) : '—'}</td><td>${r.transshipments === 0 ? '直达' : '中转 ' + esc((r.via || []).map(pn).join('、') || r.transshipments + ' 次')}</td><td>${esc((r.vessels || []).join(' → '))}</td><td>${esc(r.service || '—')}</td></tr>`).join('')}</tbody></table></div>`;
    }
  }

  /* ---------- 各国运价（SINO 月度基准价） ---------- */
  const rng = (r) => (r ? `${fmt(r[0], 0)} – ${fmt(r[1], 0)}` : '<span class="muted">暂无来源</span>');
  const days = (r) => (r ? `${r[0]}–${r[1]}` : '—');
  const pct = (v) => (v == null ? '—' : `<span class="${v > 0 ? 'up' : v < 0 ? 'down' : ''}">${v > 0 ? '+' : ''}${Number(v).toFixed(1)}%</span>`);
  const provTag = (cn) => (cn === '实测' ? '<span class="tag">实测</span>' : `<span class="tag est-tag">${esc(cn)}</span>`);

  function renderRates(mode) {
    const el = mode === 'sea' ? $('#rates-sea') : $('#rates-air');
    const d = DATA.sino;
    if (!d) { el.innerHTML = `<div class="card"><h3>${mode === 'sea' ? '各国基本港海运运价' : '空运运价'}</h3>${srcLine('sino', 'https://www.sino-shipping.com/zh/lane-tracker/', 'SINO Shipping Lane Tracker')}<div class="empty">暂无数据</div></div>`; return; }
    const isSea = mode === 'sea';
    const all = d.rows.filter((r) => (isSea ? r.sea_20gp || r.sea_40gp : r.air_perkg != null));
    const provOf = (r) => (isSea ? r.provenance_cn : r.provenance_air_cn);
    const title = isSea ? '各国基本港海运运价（20GP / 40GP，美元/箱）' : '空运运价（美元/公斤）';
    el.innerHTML = `<div class="card"><h3>${title}</h3>
      ${srcLine('sino', d.page, 'SINO Shipping Lane Tracker', d.month)}
      <div class="notice">数据为单一货代 SINO Shipping 的<b>月度基准价区间</b>，不是交易所指数，也不是船公司报价，实际成交价以询价为准。标"推算"的为该货代当月没有实测、由周边国家走势推算的数值，已用灰色斜体区分。${isSea ? '航程沿用上月数据。' : ''}<br>
      署名与许可（原文）：${esc(d.license)}</div>
      <div class="toolbar">
        <label>起运地 <select disabled><option>中国</option></select></label>
        <label>目的国 <select id="${mode}-dest"><option value="">全部国家（${all.length}）</option>${all.map((r) => `<option value="${esc(r.slug)}">${esc(r.name)}</option>`).join('')}</select></label>
        <input id="${mode}-q" placeholder="搜索国家">
        <label><input type="checkbox" id="${mode}-measured"> 只看实测</label>
      </div>
      <div class="muted" style="margin:-4px 0 8px">起运地只有"中国"：该数据源按"中国 → 目的国"统计，不区分国内具体起运港。</div>
      ${isSea ? '' : '<div class="pending">· 航班查询：需要开通付费航班数据后显示（目前没有合规的免费来源）。</div>'}
      <div id="${mode}-table"></div></div>`;
    const draw = () => {
      const dest = $(`#${mode}-dest`).value;
      const q = $(`#${mode}-q`).value.trim();
      const only = $(`#${mode}-measured`).checked;
      const rows = all.filter((r) => (!dest || r.slug === dest) && (!q || r.name.includes(q) || r.slug.includes(q.toLowerCase())) && (!only || provOf(r) === '实测'));
      const valid = `月度基准价，非确定报价（${esc(d.month)}）`;
      const head = isSea
        ? '<th>目的国</th><th class="n">20GP</th><th class="n">40GP</th><th>有效期</th><th class="n">航程(天，沿用上月)</th><th class="n">环比 20GP / 40GP</th><th>数据性质</th>'
        : '<th>目的国</th><th class="n">空运 (USD/kg)</th><th>有效期</th><th class="n">时效(天)</th><th class="n">环比</th><th>数据性质</th>';
      $(`#${mode}-table`).innerHTML = rows.length
        ? `<div class="tablebox"><table><thead><tr>${head}</tr></thead><tbody>${rows.map((r) => {
          const cls = provOf(r) === '实测' ? '' : ' class="est"';
          return isSea
            ? `<tr${cls}><td>${esc(r.name)}</td><td class="n">${rng(r.sea_20gp)}</td><td class="n">${rng(r.sea_40gp)}</td><td>${valid}</td><td class="n">${days(r.transit_sea)}</td><td class="n">${pct(r.mom_20gp)} / ${pct(r.mom_40gp)}</td><td>${provTag(provOf(r))}</td></tr>`
            : `<tr${cls}><td>${esc(r.name)}</td><td class="n">${fmt(r.air_perkg)}</td><td>${valid}</td><td class="n">${days(r.transit_air)}</td><td class="n">${pct(r.mom_air)}</td><td>${provTag(provOf(r))}</td></tr>`;
        }).join('')}</tbody></table></div>`
        : '<div class="empty">没有符合条件的国家</div>';
    };
    [`#${mode}-dest`, `#${mode}-q`, `#${mode}-measured`].forEach((sel) => { $(sel).oninput = draw; $(sel).onchange = draw; });
    draw();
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

  /* ---------- 路由 ---------- */
  const rendered = {};
  async function show(tab) {
    document.querySelectorAll('.tab').forEach((t) => t.classList.toggle('on', t.id === 'tab-' + tab));
    document.querySelectorAll('#tabs button').forEach((b) => b.classList.toggle('on', b.dataset.tab === tab));
    if (location.hash !== '#' + tab) history.replaceState(null, '', '#' + tab);
    if (!DATA || rendered[tab]) { charts.forEach((c) => c.resize()); return; }
    rendered[tab] = true;
    try {
      if (tab === 'overview') await renderOverview();
      if (tab === 'container') { renderRates('sea'); await renderGroup('集装箱', $('#container-body')); }
      if (tab === 'air') renderRates('air');
      if (tab === 'schedule') renderSchedule();
      if (tab === 'terminals') await renderTerminals();
    } catch (e) {
      console.error(e);
    }
    charts.forEach((c) => c.resize());
  }

  document.querySelectorAll('#tabs button').forEach((b) => (b.onclick = () => show(b.dataset.tab)));
  window.addEventListener('resize', () => charts.forEach((c) => c.resize()));

  j('data/latest.json')
    .then((d) => {
      DATA = d;
      $('#updated').textContent = d.updated_at ? `数据最近更新：${d.updated_at}（北京时间）` : '';
      renderStatus();
      const want = (location.hash || '#overview').slice(1);
      show(document.querySelector(`#tabs button[data-tab="${want}"]`) ? want : 'overview');
    })
    .catch((e) => {
      $('#updated').textContent = '数据加载失败';
      $('#kpis').innerHTML = `<div class="empty">数据加载失败：${esc(e.message)}</div>`;
    });
})();
