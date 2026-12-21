"""Woven Boys & Toddler Boys 트렌드 엔진.
입력: cmp_raw.json (경쟁사 6개 브랜드 · 회차별 전 품목, extract_competitors.js 로 사이트에서 추출)
      Target 신규 부서(46·38·328) 목록 + pdp_db.json, D76·D33 카탈로그(state/target_7633_*.json) (US 검증용)
출력: trend_data.json (대시보드가 읽는 집계)
사용: python build_trends.py <cmp_raw.json> <repo_root> <out.json>
"""
import json, sys, os, re, glob, statistics as S
HERE = os.path.dirname(os.path.abspath(__file__))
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

# 집계 단위 = 디자인. Zara 는 컬러마다(가끔 같은 컬러도 중복으로) 행이 따로 있어 상품 코드(URL 의 p 코드)로 묶는다.
# 다른 브랜드는 1행 = 1스타일(컬러는 그 안에 여러 개)이라 스타일 ID 가 곧 디자인이다. 이름으로는 묶지 않는다(같은 이름의 다른 디자인이 많다).
def dkey(b, x):
    if b == 'zara':
        m = re.search(r'-p(\d+)\.html', x.get('url', ''))
        if m: return 'zara:p' + m.group(1)
    return f"{b}:{x['id']}"
def ncolor(rows, b):
    if b == 'zara':
        return max(1, len({c for x in rows for c in x.get('col', [])}))
    n = [int(m.group(1)) for x in rows for m in [re.search(r'(\d+)색', x.get('nc', ''))] if m]
    return max(n) if n else max(1, max(len(x.get('col', [])) for x in rows))
def designs(b, d, scope, cats=None):
    """회차 d · 브랜드 b · 범위 안의 디자인 목록. 디자인 요소 태그는 합집합, 컬러는 디자인이 가진 컬러 패밀리 집합."""
    g = defaultdict(list)
    for i, _ in ROUNDS.get(f'{b}|{d}', []):
        k = f'{b}:{i}'
        if not scope_ok(k, scope): continue
        if cats and ITEMS[k]['cat'] not in cats: continue
        g[dkey(b, ITEMS[k])].append(k)
    out = []
    for dk, ks in g.items():
        tags = set().union(*(rec[k]['tags'] for k in ks))
        out.append(dict(key=dk, rows=ks, design={t for t in tags if t[0] != 'Color'}, colors={t for t in tags if t[0] == 'Color'},
                        ncol=ncolor([ITEMS[k] for k in ks], b)))
    return out
def count(ds):
    """디자인 요소 = 디자인 수, 컬러 = 디자인×컬러 단위 수. (분자 dict, 디자인 수, 컬러 단위 수)"""
    c = defaultdict(int)
    for x in ds:
        for t in x['design'] | x['colors']: c[t] += 1
    return c, len(ds), sum(len(x['colors']) for x in ds)
def denom(tag, nd, nc): return nc if tag[0] == 'Color' else nd

result = {}
for scope in ('woven', 'all'):
    base = defaultdict(dict); basec = defaultdict(dict); cnt = defaultdict(dict)
    newbase = defaultdict(dict); newbasec = defaultdict(dict); newcnt = defaultdict(dict)
    latest_ds = {}
    seen = defaultdict(set)
    for d in DATES:
        for b in BRANDS:
            ds = designs(b, d, scope)
            cnt[b][d], base[b][d], basec[b][d] = count(ds)
            nds = [x for x in ds if x['key'] not in seen[b]]
            newcnt[b][d], newbase[b][d], newbasec[b][d] = count(nds)
            seen[b] |= {x['key'] for x in ds}
            if d == DATES[-1]: latest_ds[b] = ds
    alltags = sorted({tg for b in cnt for d in cnt[b] for tg in cnt[b][d]})
    L, F = DATES[-1], DATES[0]
    trends = []
    for tg in alltags:
        series = {}
        for b in BRANDS:
            series[b] = [round(100 * cnt[b][d].get(tg, 0) / denom(tg, base[b][d], basec[b][d]), 2) if denom(tg, base[b][d], basec[b][d]) else None for d in DATES]
        # 브랜드 균등 평균 비중(%) — Zara 물량에 끌려가지 않게
        avg = []
        for di, d in enumerate(DATES):
            v = [series[b][di] for b in BRANDS if series[b][di] is not None and base[b][d] >= 5]
            avg.append(round(S.mean(v), 2) if v else 0)
        latest_cnt = {b: cnt[b][L].get(tg, 0) for b in BRANDS}
        adopt = [b for b in BRANDS if latest_cnt[b] >= 2]
        aest = [series[b][-1] or 0 for b in BRANDS if BRANDS[b][1] == 'Aesthetic' and base[b][L] >= 5]
        bus = [series[b][-1] or 0 for b in BRANDS if BRANDS[b][1] == 'Business' and base[b][L] >= 5]
        nv = [100 * newcnt[b][L].get(tg, 0) / denom(tg, newbase[b][L], newbasec[b][L]) for b in BRANDS if newbase[b][L] >= 5 and denom(tg, newbase[b][L], newbasec[b][L])]
        new_share = round(S.mean(nv), 2) if nv else 0
        # 투자 깊이 = 이 요소가 들어간 디자인당 평균 컬러 수 (브랜드 균등 평균)
        dep = [S.mean([x['ncol'] for x in latest_ds[b] if tg in x['design'] or tg in x['colors']]) for b in BRANDS if latest_cnt[b] >= 2]
        total_latest = sum(latest_cnt.values())
        if total_latest < 3: continue
        trends.append(dict(dim=tg[0], name=tg[1], avg=avg, series=series, growth=round(avg[-1] - avg[0], 2),
                           latest=avg[-1], adopt=adopt, n_latest=total_latest, latest_cnt=latest_cnt,
                           aest=round(S.mean(aest), 2) if aest else 0, bus=round(S.mean(bus), 2) if bus else 0,
                           new_share=new_share, depth=round(S.mean(dep), 1) if dep else None,
                           first_seen_brands=[b for b in BRANDS if cnt[b][F].get(tg, 0) == 0 and latest_cnt[b] >= 2]))
    result[scope] = dict(trends=trends, base={b: base[b] for b in BRANDS}, newbase={b: newbase[b] for b in BRANDS},
                         rows={b: len([1 for i, _ in ROUNDS.get(f'{b}|{L}', []) if scope_ok(f'{b}:{i}', scope)]) for b in BRANDS})

# 3) Target US 검증 (신규 부서 46·38·328 현행 목록 + D76·D33 카탈로그) -------------------------------------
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
# 3b) Target D76(Boys 8-16) · D33(Toddler Boys) — 사이트 xlsx 카탈로그에서 추출한 상품 (state/target_7633_<date>.json)
#     [dept, sheet, description, price, contents, ncolor, colors[], aid, dpci]
def tcat(sheet, nm):
    n = re.sub(r'short sleeve', '', nm.lower())
    if sheet == 'Outerwear' or re.search(r'jacket|shacket|blazer|\bcoat\b', n): return 'Outerwear'
    if re.search(r'\bdenim\b|\bjeans?\b', n): return 'Denim'
    if re.search(r'\bpants?\b|\bshorts\b|jogger|sweatpant|\bcargo\b|\bsnap front denim', n): return 'Pants & Shorts'
    if re.search(r'sweatshirt|hoodie|crewneck shirt', n): return 'Fleece & Sweatshirt'
    if re.search(r'sweater|cardigan', n): return 'Knit & Sweater'
    if re.search(r'button[- ]?(down|up)|flannel shirt', n) and not re.search(r'knit|rib', n): return 'Shirt & Blouse'
    if sheet == 'Graphic Tee': return 'Graphic Tee'
    return 'Tee & Top'
# 카탈로그 시트·상품명·혼용률로 우븐 여부를 판정 (경쟁사용 classify 보다 Target 상품명에 맞춘 규칙)
def twoven(sheet, nm, mat, cat):
    n = nm.lower(); m = mat.lower()
    if 'woven' in n: return True
    if sheet == 'Fleece & Terry' or sheet == 'Graphic Tee': return False
    if re.search(r'knit|\brib\b|french terry|jersey|fleece|mesh|waffle|thermal|sweater|cardigan|t-shirt|\btee\b|polo|henley|sweatshirt|hoodie', n): return False
    if re.search(r'denim|twill|corduroy|chino|flannel|gingham|plaid|button[- ]?(down|up)|shacket|shirt jacket|carpenter|cargo|lined', n): return True
    if cat == 'Outerwear': return True
    if cat == 'Pants & Shorts' and re.search(r'98% cotton, 2% spandex|100% cotton|rayon|quick dry chino', m + ' ' + n): return True
    return False
tp = glob.glob(os.path.join(HERE, 'state', 'target_7633_*.json')) or glob.glob(os.path.join(HERE, 'target_7633*.json'))
if tp:
    for it in json.load(open(sorted(tp)[-1], encoding='utf-8')):
        dept, sheet, nm, pr, mat, nc, cols, aid, dpci = it
        x = dict(nm=nm, st=sheet, mat=mat, cat=tcat(sheet, nm), col=cols)
        tags, g, _ = classify(x)
        woven = twoven(sheet, nm, mat, x['cat'])
        tgt.append(dict(aid=aid, dept=dept, tags=tags, woven=woven, x=x, img=''))
TGT_DEPTS = sorted({t['dept'] for t in tgt}, key=int)
# 경쟁사 비교는 Target 이 실제로 다루는 품목군 안에서만 (사과 대 사과)
COMP_CATS = {t['x']['cat'] for t in tgt}
L = DATES[-1]
for scope in result:
    T_items = [t for t in tgt if scope == 'all' or t['woven']]
    tn_s = len(T_items)
    tcount = defaultdict(int); tcol_units = 0
    for t in T_items:
        for tg in t['tags']: tcount[tg] += 1
        tcol_units += sum(1 for tg in t['tags'] if tg[0] == 'Color')
    # 경쟁사 비교 범위: 최신 회차 · 범위 내 · 같은 품목군 · 디자인 단위
    cmp_ = {b: count(designs(b, L, scope, COMP_CATS)) for b in BRANDS}
    for tr in result[scope]['trends']:
        key = (tr['dim'], tr['name'])
        c = tcount.get(key, 0)
        tden = tcol_units if key[0] == 'Color' else tn_s
        tr['target'] = round(100 * c / tden, 2) if tden else 0
        tr['target_n'] = c
        sh = [100 * cmp_[b][0].get(key, 0) / denom(key, cmp_[b][1], cmp_[b][2]) for b in BRANDS if cmp_[b][1] >= 5 and denom(key, cmp_[b][1], cmp_[b][2])]
        tr['comp_cmp'] = round(S.mean(sh), 2) if sh else 0
        tr['comp_cmp_brands'] = [b for b in BRANDS if cmp_[b][0].get(key, 0) >= 2]
    result[scope]['target_n'] = tn_s

# 4) 점수 (자동 산출 초기값 — 대시보드 슬라이더로 조정) ----------------------------------
# 성장 25 · 확산 25 · 미국 상품화 25 · Target White Space 15 · 시장 차별화 10
# White Space 를 계산할 수 없는 요소(Target 이 다루지 않는 품목군 — 셔츠 등)는 그 15% 를 빼고 나머지 85% 로 환산한다
WEIGHTS = dict(s_growth=25, s_adopt=25, s_us=25, s_ws=15, s_gap=10)
def clamp(v): return max(0, min(100, v))
for scope in result:
    T = result[scope]['trends']
    gs = sorted(t['growth'] for t in T)
    for t in T:
        rank = sum(1 for g in gs if g <= t['growth']) / len(gs)                 # 성장률 백분위
        t['s_growth'] = round(clamp(100 * rank * (1 if t['growth'] > 0 else 0.6)))
        t['s_adopt'] = round(clamp(100 * len(t['adopt']) / len(BRANDS)))
        us = t['bus']                                                         # 미국 대중 시장 = Old Navy · Walmart (Target 은 White Space 에서 따로 본다)
        t['s_us'] = round(clamp(30 + 70 * min(1, us / max(t['aest'], 1)) if t['aest'] else (60 if us else 20)))
        t['s_gap'] = round(clamp(50 + 5 * (t['aest'] - us)))
        # Target White Space = (같은 품목군에서 하는 경쟁사 비율) × (Target 이 경쟁사만큼 안 하는 정도)
        if t['comp_cmp'] > 0:
            breadth = len(t['comp_cmp_brands']) / len(BRANDS)
            absence = 1 - min(1, t['target'] / t['comp_cmp'])
            t['s_ws'] = round(clamp(100 * breadth * absence))
        else:
            t['s_ws'] = None
        av = {k: w for k, w in WEIGHTS.items() if t[k] is not None}
        t['score'] = round(sum(t[k] * w for k, w in av.items()) / sum(av.values()), 1)
        t.pop('s_season', None)

# 5) 예시 상품(최신 회차, 트렌드별 최대 8개) -------------------------------------------
latest_keys = {f'{b}:{i}' for b in BRANDS for i, _ in ROUNDS.get(f'{b}|{DATES[-1]}', [])}
pr_latest = {f'{b}:{i}': p for b in BRANDS for i, p in ROUNDS.get(f'{b}|{DATES[-1]}', [])}
ex = {}
for scope in result:
    for t in result[scope]['trends']:
        key = (t['dim'], t['name']); arr = []
        for b in BRANDS:
            ks = [k for k in latest_keys if k.startswith(b + ':') and scope_ok(k, scope) and key in rec[k]['tags']]
            _seen=set(); ks=[k for k in ks if not (dkey(b, ITEMS[k]) in _seen or _seen.add(dkey(b, ITEMS[k])))]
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
            target_n=len(tgt), target_woven=sum(t['woven'] for t in tgt), target_depts=TGT_DEPTS,
            target_by_dept={d: [sum(1 for t in tgt if t['dept'] == d), sum(1 for t in tgt if t['dept'] == d and t['woven'])] for d in TGT_DEPTS}, comp_cats=sorted(COMP_CATS), built=DATES[-1], weights=WEIGHTS,
            taxonomy={d: [n for dd, n, _ in TAGS if dd == d] for d in DIMENSIONS if d != 'Color'} | {'Color': [c for c, _ in COLORS]},
            scope_counts={s: {b: result[s]['base'][b][DATES[-1]] for b in BRANDS} for s in result},
            row_counts={s: result[s]['rows'] for s in result}, unit='design')
json.dump(dict(meta=meta, EX=EXM, **result), open(out, 'w', encoding='utf-8'), ensure_ascii=False)
for s in result:
    T = sorted(result[s]['trends'], key=lambda t: -t['score'])
    print(s, len(T), meta['scope_counts'][s])
    for t in T[:15]: print(f"  {t['score']:5} {t['dim']:10} {t['name']:28} avg {t['avg']} g {t['growth']:+} adopt {len(t['adopt'])} tgt {t['target']} cmp {t['comp_cmp']} ws {t['s_ws']}")
