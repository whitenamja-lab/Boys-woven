// 경쟁사 회차 페이지(이 사이트의 reports/competitors/<brand>/<date>.html)에서 「전 품목」 표를 읽어 하나로 합친다.
// 인앱 브라우저에서 https://whitenamja-lab.github.io/Boys-woven/ 아무 페이지나 연 뒤 javascript_tool 로 실행.
// DATES 에 새 회차 날짜를 더해서 실행 → 끝에 __DATA 길이가 나온다. 이어서 조각마다
//   'CMP<i>_BEGIN'+JSON.stringify(__DATA.slice(i*250000,(i+1)*250000))+'CMP<i>_END'
// 를 실행하고(조각이 50만 자를 넘으면 잘린다 — 25만 자 권장), extract_chunks.py 로 합친다.
const BRANDS = ['zara','hm','gap','cottonon','oldnavy','walmart'];
const DATES = ['2026-11-12','2026-11-16','2026-12-07'];   // ← 회차 추가
window.__ex2 = async (b, d) => {
  const t = await (await fetch(`/Boys-woven/reports/competitors/${b}/${d}.html`)).text();
  const D = new DOMParser().parseFromString(t, 'text/html');
  let on = false, h2 = '', h3 = '', out = [], expected = '';
  for (const e of D.body.querySelectorAll('h2,h3,tr')) {
    if (e.tagName === 'H2') { const x = e.textContent.trim(); if (/^전 품목/.test(x)) { on = true; expected = x; continue; } if (on) h2 = x; continue; }
    if (!on) continue;
    if (e.tagName === 'H3') { h3 = e.textContent.trim(); continue; }
    const id = e.querySelector('td.id'); if (!id) continue;
    const q = s => (e.querySelector(s)?.textContent || '').trim();
    out.push({ id: id.textContent.trim(), age: h2.replace(/ · \d+$/, ''), cat: h3.replace(/ · \d+$/, ''), nm: q('.nm'), st: q('.st').slice(0, 220),
      col: [...e.querySelectorAll('.chip, img.sw')].map(c => (c.getAttribute('title') || c.textContent || '').trim()).filter(Boolean),
      nc: q('.imp .n'), mat: q('.mat').slice(0, 160), pr: q('.pr'), img: e.querySelector('img.ph')?.getAttribute('src') || '', url: e.querySelector('a[href^="http"]')?.getAttribute('href') || '' });
  }
  return { b, d, expected, items: out };
};
const ITEMS = {}, ROUNDS = {}, CHECK = {};
for (const b of BRANDS) for (const d of DATES) {
  const r = await __ex2(b, d); CHECK[b + ' ' + d] = r.expected + ' / ' + r.items.length;     // 「전 품목 N건」과 읽은 수가 같아야 한다
  ROUNDS[b + '|' + d] = r.items.map(x => [x.id, x.pr]);
  for (const x of r.items) { const k = b + ':' + x.id; const prev = ITEMS[k]; ITEMS[k] = { ...x, b, first: prev ? prev.first : d, last: d }; delete ITEMS[k].pr; }
}
window.__DATA = JSON.stringify({ ITEMS, ROUNDS }); [CHECK, Object.keys(ITEMS).length, __DATA.length];
