"""Woven Boys & Toddler Boys 트렌드 엔진.
입력: cmp_raw.json (경쟁사 6개 브랜드 · 회차별 전 품목, extract_competitors.js 로 사이트에서 추출)
      Target 신규 부서(46·38·328) 목록 + pdp_db.json (US 검증용)
출력: trend_data.json (대시보드가 읽는 집계)
사용: python build_trends.py <cmp_raw.json> <repo_root> <out.json>
"""
import json, sys, os, re, statistics as S
from collections import defaultdict
from taxonomy import *

cmp_path, root, out = sys.argv[1], sys.argv[2], sys.argv[3]
raw = json.load(open(cmp_path, encoding='utf-8'))
ITEMS, ROUNDS = raw['ITEMS'], raw['ROUNDS']
BRANDS = {'zara': ('Zara', 'Aesthetic'), 'hm': ('H&M', 'Aesthetic'), 'gap': ('Gap', 'Aesthetic'), 'cottonon': ('Cotton On', 'Aesthetic'),
          'oldnavy': ('Old Navy', 'Business'), 'walmart': ('Walmart', 'Business')}
DATES = sorted({k.split('|')[1] for k in ROUNDS})

def price(p):
    m = re.findall(r'\$([\d.,]+)', p or '')
    v = [float(x.replace(',', '')) for x in m]
    return (v[0], v[-1]) if v else (None, None)   # (정가, 판매가)

def classify(x):
    t = ' '.join([x.get('nm', ''), x.get('st', ''), x.get('mat', ''), x.get('cat', '')]).lower()
    tags = set()
    for d, name, rx in TAGS:
        if rx.search(t): tags.add((d, name))
    ctext = ' '.join(x.get('col', [])).lower() + ' ' + x.get('nm', '').lower()
    for c, rx in COLORS:
        if rx.search(ctext): tags.add(('Color', c))
    g = 'girl' if GIRL.search(t) else ('boy' if BOY.search(t) else 'unisex')
    if 'boy' in t and g == 'girl' and not re.search(r'\bgirl|niña|oldergirls|_girls_', t): g = 'boy'  # 소년 명시 + 소녀 키워드(floral 등) → 소년
    woven = bool(WOVEN_KW.search(t)) and not (KNIT.search(t) and not re.search(r'\bshirt\b(?!.*t-shirt)|denim|jeans?|twill|cargo|corduroy|poplin|flannel|jacket|puffer|overshirt', t))
    if x.get('cat') in ('Denim', 'Outerwear', 'Shirt & Blouse') and not re.search(r'fleece|knit|sweater|cardigan|jersey|t-shirt|tee\b', t): woven = True
    if re.search(r'sweater|cardigan|sweatshirt|hoodie|t-shirt|\btee\b|\bpolo\b|\bknit\b|fleece|jogger set|sweatpant|legging|bodysuit', x.get('nm','').lower()): woven = False
    return tags, g, woven

# 1) 아이템 분류 --------------------------------------------------------------------
rec = {}
for k, x in ITEMS.items():
    tags, g, woven = classify(x)
    inscope = x['age'] in ('Kids', 'Toddler') and x['cat'] not in EXCLUDE_CAT and g != 'girl'
    rec[k] = dict(tags=tags, g=g, woven=woven, inscope=inscope)

# 2) 회차별 브랜드별 요소 비중 ---------------------------------------------------------
# scope: 'woven' (woven boys) | 'all' (boys 전체)
def scope_ok(k, scope):
    r = rec[k]; return r['inscope'] and (scope == 'all' or r['woven'])

result = {}
for scope in ('woven', 'all'):
    # share[b][date][tag] = 비중, base[b][date] = 분모
    base = defaultdict(dict); cnt = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    newbase = defaultdict(dict); newcnt = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
    seen = defaultdict(set)
    for d in DATES:
        for b in BRANDS:
            ids = [i for i, _ in ROUNDS.get(f'{b}|{d}', [])]
            keys = [f'{b}:{i}' for i in ids if scope_ok(f'{b}:{i}', scope)]
            base[b][d] = len(keys)
            newk = [k for k in keys if k not in seen[b]]
            newbase[b][d] = len(newk)
            for k in keys:
                for tg in rec[k]['tags']: cnt[b][d][tg] += 1
            for k in newk:
                for tg in rec[k]['tags']: newcnt[b][d][tg] += 1
            seen[b] |= set(keys)
    alltags = sorted({tg for b in cnt for d in cnt[b] for tg in cnt[b][d]})
    L, F = DATES[-1], DATES[0]
    trends = []
    for tg in alltags:
        series = {}; br = {}
        for b in BRANDS:
            series[b] = [round(100 * cnt[b][d][tg] / base[b][d], 2) if base[b][d] else None for d in DATES]
        # 브랜드 균등 평균 비중(%) — Zara 물량에 끌려가지 않게
        avg = []
        for di, d in enumerate(DATES):
            v = [series[b][di] for b in BRANDS if series[b][di] is not None and base[b][d] >= 5]
            avg.append(round(S.mean(v), 2) if v else 0)
        latest_cnt = {b: cnt[b][L][tg] for b in BRANDS}
        adopt = [b for b in BRANDS if latest_cnt[b] >= 2]
        aest = [series[b][-1] or 0 for b in BRANDS if BRANDS[b][1] == 'Aesthetic' and base[b][L] >= 5]
        bus = [series[b][-1] or 0 for b in BRANDS if BRANDS[b][1] == 'Business' and base[b][L] >= 5]
        # 신상 집중도: 마지막 회차 신상 중 비중 vs 전체 비중
        nv = [100 * newcnt[b][L][tg] / newbase[b][L] for b in BRANDS if newbase[b][L] >= 5]
        new_share = round(S.mean(nv), 2) if nv else 0
        total_latest = sum(latest_cnt.values())
        if total_latest < 3: continue
        trends.append(dict(dim=tg[0], name=tg[1], avg=avg, series=series, growth=round(avg[-1] - avg[0], 2),
                           latest=avg[-1], adopt=adopt, n_latest=total_latest, latest_cnt=latest_cnt,
                           aest=round(S.mean(aest), 2) if aest else 0, bus=round(S.mean(bus), 2) if bus else 0,
                           new_share=new_share,
                           first_seen_brands=[b for b in BRANDS if cnt[b][F][tg] == 0 and latest_cnt[b] >= 2]))
    result[scope] = dict(trends=trends, base={b: base[b] for b in BRANDS}, newbase={b: newbase[b] for b in BRANDS})

# 3) Target US 검증 (신규 부서 46·38·328 현행 목록) -------------------------------------
db = json.load(open(os.path.join(root, '_pipeline/state/pdp_db.json'), encoding='utf-8'))
import html as H
tgt = []
for dept in ('46', '38', '328'):
    p = os.path.join(root, f'reports/dept-{dept}/list_d{dept}.txt')
    for l in open(p, encoding='utf-8'):
        a = l.split('|')[0].strip()
        if not a or a.startswith('#') or a not in db: continue
        r = db[a]
        x = dict(nm=H.unescape(r.get('name', '')), st=' '.join([r.get('item_type', ''), r.get('fit', ''), r.get('fabric', '')]),
                 mat=r.get('material', ''), cat='Outerwear' if dept != '46' else 'Pants & Shorts',
                 col=[c[0] for c in r.get('colors', [])])
        tags, g, woven = classify(x)
        tgt.append(dict(aid=a, dept=dept, tags=tags, woven=woven, x=x, img=r.get('img', '')))
tcount = defaultdict(int)
for t in tgt:
    for tg in t['tags']: tcount[tg] += 1
tn = len(tgt)
for scope in result:
    for tr in result[scope]['trends']:
        c = tcount.get((tr['dim'], tr['name']), 0)
        tr['target'] = round(100 * c / tn, 2) if tn else 0
        tr['target_n'] = c

# 4) 점수 (자동 산출 초기값 — 대시보드 슬라이더로 조정) ----------------------------------
def clamp(v): return max(0, min(100, v))
for scope in result:
    T = result[scope]['trends']
    gs = sorted(t['growth'] for t in T)
    for t in T:
        rank = sum(1 for g in gs if g <= t['growth']) / len(gs)                 # 성장률 백분위
        t['s_growth'] = round(clamp(100 * rank * (1 if t['growth'] > 0 else 0.6)))
        t['s_adopt'] = round(clamp(100 * len(t['adopt']) / len(BRANDS)))
        us = max(t['bus'], t['target'])
        t['s_us'] = round(clamp(30 + 70 * min(1, us / max(t['aest'], 1)) if t['aest'] else (60 if us else 20)))
        t['s_season'] = SEASON_DEFAULT.get(t['name'], 70)
        t['s_gap'] = round(clamp(50 + 5 * (t['aest'] - us)))
        t['score'] = round(0.25 * t['s_growth'] + 0.25 * t['s_adopt'] + 0.25 * t['s_us'] + 0.15 * t['s_season'] + 0.10 * t['s_gap'], 1)

# 5) 예시 상품(최신 회차, 트렌드별 최대 8개) -------------------------------------------
latest_keys = {f'{b}:{i}' for b in BRANDS for i, _ in ROUNDS.get(f'{b}|{DATES[-1]}', [])}
pr_latest = {f'{b}:{i}': p for b in BRANDS for i, p in ROUNDS.get(f'{b}|{DATES[-1]}', [])}
ex = {}
for scope in result:
    for t in result[scope]['trends']:
        key = (t['dim'], t['name']); arr = []
        for b in BRANDS:
            ks = [k for k in latest_keys if k.startswith(b + ':') and scope_ok(k, scope) and key in rec[k]['tags']]
            ks.sort(key=lambda k: ITEMS[k]['first'], reverse=True)   # 신상 우선
            for k in ks[:2]:
                x = ITEMS[k]
                arr.append(dict(b=b, nm=x['nm'] or x['st'][:60], img=x['img'], url=x['url'], pr=pr_latest.get(k, ''), new=x['first'] == DATES[-1], col=x['col'][:3]))
        t['ex'] = arr[:10]

# 예시 상품을 한 표로 모으고(두 범위 중복 제거) 이미지 URL 의 추적 파라미터를 줄인다
def short(u):
    u = re.sub(r'\?ts=\d+(\?ts=\d+)?&?', '?', u); return u.rstrip('?&')
EXM, exidx = [], {}
for scope in result:
    for t in result[scope]['trends']:
        ids = []
        for e in t['ex']:
            e = {**e, 'img': short(e['img'])}
            k = json.dumps(e, sort_keys=True, ensure_ascii=False)
            if k not in exidx: exidx[k] = len(EXM); EXM.append(e)
            ids.append(exidx[k])
        t['ex'] = ids
meta = dict(dates=DATES, brands={b: dict(name=v[0], role=v[1]) for b, v in BRANDS.items()},
            target_n=tn, target_woven=sum(t['woven'] for t in tgt), built=DATES[-1],
            taxonomy={d: [n for dd, n, _ in TAGS if dd == d] for d in DIMENSIONS if d != 'Color'} | {'Color': [c for c, _ in COLORS]},
            scope_counts={s: {b: result[s]['base'][b][DATES[-1]] for b in BRANDS} for s in result})
json.dump(dict(meta=meta, EX=EXM, **result), open(out, 'w', encoding='utf-8'), ensure_ascii=False)
for s in result:
    T = sorted(result[s]['trends'], key=lambda t: -t['score'])
    print(s, len(T), meta['scope_counts'][s])
    for t in T[:15]: print(f"  {t['score']:5} {t['dim']:10} {t['name']:28} avg {t['avg']} g {t['growth']:+} adopt {len(t['adopt'])} tgt {t['target']}")
