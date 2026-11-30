#!/usr/bin/env python3
"""Build verified Target department reports from browser-exported JSON, no network calls.

Input: incoming/YYYY-MM-DD/dept-N.json with complete:true, expected_results and
products list. Each product MUST have a PDP-verified dpci. Never infer department
from category URLs. A complete run is required to mark products DROPPED.
"""
import argparse
import datetime as dt
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / 'config/departments.json').read_text(encoding='utf-8'))
AID = re.compile(r'^\d{6,15}$')
PRICE = re.compile(r'^\$?\s*(\d+(?:\.\d{1,2})?)')

def load(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None

def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

def price_number(value):
    m = PRICE.match(str(value))
    if not m: raise ValueError(f'Invalid price: {value!r}')
    return float(m.group(1))

def normalize(p, dept, class_code=None, brand=None):
    aid = str(p.get('aid', '')).strip()
    dpci = str(p.get('dpci', '')).strip()
    if not AID.fullmatch(aid): raise ValueError(f'Invalid AID: {aid!r}')
    if not re.fullmatch(r'\d{3}-\d{2}-\d{4}', dpci):
        raise ValueError(f'PDP-verified DPCI required for {aid}: {dpci!r}')
    if dpci[:3] != dept: return None
    if class_code and dpci[4:6] != class_code: return None
    if brand:
        actual = str(p.get("brand", "")).strip()
        if not actual: raise ValueError(f"PDP brand required for {aid}")
        if actual.casefold() != brand.casefold(): return None
    if not str(p.get('name', '')).strip(): raise ValueError(f'Name missing: {aid}')
    price = str(p.get('price', '')).strip()
    price_number(price)
    return {"aid":aid,"dpci":dpci,"name":str(p['name']).strip(),"price":price,
            "material":str(p.get('material','')),"fit":str(p.get('fit','')),
            "fabric":str(p.get('fabric','')),"type":str(p.get('type','')),
            "uuid":str(p.get('uuid','')),"colors":p.get('colors',[]),
            "ncolor":int(p.get('ncolor',len(p.get('colors',[])))),
            "nsize":int(p.get('nsize',0)),"sku":int(p.get('sku',0))}

def report_html(name, date, current, events):
    def esc(x): return html.escape(str(x), quote=True)
    rows = []
    for p in sorted(current.values(), key=lambda x:(x['name'].lower(),x['aid'])):
        url = 'https://www.target.com/p/-/A-' + p['aid']
        rows.append('<tr>' + ''.join('<td>'+c+'</td>' for c in [
            esc(p['dpci']),f'<a href="{esc(url)}">{esc(p["name"])}</a>',esc(p['price']),
            esc(p['material']),esc(p['fit']),esc(p['fabric']),esc(p['ncolor'])]) + '</tr>')
    summary = ' · '.join(f'{key}: {len(events[key])}' for key in ['new','dropped','returned','changes'])
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>'+esc(name)+' '+esc(date)+'</title><style>body{font:16px system-ui;margin:2rem auto;max-width:1200px;padding:0 1rem;background:#f8fafc;color:#172033}table{border-collapse:collapse;width:100%;background:white}td,th{border:1px solid #ddd;padding:9px;text-align:left}th{background:#e8eef8}tr:nth-child(even){background:#f7f9fc}a{color:#1458a7}</style>'
            '<h1>'+esc(name)+'</h1><p>Verified PDP DPCI · '+esc(date)+'</p><p>Current: '+str(len(current))+' · '+esc(summary)+'</p>'
            '<table><thead><tr><th>DPCI</th><th>Product</th><th>Retail</th><th>Material</th><th>Fit</th><th>Fabric</th><th>Colorways</th></tr></thead><tbody>'
            +''.join(rows)+'</tbody></table></html>')

REPORT_CSS = 'body{font-family:-apple-system,"Segoe UI","Malgun Gothic",sans-serif;margin:0;background:#f6f6f4;color:#222}\n.wrap{max-width:1200px;margin:0 auto;padding:24px}\na{color:#b00}h1{font-size:24px;margin:6px 0}h2{font-size:18px;margin:28px 0 10px;border-left:4px solid #cc0000;padding-left:8px}\n.sub{color:#666;font-size:13px}.kpis{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}\n.k{background:#fff;border:1px solid #e3e3e3;border-radius:8px;padding:12px 16px;min-width:140px}.k b{display:block;font-size:22px}\n.k span{font-size:12px;color:#666}table{border-collapse:collapse;width:100%;background:#fff;font-size:13px}\nth{background:#333;color:#fff;text-align:left;padding:8px;position:sticky;top:0}td{border-bottom:1px solid #eee;padding:6px 8px;vertical-align:top}\ntd img.p{width:72px;height:72px;object-fit:cover;border-radius:4px;background:#eee}.sw{display:inline-block;width:16px;height:16px;border-radius:50%;border:1px solid #ccc;margin:1px;background-size:cover;vertical-align:middle}\n.nav{font-size:13px;margin-bottom:8px}.bar{display:flex;gap:8px;align-items:center;margin:8px 0}.bar input{padding:6px 10px;border:1px solid #ccc;border-radius:6px;width:260px}\n.tag{display:inline-block;background:#eee;border-radius:10px;padding:1px 8px;font-size:11px;margin:1px}'

def report_349(name,date,current,events):
    from statistics import median
    esc=lambda x: html.escape(str(x),quote=True)
    def img(uid):
        return ('<img class="p" loading="lazy" src="https://target.scene7.com/is/image/Target/GUEST_'+uid+'?wid=144">') if re.fullmatch(r'[a-fA-F0-9-]{36}',str(uid)) else ''
    rows=[]
    for p in sorted(current.values(),key=lambda p:(p['type'],p['name'])):
        colors=[]
        for c in p['colors']:
            if isinstance(c,dict): colors.append(img(c.get('u',''))+esc(c.get('n','')))
            elif isinstance(c,list) and c: colors.append(img(c[1] if len(c)>1 else '')+esc(c[0]))
            else: colors.append(esc(c))
        status='NEW' if p['aid'] in events['new'] else 'RETURNED' if p['aid'] in events['returned'] else 'ACTIVE'
        rows.append('<tr><td>'+img(p['uuid'])+'</td><td>'+esc(p['dpci'])+'</td><td><a href="https://www.target.com/p/-/A-'+p['aid']+'">'+esc(p['name'])+'</a><br>'+esc(p['type'])+' · '+status+'</td><td>'+' '.join(colors)+'</td><td>'+esc(p['material'])+' · '+esc(p['fit'])+' · '+esc(p['fabric'])+'</td><td>'+esc(p['price'])+'</td></tr>')
    kpis=[(len(current),'카탈로그 품목'),(sum(p['ncolor'] for p in current.values()),'컬러웨이'),('$'+format(median(price_number(p['price']) for p in current.values()),'.2f'),'중앙 가격')]
    tiles=''.join('<div class="k"><b>'+esc(v)+'</b><span>'+label+'</span></div>' for v,label in kpis)
    changes=' · '.join(k.upper()+': '+str(len(v)) for k,v in events.items())
    return '<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(name)+'</title><style>'+REPORT_CSS+'</style><div class="wrap"><div class="nav"><a href="../../">Big Kids Hub</a></div><h1>'+esc(name)+'</h1><p class="sub">그리드 수집 '+esc(date)+' · Guest Feedback 미연결</p><a id="dept-excel" href="../../exports/">카탈로그 Excel 다운로드</a><script>fetch("../../exports/latest.json").then(r=>r.json()).then(d=>{if(d.departments?.includes("349"))document.getElementById("dept-excel").href="../../exports/"+d.path.replace("All_Departments.xlsx","D349.xlsx")}).catch(()=>{});</script><div class="kpis">'+tiles+'</div><p>'+esc(changes)+'</p><a href="'+esc(date)+'-diff.json">변경 이력 JSON</a><table><thead><tr><th>Photo</th><th>DPCI</th><th>Program · URL</th><th>Impression</th><th>소재 · 핏 · 원단</th><th>가격</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table></div></html>'

def process(dept, date, root):
    spec = CFG[dept]
    src = root / 'incoming' / date / f'dept-{dept}.json'
    raw = load(src)
    if raw is None:
        print(f'SKIP D{dept}: missing {src}')
        return False
    if raw.get('complete') is not True: raise ValueError(f'D{dept}: complete:true required')
    if raw.get('date') != date: raise ValueError(f'D{dept}: date mismatch')
    products = raw.get('products')
    if not isinstance(products,list) or not products: raise ValueError(f'D{dept}: empty products')
    expected = raw.get('expected_results')
    if type(expected) is not int or expected != len(products):
        raise ValueError(f'D{dept}: expected_results must match total unique category AIDs (pre DPCI filtering)')
    if len({str(p.get('aid','')) for p in products}) != len(products):
        raise ValueError(f'D{dept}: duplicate AID in input')
    current = {}
    for p in products:
        item = normalize(p,spec['dpci'],spec.get('class'),spec.get('brand'))
        if item: current[item['aid']] = item
    if not current: raise ValueError(f'D{dept}: no matching PDP DPCI; refuse to publish')
    dest = root / 'reports' / f'dept-{dept}'
    history_file = dest / 'history.json'
    history = load(history_file) or {"items":{},"rounds":[]}
    if date in history['rounds']: raise ValueError(f'D{dept}: date already processed')
    known = history['items']
    prev_active = {aid for aid,p in known.items() if p['status']=='ACTIVE'}
    curr_ids = set(current)
    new = sorted(curr_ids-set(known))
    dropped = sorted(prev_active-curr_ids)
    returned = sorted(aid for aid in curr_ids & set(known) if known[aid]['status']=='DROPPED')
    changes = []
    for aid,p in current.items():
        if aid in known and abs(price_number(known[aid]['price'])-price_number(p['price']))>0.004:
            changes.append({'aid':aid,'old':known[aid]['price'],'new':p['price']})
    for aid in dropped: known[aid]['status']='DROPPED'
    for aid,p in current.items():
        first = known[aid]['first'] if aid in known else date
        known[aid] = {**known.get(aid,{}),**p,'first':first,'last':date,'status':'ACTIVE'}
    history['rounds'].append(date)
    events = {'new':new,'dropped':dropped,'returned':returned,'changes':changes}
    save(history_file,history)
    save(dest/'catalog.json',{'generated':date,'count':len(known),'items':list(known.values())})
    save(dest/f'{date}-diff.json',events)
    page = report_349(spec['name'],date,current,events) if dept == "349" else report_html(spec['name'],date,current,events)
    (dest/f'{date}.html').write_text(page,encoding='utf-8')
    (dest/'index.html').write_text(page,encoding='utf-8')
    print(f'D{dept}: {len(current)} active, {len(new)} new, {len(dropped)} dropped, {len(returned)} returned, {len(changes)} price changes')
    return True

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--date',default=dt.date.today().isoformat())
    parser.add_argument('--root',type=Path,default=ROOT)
    args=parser.parse_args()
    dt.date.fromisoformat(args.date)
    errors=[]
    for dept in CFG:
        try: process(dept,args.date,args.root)
        except (ValueError,TypeError,KeyError) as exc: errors.append(f'D{dept}: {exc}')
    if errors: raise SystemExit('\n'.join(errors))

if __name__=='__main__': main()
