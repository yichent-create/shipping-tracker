/* 纯函数（无 DOM），供 app.js 使用，也供 tests/ 用 node 测试 */
(function (root) {
  'use strict';
  const stripParen = (s) => String(s || '').replace(/（[^）]*）|\([^)]*\)/g, '');

  /**
   * 按中文品名搜索税号并排序。
   * 档位：0 = 命中同义词表里的税则用词（品目标题或上级名称以它开头，或本级品名包含它）；1 = 本级品名或品目标题（不含括号说明）包含关键词；2 = 上级名称包含；3 = 只在括号说明里出现。
   * 同档内：命中税号最多的章优先（例如“塑料”→ 第 39 章），再按编码。
   */
  // 货代口语 -> 税则用词（命中同义词与命中原词同档）
  const SYN = {
    螺丝: ['螺钉', '螺栓'], 螺丝钉: ['螺钉'], 塑料袋: ['袋及包'], 手机: ['电话机'],
    充电宝: ['蓄电池'], 电瓶: ['蓄电池'],
  };
  function hsRank(idx, q) {
    const H = idx.headings || {};
    const terms = [q, ...(SYN[q] || [])];  // 同义词也参与 1–3 档
    const tier1 = (c, n, p, t) => {
      const h = H[c.slice(0, 4)] || '';
      if (n.includes(t) || stripParen(h).includes(t)) return 1;
      if (stripParen(p).includes(t)) return 2;
      if (h.includes(t) || p.includes(t)) return 3;
      return -1;
    };
    const syn = SYN[q] || [];
    const tier = ([c, n, p]) => {
      const h = H[c.slice(0, 4)] || '';
      if (syn.some((t) => h.startsWith(t) || n.includes(t) || p.startsWith(t))) return 0;
      let best = -1;
      for (const t of terms) { const k = tier1(c, n, p, t); if (k >= 0 && (best < 0 || k < best)) best = k; }
      return best;
    };
    const hits = [];
    const perCh = {};
    for (const x of idx.items) {
      const t = tier(x);
      if (t < 0) continue;
      hits.push([t, x]);
      const ch = x[0].slice(0, 2);
      perCh[ch] = (perCh[ch] || 0) + 1;
    }
    hits.sort((a, b) => a[0] - b[0] || perCh[b[1][0].slice(0, 2)] - perCh[a[1][0].slice(0, 2)] || a[1][0].localeCompare(b[1][0]));
    return hits.map(([, x]) => x);
  }

  /** 按号码猜类型：4 字母 + 7 数字 = 箱号；18 位数字 = 报关单号；其他 = 提单号。空串返回 ''。 */
  function guessCusType(raw) {
    const no = String(raw || '').trim().toUpperCase().replace(/[\s-]/g, '');
    if (!no) return '';
    if (/^[A-Z]{4}\d{7}$/.test(no)) return 'ctn';
    if (/^\d{18}$/.test(no)) return 'dec';
    return 'bl';
  }

  const api = { SYN, hsRank, guessCusType, stripParen };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.ST = api;
})(typeof window !== 'undefined' ? window : this);
