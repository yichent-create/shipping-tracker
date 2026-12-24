// 报价表单校验（规则与 scraper/sources/quotes.py 一致）。纯函数，便于单元测试。
export const CONTAINERS = ['20GP', '40GP', '40HQ', '45HQ', '20RF', '40RF', '40NOR', '20OT', '40OT', '20FR', '40FR', '20TK'];
const LOCODE = /^[A-Z]{2}[A-Z2-9]{3}$/;
const CURRENCY = /^[A-Z]{3}$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
// 船公司 / 录入人：只允许中英文、数字、空格和少量标点；不能以 = + - @ 开头（Excel 公式注入）
const SAFE_TEXT = /^[\p{Script=Han}A-Za-z0-9 ()（）.&/·_]*$/u;
const FORMULA = /^[=+\-@]/;
const PHONE = /\d{7,}/;

const validDate = (s) => {
  if (typeof s !== 'string' || !DATE.test(s)) return false;
  const d = new Date(s + 'T00:00:00Z');
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
};

/** 校验表单；返回 { ok:true, row:{...} } 或 { ok:false, error:'原因' }。today 为 YYYY-MM-DD（北京时间）。 */
export function validate(body, today) {
  if (!body || typeof body !== 'object') return { ok: false, error: '请求格式错误' };
  if (body.website) return { ok: false, error: '提交被拒绝', honeypot: true }; // 蜜罐字段：真人看不到，机器人会填
  const s = (k) => (typeof body[k] === 'string' ? body[k].trim() : typeof body[k] === 'number' ? String(body[k]) : '');
  const pol = s('pol').toUpperCase();
  const pod = s('pod').toUpperCase();
  if (!LOCODE.test(pol) || !LOCODE.test(pod)) return { ok: false, error: '起运港/目的港须为 5 位 UN/LOCODE' };
  const box = s('container').toUpperCase();
  if (!CONTAINERS.includes(box)) return { ok: false, error: '箱型不在允许范围内' };
  const priceStr = s('price').replace(/,/g, '');
  if (!/^\d{1,7}(\.\d{1,2})?$/.test(priceStr) || Number(priceStr) <= 0) return { ok: false, error: '价格须为大于 0 的数字（最多两位小数）' };
  const cur = s('currency').toUpperCase();
  if (!CURRENCY.test(cur)) return { ok: false, error: '币种须为 3 位字母代码' };
  const carrier = s('carrier');
  const by = s('by');
  for (const [v, name, max] of [[carrier, '船公司', 30], [by, '录入人', 10]]) {
    if (v.length > max) return { ok: false, error: `${name}不能超过 ${max} 个字符` };
    if (FORMULA.test(v)) return { ok: false, error: `${name}不能以 = + - @ 开头` };
    if (!SAFE_TEXT.test(v)) return { ok: false, error: `${name}含有不允许的字符` };
  }
  if (!by) return { ok: false, error: '请填写录入人缩写' };
  if (PHONE.test(by)) return { ok: false, error: '录入人只填缩写，不要填手机号' };
  const vf = s('valid_from');
  const vt = s('valid_to');
  if (!validDate(vf) || !validDate(vt)) return { ok: false, error: '有效期须为 YYYY-MM-DD 日期' };
  if (vf > vt) return { ok: false, error: '有效期起晚于有效期止' };
  if (vt < today) return { ok: false, error: '有效期止早于今天，报价已过期' };
  return { ok: true, row: { pol, pod, container: box, price: priceStr, currency: cur, carrier, valid_from: vf, valid_to: vt, entered: today, by } };
}

/** 生成 CSV 行（字段已校验，不含逗号、引号和换行）。 */
export function csvLine(row, id) {
  return [row.pol, row.pod, row.container, row.price, row.currency, row.carrier, row.valid_from, row.valid_to, row.entered, row.by, id, ''].join(',');
}

export function newId() {
  const a = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
  const b = crypto.getRandomValues(new Uint8Array(8));
  return 'W' + Array.from(b, (x) => a[x % a.length]).join('');
}
