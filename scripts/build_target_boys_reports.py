#!/usr/bin/env python3
"""Build two Target Boys dashboards from authorized snapshots. No site requests.
Use the existing project's buyer workbook layout, with local approved media only.
"""
from pathlib import Path
from datetime import date, timedelta
from collections import Counter, defaultdict
from statistics import median
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit
from copy import copy
from io import BytesIO
import hashlib, json, re, shutil

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'incoming/target-boys'
BASE = ROOT / 'reports/target-boys'
BRANDS = {
    'pacsun-kids': 'PACSUN KIDS', 'converse': 'CONVERSE',
    'lands-end': "Lands' End", 'french-toast': 'French Toast',
    'childrens-place': "The Children's Place", 'hope-henry': 'Hope & Henry',
    'all-in-motion': 'All in Motion',
}
GROUPS = {
    'all-in-motion': ('BOYS ALL IN MOTION', ['all-in-motion'], 'Boys 전체 의류'),
    'national-bottom': ('BOYS NATIONAL BRAND · BOTTOM', list(BRANDS)[:6], 'Boys Bottom · 지정 6개 브랜드'),
}
BOTTOMS = {'Pants','Shorts','Jeans','Joggers','Sweatpants','Leggings','Other Bottoms'}
CATEGORIES = BOTTOMS | {'Tee & Top','Polo','Shirt','Sweater','Fleece & Sweatshirt','Outerwear','Active Top','Swimwear','Sets','Sleepwear','Underwear','Other Clothing'}
FABRICS = {'Knit','Woven','Denim','Other','Unknown'}
DAY = re.compile(r'20\d\d-\d\d-\d\d')
TCIN = re.compile(r'\d{6,15}')
DPCI = re.compile(r'\d{3}-\d{2}-\d{4}')
MEDIA = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.(?:jpg|jpeg|png|webp)',re.I)
PRICE = re.compile(r'\$?\s*\d+(?:\.\d{1,2})?(?:\s*[-–]\s*\$?\s*\d+(?:\.\d{1,2})?)?')
MARKER = re.compile(r'<!-- TARGET-BOYS:START -->.*?<!-- TARGET-BOYS:END -->',re.S)
TEXT_FIELDS = ('description','program','material','fit','fabric_detail','seller','age_size','vendor')
TAGS = {'TrueSize','Fabric','Quality','Style','Delivery','Comfort','Value','Other','Unknown'}

def e(x): return escape(str(x),quote=True)
def write(p,s):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(s,encoding='utf-8')
def save(p,x): write(p,json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def check_day(x):
    if not isinstance(x,str) or not DAY.fullmatch(x): raise ValueError(f'Invalid date {x!r}')
    return date.fromisoformat(x)
def integer(x,label,optional=True):
    if x is None and optional: return None
    if type(x) is not int or x < 0: raise ValueError(f'{label}: nonnegative integer required')
    return x
def textval(x,label,required=False):
    if x is None: x=''
    if not isinstance(x,str) or (required and not x.strip()): raise ValueError(f'{label}: invalid text')
    if any(ord(c)<32 and c not in '\n\r\t' for c in x): raise ValueError(f'{label}: control characters')
    return x.strip()
def price(x,optional=False):
    x=textval(x,'USD price')
    if not x and optional: return ''
    if not PRICE.fullmatch(x): raise ValueError(f'Invalid USD price {x!r}')
    parts=[float(n) for n in re.findall(r'\d+(?:\.\d{1,2})?',x)]
    if parts!=sorted(parts): raise ValueError(f'Invalid price range {x}')
    return ' - '.join(f'${v:.2f}' for v in parts)
def local_media(folder,name):
    if not name: return ''
    if not MEDIA.fullmatch(name): raise ValueError(f'Invalid media filename: {name}')
    p=folder/'media'/name
    if not p.is_file() or p.is_symlink() or p.stat().st_size>8_000_000: raise ValueError(f'Missing/invalid approved media: {p}')
    from PIL import Image
    with Image.open(p) as im:
        if im.width*im.height>30_000_000: raise ValueError(f'Image too large: {name}')
        im.verify()
    return name
def target_url(x,tcin):
    x=textval(x,'Target product URL',True)
    u=urlsplit(x)
    if u.scheme!='https' or u.netloc.lower() not in {'www.target.com','target.com'} or not u.path.startswith('/p/') or not re.search(r'/A-'+re.escape(tcin)+r'/?$',u.path):
        raise ValueError(f'Target PDP URL must match TCIN {tcin}')
    return x
def display(x): return '—' if x is None or x=='' else str(x)
def key(r): return r['brand'],r['style_id']
def brandname(b): return BRANDS[b]
def load_snapshot(p,group):
    d=read(p); day=p.parent.name; check_day(day)
    if d.get('date')!=day or d.get('market')!='US' or d.get('currency')!='USD' or d.get('retailer')!='Target.com' or d.get('group')!=group:
        raise ValueError(f'{p}: date/market/currency/retailer/group mismatch')
    if d.get('public_redistribution_authorized') is not True or d.get('complete_catalog') is not True:
        raise ValueError(f'{p}: complete, authorized catalog required')
    source=textval(d.get('source'),'source',True)
    brands=GROUPS[group][1]
    expected=d.get('expected_counts')
    if not isinstance(expected,dict) or set(expected)!=set(brands) or any(type(v) is not int or v<0 for v in expected.values()):
        raise ValueError(f'{p}: exact expected count required for every brand')
    if not isinstance(d.get('products'),list): raise ValueError(f'{p}: products array required')
    products=[]; seen=set(); tcins=set()
    for raw in d['products']:
        r={f:textval(raw.get(f),f,f=='description') for f in TEXT_FIELDS}
        b=raw.get('brand')
        if b not in brands or raw.get('age_group')!='Boys': raise ValueError(f'{p}: brand/group scope violation')
        cat=raw.get('category'); fabric=raw.get('fabric_group')
        if cat not in (BOTTOMS if group=='national-bottom' else CATEGORIES) or fabric not in FABRICS:
            raise ValueError(f'{p}: category/fabric outside scope: {cat} / {fabric}')
        sid=textval(raw.get('style_id'),'verified stable style ID',True)
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}',sid): raise ValueError(f'{p}: invalid style ID')
        tcin=textval(raw.get('tcin'),'PDP TCIN',True)
        dpci=textval(raw.get('dpci'),'DPCI')
        if not TCIN.fullmatch(tcin) or (dpci and not DPCI.fullmatch(dpci)): raise ValueError(f'{p}: invalid TCIN/DPCI')
        if (b,sid) in seen or tcin in tcins: raise ValueError(f'{p}: duplicate style/TCIN')
        seen.add((b,sid));tcins.add(tcin)
        seller=raw.get('seller_type')
        if seller not in ('Target','Target Plus') or not r['seller'] or (seller=='Target' and r['seller'].casefold()!='target') or (seller=='Target Plus' and r['seller'].casefold()=='target'):
            raise ValueError(f'{p}: verify seller type and actual seller')
        if group=='all-in-motion' and seller!='Target': raise ValueError('All in Motion is scoped to Target-direct')
        colors=raw.get('colors',[])
        sizes=raw.get('sizes',[])
        if not isinstance(colors,list) or not isinstance(sizes,list): raise ValueError('colors/sizes arrays required')
        colors=[{'name':textval(c.get('name'),'color name',True),'swatch_file':local_media(p.parent,textval(c.get('swatch_file'),'swatch file'))} for c in colors]
        sizes=[textval(s,'size',True) for s in sizes]
        if len(set(c['name'].casefold() for c in colors))!=len(colors) or len(set(sizes))!=len(sizes): raise ValueError('Duplicate colors/sizes')
        counts={k:integer(raw.get(k),k) for k in ('colorway_count','size_count','sku_count','review_count')}
        for k,values in [('colorway_count',colors),('size_count',sizes)]:
            if counts[k] is not None and counts[k]<len(values): raise ValueError(f'{k} less than listed values')
        rating=raw.get('rating')
        if rating is not None and (type(rating) not in (int,float) or not 0<=rating<=5): raise ValueError('Invalid rating')
        r.update(dict(brand=b,style_id=sid,tcin=tcin,dpci=dpci,age_group='Boys',category=cat,fabric_group=fabric,seller_type=seller,
          product_url=target_url(raw.get('product_url'),tcin),retail=price(raw.get('retail')),sale=price(raw.get('sale'),True),
          colors=colors,sizes=sizes,photo_file=local_media(p.parent,textval(raw.get('photo_file'),'photo file')),
          model_file=local_media(p.parent,textval(raw.get('model_file'),'model file')),rating=rating,**counts))
        products.append(r)
    counts=Counter(r['brand'] for r in products)
    if any(counts[b]!=expected[b] for b in brands):
        raise ValueError(f'{p}: incomplete catalog, observed={dict(counts)}, expected={expected}')
    # A confirmed zero is allowed for a temporarily empty brand, never inferred from lack of data.
    if not products: raise ValueError(f'{p}: refuse to publish an empty group')
    f=d.get('feedback')
    reviews=[]; coverage=None
    if f is not None:
        if not isinstance(f,dict) or f.get('complete') is not True: raise ValueError(f'{p}: feedback must be complete or null')
        start=check_day(f.get('period_start')); end=check_day(f.get('period_end'))
        if not start<=end<=check_day(day): raise ValueError('Invalid review period')
        if not isinstance(f.get('reviews'),list) or integer(f.get('expected_reviews'),'expected_reviews',False)!=len(f['reviews']):
            raise ValueError('Review count mismatch')
        review_ids=set()
        for raw in f['reviews']:
            b=raw.get('brand'); sid=textval(raw.get('style_id'),'review style ID',True)
            rid=textval(raw.get('review_id'),'review ID',True)
            rd=check_day(raw.get('review_date'))
            rating=integer(raw.get('rating'),'review rating',False)
            sentiment=raw.get('sentiment'); tag=raw.get('tag')
            if b not in brands or (b,rid) in review_ids or not start<=rd<=end or not 1<=rating<=5 or sentiment not in {'POS','NEG','NEUTRAL'} or tag not in TAGS:
                raise ValueError('Invalid/duplicate review: '+rid)
            review_ids.add((b,rid))
            reviews.append(dict(brand=b,style_id=sid,review_id=rid,review_date=rd.isoformat(),rating=rating,sentiment=sentiment,tag=tag,
                title=textval(raw.get('title'),'review title'),comment=textval(raw.get('comment'),'approved comment or summary')))
        coverage=(start.isoformat(),end.isoformat())
    return dict(date=day,source=source,products=products,feedback=reviews,coverage=coverage,folder=p.parent)

def kpis(items):
    return '<div class="kpis">'+''.join(f'<div class="k"><b>{e(display(v))}</b><span>{e(k)}</span></div>' for k,v in items)+'</div>'
def chips(counter):
    return '<div class="chips">'+''.join(f'<span>{e(n)} <b>{v}</b></span>' for n,v in sorted(counter.items()))+'</div>'
def media(group,day,name):
    return f'/Boys-woven/reports/target-boys/{group}/media/{day}/{name}' if name else ''
def img(group,day,name,cls='p'):
    return f'<img class="{cls}" loading="lazy" src="{e(media(group,day,name))}" alt="">' if name else ''
CSS='''*{box-sizing:border-box}body{font-family:-apple-system,"Segoe UI","Malgun Gothic",sans-serif;margin:0;background:#f6f6f4;color:#222}.wrap{max-width:1240px;margin:auto;padding:24px}a{color:#a50000}h1{font-size:26px;margin:7px 0}h2{font-size:18px;margin:26px 0 10px;border-left:4px solid #c00;padding-left:8px}h3{font-size:16px}.sub{color:#666;font-size:13px;line-height:1.7}.kpis,.chips,.actions{display:flex;gap:10px;flex-wrap:wrap;margin:12px 0}.k,.round,.box,.brand-card{background:white;border:1px solid #ddd;border-radius:9px;padding:14px}.k{min-width:125px}.k b{display:block;font-size:23px}.k span,.small{color:#666;font-size:12px}.chips span{background:#fff;border:1px solid #ddd;border-radius:15px;padding:5px 10px}.scroll{overflow:auto}table{border-collapse:collapse;background:white;width:100%;font-size:13px}td,th{padding:8px;border-bottom:1px solid #eee;text-align:left;vertical-align:top}th{background:#333;color:white}td img.p{width:72px;height:84px;object-fit:contain}.sw{width:19px;height:19px;object-fit:cover;border:1px solid #ccc;border-radius:50%;vertical-align:middle}.round{margin:10px 0}.actions a{background:#e8f4ed;color:#21653d;padding:8px 10px;border-radius:7px;font-weight:600;text-decoration:none}.brands{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}.brand-card{text-decoration:none;color:#222}.brand-card b{display:block}.status,.new,.neg,.pos{display:inline-block;font-weight:700;font-size:11px;border-radius:8px;padding:3px 7px;background:#eee}.new,.pos{color:#166534;background:#dcfce7}.neg{color:#991b1b;background:#fee2e2}.bar{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin:12px 0}.bar input{padding:9px;width:min(400px,100%);border:1px solid #bbb;border-radius:6px}.round a{font-weight:600}td{min-width:80px}td:nth-child(3){min-width:220px}nav{font-size:13px;margin:0 0 15px}.sale{color:#b91c1c}summary{cursor:pointer}'''
def page(group,title,body):
    return f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title><link rel="icon" href="/Boys-woven/favicon.svg"><style>{CSS}</style></head><body><main class="wrap"><nav><a href="/Boys-woven/">📊 Big Kids Hub</a> · <a href="/Boys-woven/reports/target-boys/{group}/">{e(GROUPS[group][0])}</a></nav>{body}</main></body></html>'
def product_table(group,day,rows,status):
    parts=['<div class="scroll"><table class="catalog"><thead><tr><th>Photo</th><th>DPCI / TCIN</th><th>Program · URL</th><th>Impression</th><th>소재 · 핏 · 원단</th><th>가격 (USD)</th><th>Guest rating</th></tr></thead><tbody>']
    for r in rows:
        sc=status[key(r)]
        colors=' '.join(img(group,day,c['swatch_file'],'sw')+e(c['name']) for c in r['colors'])
        pricehtml=f'<s>{e(r["retail"])}</s><br><b class="sale">{e(r["sale"])}</b>' if r['sale'] else e(r['retail'])
        parts.append(f'<tr><td>{img(group,day,r["photo_file"])}</td><td>{e(display(r["dpci"]))}<br>TCIN {e(r["tcin"])}<br><span class="small">{e(r["style_id"])}</span></td><td><a href="{e(r["product_url"])}" target="_blank" rel="noopener">{e(r["description"])}</a><br>{e(brandname(r["brand"]))} · {e(r["category"])}<br>{e(r["program"])}<br><span class="small">{e(r["seller_type"])} · {e(r["seller"])}</span><br><span class="{"new" if sc=="NEW" else "status"}">{sc}</span></td><td>{e(display(r["colorway_count"]))} 색 · {e(display(r["size_count"]))} 사이즈 · {e(display(r["sku_count"]))} SKU<br>{colors}<br>{e(" / ".join(r["sizes"]))}</td><td>{e(r["material"])}<br>{e(r["fit"])}<br>{e(r["fabric_group"])} · {e(r["fabric_detail"])}</td><td>{pricehtml}</td><td>{e(display(r["rating"]))} ★ · {e(display(r["review_count"]))}건</td></tr>')
    return ''.join(parts)+'</tbody></table></div>'
def summary(rows,status,changes,prior):
    prices=[]
    for r in rows:
        p=r['sale'] or r['retail']
        if ' - ' not in p: prices.append(float(p.replace('$','')))
    cols=[r['colorway_count'] for r in rows if r['colorway_count'] is not None]
    return [('카탈로그 품목',len(rows)),('컬러웨이',sum(cols) if cols else None),('중앙 가격 (단일 실판매가)',f'${median(prices):.2f}' if prices else None),('신상',sum(status[key(r)]=='NEW' for r in rows) if prior else None),('RETURNED',sum(status[key(r)]=='RETURNED' for r in rows) if prior else None),('가격 변동',len(changes) if prior else None),('할인 중',sum(bool(r['sale']) for r in rows))]
def links(day,brand=None,has_new=False):
    suffix='_'+brand if brand else ''
    return f'<div class="actions"><a href="All_Items_{day}{suffix}.xlsx" download>카탈로그 Excel</a>'+ (f'<a href="New_Arrivals_{day}{suffix}.xlsx" download>신상 Excel</a>' if has_new else '')+'</div>'
def safe_cell(sh,row,col,v):
    c=sh.cell(row,col,v)
    if isinstance(v,str): c.data_type='s'
    return c
def insert_image(sh,path,row,col,maxw,maxh):
    from PIL import Image as PImage,ImageOps
    from openpyxl.drawing.image import Image
    from openpyxl.utils import get_column_letter
    with PImage.open(path) as im:
        im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((maxw,maxh))
        b=BytesIO();im.save(b,'JPEG',quality=86)
    b.seek(0); sh.add_image(Image(b),f'{get_column_letter(col)}{row}')
def buyer_excel(path,rows,status,snap,group):
    from openpyxl import Workbook,load_workbook
    from openpyxl.styles import Font,PatternFill,Alignment,Border,Side
    from openpyxl.utils import get_column_letter
    from PIL import Image as PImage,ImageOps
    from openpyxl.drawing.image import Image
    # Same horizontal style-column layout and 12 core labels as current Old Navy buyer export.
    w=Workbook();w.remove(w.active)
    refs=sorted((ROOT/'reports/competitors/oldnavy').glob('*NewArrivals*.xlsx'))
    template=load_workbook(refs[-1]) if refs else None
    groups=defaultdict(list)
    for r in rows: groups[(r['fabric_group'],r['category'])].append(r)
    if not groups:
        s=w.create_sheet('No items');safe_cell(s,1,1,'No styles in confirmed scope for '+snap['date'])
    for (fabric,cat),items in sorted(groups.items()):
        title=(fabric+' - '+cat)[:31]
        s=w.create_sheet(title)
        ref=template.active if template else None
        labels=[GROUPS[group][0],'Vendor','Description','Photo','Retail Price','F. Contents','Colorways','Link','Model Shot','Style ID','Age · Gender','Swatch','Brand','Seller','TCIN','DPCI','Fit','Fabric','Sizes count','SKU count','Status','Rating','Review count','Source date']
        heights=[18,18,45,149.25,30,33,45,32.25,40,18,18,48,18,30,18,18,30,30,18,18,18,18,18,18]
        for row,label in enumerate(labels,1):
            safe_cell(s,row,1,label);s.row_dimensions[row].height=heights[row-1]
        s.column_dimensions['A'].width=24;s.freeze_panes='B3';s.sheet_view.showGridLines=False
        for col,r in enumerate(sorted(items,key=lambda x:(x['brand'],x['description'],x['style_id'])),2):
            s.column_dimensions[get_column_letter(col)].width=27
            pr=r['sale']+'\n(reg '+r['retail']+')' if r['sale'] else r['retail']
            vals=[cat,r['vendor'],r['description'],None,pr,r['material'],display(r['colorway_count'])+'\n'+' / '.join(c['name'] for c in r['colors']),r['product_url'],None,r['style_id'],'Boys · '+r['age_size'],None,brandname(r['brand']),r['seller_type']+' · '+r['seller'],r['tcin'],r['dpci'],r['fit'],r['fabric_group']+' · '+r['fabric_detail'],r['size_count'],r['sku_count'],status[key(r)],r['rating'],r['review_count'],snap['date']]
            for row,v in enumerate(vals,1): safe_cell(s,row,col,v)
            s.cell(8,col).hyperlink=r['product_url']
            for row,f,maxh in [(4,r['photo_file'],188),(9,r['model_file'],52)]:
                if f: insert_image(s,snap['folder']/'media'/f,row,col,175,maxh)
            sw=[c['swatch_file'] for c in r['colors'] if c['swatch_file']]
            if sw:
                # Keep swatches embedded, using only local approved media.
                size=max(1,min(60,192//len(sw)));strip=PImage.new('RGB',(size*len(sw),60),'white')
                for j,name in enumerate(sw):
                    with PImage.open(snap['folder']/'media'/name) as im: strip.paste(ImageOps.contain(im.convert('RGB'),(size,60)),(j*size,0))
                b=BytesIO();strip.save(b,'PNG');b.seek(0);s.add_image(Image(b),f'{get_column_letter(col)}12')
        for row in s.iter_rows():
            for c in row:
                if ref and c.row<=12:
                    src=ref.cell(c.row,1 if c.column==1 else 2)
                    for attr in ('font','fill','border','alignment','number_format','protection'): setattr(c,attr,copy(getattr(src,attr)))
                else:
                    c.alignment=Alignment(wrap_text=True,vertical='center',horizontal='center'); c.font=Font(name='Arial',size=10,bold=c.column==1,color='163A55');c.fill=PatternFill('solid',fgColor='E8F4ED' if c.column==1 else 'FFFFFF')
                    c.border=Border(bottom=Side(style='thin',color='DDDDDD'))
    if template: template.close()
    path.parent.mkdir(parents=True,exist_ok=True);w.save(path)

def feedback_excel(path,reviews,known,period):
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill,Alignment
    from openpyxl.utils import get_column_letter
    w=Workbook();s=w.active;s.title='Summary'
    count=Counter(r['sentiment'] for r in reviews)
    for row in [('Metric','Value'),('Coverage',period),('Stored reviews',len(reviews)),('POS',count['POS']),('NEG',count['NEG']),('NEUTRAL',count['NEUTRAL'])]: s.append(row)
    s.column_dimensions['A'].width=26;s.column_dimensions['B'].width=40
    headers=['Brand','TCIN','DPCI','Style ID','Product Name','Review Date','Rating','Sentiment','Tag','Review Title','Review Comment','Review ID','Target URL']
    for name,subset in [('All Reviews',reviews),('NEG',[r for r in reviews if r['sentiment']=='NEG']),('POS',[r for r in reviews if r['sentiment']=='POS']),('NEUTRAL',[r for r in reviews if r['sentiment']=='NEUTRAL'])]:
        s=w.create_sheet(name);s.append(headers);s.freeze_panes='F2'
        for n,r in enumerate(sorted(subset,key=lambda r:(r['review_date'],r['review_id']),reverse=True),2):
            p=known[(r['brand'],r['style_id'])]
            vals=[brandname(r['brand']),p['tcin'],p['dpci'],r['style_id'],p['description'],r['review_date'],r['rating'],r['sentiment'],r['tag'],r['title'],r['comment'],r['review_id'],p['product_url']]
            for j,v in enumerate(vals,1):safe_cell(s,n,j,v)
            s.cell(n,13).hyperlink=p['product_url'];s.row_dimensions[n].height=50
        for j,width in enumerate([21,15,15,22,52,15,11,14,16,30,72,24,45],1):s.column_dimensions[get_column_letter(j)].width=width
        s.auto_filter.ref=s.dimensions
    for s in w:
        for c in s[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='174E45')
        for row in s.iter_rows(min_row=2):
            for c in row:c.alignment=Alignment(wrap_text=True,vertical='top')
    path.parent.mkdir(parents=True,exist_ok=True);w.save(path)
def feedback_page(group,snap,known,reviewdb,new_reviews):
    out=BASE/group;day=snap['date'];feedback=snap['feedback'];cover=snap['coverage']
    if cover is None:
        return False
    period=' ~ '.join(cover); total=Counter(r['sentiment'] for r in feedback)
    body=f'<h1>Guest Feedback · {e(day)}</h1><p class="sub">리뷰 기간 {e(period)} · 수집 {e(day)} · 승인된 리뷰 또는 요약만 표시</p>'
    body+=kpis([('기간 작성 리뷰',len(feedback)),('코멘트 발생 스타일',len({(r['brand'],r['style_id']) for r in feedback})),('POS',total['POS']),('NEG',total['NEG']),('NEUTRAL',total['NEUTRAL']),('신규 수집',len(new_reviews)),('누적 DB',len(reviewdb))])
    body+=f'<div class="actions"><a href="Guest_Feedback_{day}.xlsx" download>회차 Feedback Excel</a><a href="Guest_Feedback_Cumulative_{day}.xlsx" download>누적 Feedback Excel</a></div>'
    feedback_excel(out/f'Guest_Feedback_{day}.xlsx',feedback,known,period)
    feedback_excel(out/f'Guest_Feedback_Cumulative_{day}.xlsx',list(reviewdb.values()),known,'Through '+day)
    neg_tags=Counter(r['tag'] for r in feedback if r['sentiment']=='NEG')
    neg_styles=Counter((r['brand'],r['style_id']) for r in feedback if r['sentiment']=='NEG')
    body+='<h2>이번 회차에서 드러난 것</h2>'
    if neg_styles:
        k,n=neg_styles.most_common(1)[0];body+=f'<p>NEG {total["NEG"]}건 중 최다 불만 스타일: {e(known[k]["description"])} ({n}건)</p>'
    body+='<h3>NEG 사유 분포</h3>'+ (chips(neg_tags) if neg_tags else '<p>확인된 NEG 리뷰 없음</p>')
    low=[r for r in snap['products'] if r['rating'] is not None and r['rating']<4 and (r['review_count'] or 0)>=10]
    body+='<h3>사이트 평점 4.0 미만 (리뷰 10건 이상)</h3>'+(''.join(f'<p>{e(brandname(r["brand"]))} · <a href="{e(r["product_url"])}">{e(r["description"])}</a> · {r["rating"]}★ ({r["review_count"]}건)</p>' for r in sorted(low,key=lambda r:r['rating'])) or '<p>확인된 해당 스타일 없음 (평점 미제공 제외)</p>')
    bybrand=defaultdict(list)
    for r in feedback:bybrand[r['brand']].append(r)
    for b in GROUPS[group][1]:
        rr=bybrand[b];body+=f'<h2 id="feedback-{b}">{e(brandname(b))} · {len(rr)}건</h2>'
        feedback_excel(out/f'Guest_Feedback_{day}_{b}.xlsx',rr,known,period)
        body+=f'<div class="actions"><a href="Guest_Feedback_{day}_{b}.xlsx" download>브랜드 Feedback Excel</a></div>'
        grouped=defaultdict(list)
        for r in rr:grouped[(b,r['style_id'])].append(r)
        for k,revs in sorted(grouped.items(),key=lambda item:(-sum(r['sentiment']=='NEG' for r in item[1]),item[0])):
            p=known[k];cc=Counter(r['sentiment'] for r in revs)
            body+=f'<div class="box"><b><a href="{e(p["product_url"])}">{e(p["description"])}</a></b><p class="small">DPCI {e(display(p["dpci"]))} · TCIN {e(p["tcin"])} · POS {cc["POS"]} / NEG {cc["NEG"]} · 누적 {sum((r["brand"],r["style_id"])==k for r in reviewdb.values())}건</p>'
            for r in sorted(revs,key=lambda r:r['review_date']):
                body+=f'<p>{e(r["review_date"])} · <span class="{r["sentiment"].lower()}">{r["sentiment"]}</span> · {e(r["tag"])} · {r["rating"]}★ · <b>{e(r["title"])}</b> — {e(r["comment"])}</p>'
            body+='</div>'
    cumulative=Counter((r['brand'],r['style_id']) for r in reviewdb.values() if r['sentiment']=='NEG')
    body+='<h2>누적 주의 스타일 (NEG 2건 이상)</h2>'
    body+=''.join(f'<p>{e(brandname(k[0]))} · {e(known[k]["description"])} · NEG {n}</p>' for k,n in cumulative.most_common() if n>=2) or '<p>해당 없음</p>'
    write(out/f'{day}-feedback.html',page(group,'Guest Feedback '+day,body))
    return True
def round_page(group,snap,prior,known,status,changes,details,removed,feedback_available):
    out=BASE/group;day=snap['date'];rows=snap['products'];title,brands,scope=GROUPS[group]
    body=f'<p class="sub">TARGET.COM · 격주 트래킹 · {"기준선" if not prior else "회차"}</p><h1>{e(title)} · {day}</h1><p class="sub">{e(scope)} · US / USD · 출처 {e(snap["source"])} · 비교 기준 {prior["date"] if prior else "최초 기준선"}</p>'
    body+=summary_html(rows,status,changes,prior)
    body+=links(day,has_new=any(v=='NEW' for v in status.values()))
    if feedback_available:body+=f'<div class="actions"><a href="{day}-feedback.html">💬 Guest Feedback</a><a href="Guest_Feedback_{day}.xlsx" download>Feedback Excel</a></div>'
    else:body+='<p class="sub">Guest Feedback: 승인된 리뷰 데이터 미제공 (0건으로 집계하지 않음).</p>'
    body+='<h2>Item type</h2>'+chips(Counter(r['category'] for r in rows))+'<h2>Brand</h2>'+chips(Counter({brandname(b):sum(r['brand']==b for r in rows) for b in brands}))+'<h2>Fabric</h2>'+chips(Counter(r['fabric_group'] for r in rows))+'<h2>판매자 구분</h2>'+chips(Counter(r['seller_type'] for r in rows))
    if not prior: body+='<div class="box">첫 회차 기준선입니다. 신상, DROPPED, RETURNED 및 가격 변동은 다음 회차부터 비교합니다.</div>'
    else:
        body+='<h2>직전 회차 대비 변경</h2>'+kpis([('NEW',sum(v=='NEW' for v in status.values())),('DROPPED / 이번 회차 미확인',len(removed)),('RETURNED',sum(v=='RETURNED' for v in status.values())),('가격 변경',len(changes)),('컬러·사이즈·SKU·판매자 등 변경',len(details))])
        if changes:
            body+='<div class="scroll"><table><tr><th>Brand</th><th>Style</th><th>이전 정가 / 판매가</th><th>현재 정가 / 판매가</th></tr>'
            for a,b in changes:body+=f'<tr><td>{e(brandname(b["brand"]))}</td><td>{e(b["description"])}</td><td>{e(a["retail"])} / {e(display(a["sale"]))}</td><td>{e(b["retail"])} / {e(display(b["sale"]))}</td></tr>'
            body+='</table></div>'
        if details:
            body+='<details><summary>컬러·사이즈·SKU·판매자 등 변경 상세</summary>'
            for a,b,fields in details:
                body+=f'<p><b>{e(b["description"])}</b> · '+ ' / '.join(f'{e(f)}: {e(display(a[f]))} → {e(display(b[f]))}' for f in fields)+'</p>'
            body+='</details>'
        if removed:
            body+='<details><summary>DROPPED (이번 회차 미확인; 판매 종료 확정 아님)</summary>'+''.join(f'<p>{e(brandname(r["brand"]))} · {e(r["style_id"])} · {e(r["description"])}</p>' for r in removed)+'</details>'
    body+='<h2>브랜드별 상세</h2><div class="brands">'+''.join(f'<a class="brand-card" href="#{b}"><b>{e(brandname(b))}</b>{sum(r["brand"]==b for r in rows)} 스타일</a>' for b in brands)+'</div>'
    body+='<div class="bar"><label for="query">카탈로그 검색</label><input id="query" type="search" placeholder="스타일, TCIN, 원단, 판매자"></div><p class="sub">미제공 DPCI·색상·사이즈·SKU·리뷰는 —. 중앙값은 단일 가격이 있는 스타일만; 가격 범위는 제외. 색상 합계는 제공된 수치만 합산.</p>'
    for b in brands:
        rs=[r for r in rows if r['brand']==b];news=[r for r in rs if status[key(r)]=='NEW']
        body+=f'<h2 id="{b}">{e(brandname(b))} · {len(rs)} 스타일</h2>'+summary_html(rs,status,[(a,c) for a,c in changes if c['brand']==b],prior)+links(day,b,has_new=bool(news))
        if feedback_available:body+=f'<div class="actions"><a href="{day}-feedback.html#feedback-{b}">Guest Feedback</a></div>'
        if news:body+=f'<h3>신상 {len(news)}건</h3>'+product_table(group,day,news,status)
        cats=defaultdict(list)
        for r in rs:cats[(r['fabric_group'],r['category'])].append(r)
        for (fabric,cat),items in sorted(cats.items()):
            body+=f'<h3>{e(fabric)} · {e(cat)} ({len(items)})</h3>'+product_table(group,day,items,status)
        if not rs:body+='<p>완전한 회차 데이터 기준 해당 브랜드 0개.</p>'
    body+='''<script>document.getElementById('query').addEventListener('input',e=>{const q=e.target.value.toLowerCase();document.querySelectorAll('.catalog tbody tr').forEach(r=>r.hidden=!r.textContent.toLowerCase().includes(q));});</script>'''
    write(out/f'{day}.html',page(group,title+' '+day,body))
def summary_html(rows,status,changes,prior):return kpis(summary(rows,status,changes,prior))

def build_index(group,stats):
    out=BASE/group;title,brands,scope=GROUPS[group]
    body=f'<p class="sub">TARGET.COM · 격주 트래킹</p><h1>{e(title)}</h1><p class="sub">{e(scope)} · US / USD · '+('Target 자체 판매' if group=='all-in-motion' else 'Target 직접 판매 + Target Plus')+'</p>'
    link='https://www.target.com/c/activewear-boys-clothing-kids/all-in-motion/-/N-5xty3Zq643lerbxbq' if group=='all-in-motion' else 'https://www.target.com/c/bottoms-boys-clothing-kids/-/N-5xty0'
    body+=f'<p><a href="{link}">Target.com 카테고리 ↗</a></p>'
    if not stats:
        body+='<div class="box"><b>첫 회차 수집 대기</b><p>게시 허가가 확인된 완전한 데이터가 입력되면 카탈로그, 변경 이력, Excel과 Guest Feedback을 게시합니다.</p></div>'
        body+='<div class="brands">'+''.join(f'<div class="brand-card"><b>{e(brandname(b))}</b>수집 대기</div>' for b in brands)+'</div>'
    else:
        st=stats[-1];day=st['date']
        body+=kpis([('카탈로그',st['styles']),('신상',st['new']),('가격 변동',st['price_changes']),('컬러웨이',st['colorways']),('리뷰 (회차)',st['reviews'])])
        body+='<h2>브랜드별 상세</h2><div class="brands">'+''.join(f'<a class="brand-card" href="{day}.html#{b}"><b>{e(brandname(b))}</b>{st["brands"][b]} 스타일 · {e(display(st["brand_new"][b]))} 신상</a>' for b in brands)+'</div>'
        body+='<h2>격주 회차</h2>'
        for st in reversed(stats):
            d=st['date']
            body+=f'<div class="round"><a href="{d}.html">{d} · {"기준선" if st["new"] is None else "격주 회차"}</a><p class="small">스타일 {st["styles"]} · 신상 {display(st["new"])} · 가격 변동 {display(st["price_changes"])}</p>'+links(d,has_new=bool(st['new']))
            if st['reviews'] is not None:body+=f'<div class="actions"><a href="{d}-feedback.html">Guest Feedback ({st["reviews"]}건)</a><a href="Guest_Feedback_{d}.xlsx" download>Feedback Excel</a></div>'
            body+='</div>'
    write(out/'index.html',page(group,title,body))

class CardsEnd(HTMLParser):
    def __init__(self,s):
        super().__init__(convert_charrefs=False);self.lines=s.splitlines(keepends=True);self.stack=[];self.ends=[]
    def handle_starttag(self,tag,attrs):
        if tag!='div':return
        classes=set(dict(attrs).get('class','').split())
        self.stack.append(('s-track' in classes,'cards' in classes and any(x[0] for x in self.stack)))
    def handle_endtag(self,tag):
        if tag!='div' or not self.stack:return
        _,cards=self.stack.pop()
        if cards:
            line,col=self.getpos();self.ends.append(sum(map(len,self.lines[:line-1]))+col)
def patch_home(stats):
    p=ROOT/'index.html';raw=MARKER.sub('',p.read_text(encoding='utf-8'))
    for g in GROUPS:
        if f'href="reports/target-boys/{g}/"' in raw:raise ValueError('Unexpected duplicate unmanaged Target Boys card')
    loc=CardsEnd(raw);loc.feed(raw)
    if len(loc.ends)!=1:raise ValueError(f'Expected one 격주 트래킹 cards container, found {len(loc.ends)}')
    cards=[]
    for group,(title,brands,scope) in GROUPS.items():
        st=stats[group][-1] if stats[group] else None
        day=st['date'] if st else '수집 대기'
        values=[('카탈로그',st['styles'] if st else None),('신상',st['new'] if st else None),('가격 변동',st['price_changes'] if st else None),('Guest Feedback',st['reviews'] if st else None)]
        foot='<div class="foot">'+''.join(f'<div><b>{e(display(v))}</b><span>{e(k)}</span></div>' for k,v in values)+'</div>'
        cards.append(f'<a class="card boy" href="reports/target-boys/{group}/"><div class="head"><span class="ico"><img alt="Target" class="blogo" src="/Boys-woven/assets/logos/target.png"></span><div><div class="t">{e(title)}</div><div class="d">{e(scope)} · T.COM 카탈로그 + Guest Feedback</div></div><span class="tag">{e(day)}</span></div>{foot}</a>')
    pos=loc.ends[0];write(p,raw[:pos]+'<!-- TARGET-BOYS:START -->'+''.join(cards)+'<!-- TARGET-BOYS:END -->'+raw[pos:])
def digest(snaps,group):
    h=hashlib.sha256(Path(__file__).read_bytes())
    for snap in snaps:
        p=snap['folder']/(group+'.json');h.update(p.read_bytes())
        names={n for r in snap['products'] for n in [r['photo_file'],r['model_file'],*(c['swatch_file'] for c in r['colors'])] if n}
        for n in sorted(names):h.update(n.encode());h.update((snap['folder']/'media'/n).read_bytes())
    return h.hexdigest()
def build_group(group,snaps):
    out=BASE/group;state=out/'state.json';fp=digest(snaps,group)
    existing={p.stem for p in out.glob('20??-??-??.html')}
    if existing-{s['date'] for s in snaps}:raise ValueError(f'{group}: prior source snapshot missing; never delete prior inputs')
    if state.exists() and (out/'index.html').exists():
        old=read(state)
        if old.get('fingerprint')==fp and all((out/p).is_file() for p in old.get('files',[])):
            return old['stats']
    stats=[];prior=None;known={};reviewdb={};history={};generated=set()
    for snap in snaps:
        day=snap['date'];current={key(r):r for r in snap['products']};old={key(r):r for r in prior['products']} if prior else {}
        status={k:('BASELINE' if not prior else 'ACTIVE' if k in old else 'RETURNED' if k in known else 'NEW') for k in current}
        removed=[r for k,r in old.items() if k not in current]
        changes=[(old[k],r) for k,r in current.items() if k in old and (r['retail'],r['sale'])!=(old[k]['retail'],old[k]['sale'])]
        # Compare factual data; image filenames are deliberately ignored.
        details=[]
        for k,r in current.items():
            if k in old:
                a=old[k]
                fields=[f for f in ('colorway_count','size_count','sku_count','sizes','seller','seller_type','fabric_group','fabric_detail','material','fit') if a[f]!=r[f]]
                if [c['name'] for c in a['colors']]!=[c['name'] for c in r['colors']]:fields.append('colors')
                if fields:details.append((a,r,fields))
        known.update(current)
        for k,r in current.items():
            oldstate=history.get(k,{})
            history[k]={**r,'first':oldstate.get('first',day),'last':day,'status':'ACTIVE'}
        for r in removed:history[key(r)]['status']='DROPPED'
        new_reviews=[]
        for r in snap['feedback']:
            if (r['brand'],r['style_id']) not in known: raise ValueError(f'{group} {day}: review references unknown style ID')
            k=(r['brand'],r['review_id'])
            if k not in reviewdb:new_reviews.append(r)
            elif reviewdb[k]['style_id']!=r['style_id']:raise ValueError('Review ID changed style')
            reviewdb[k]=r
        for r in snap['products']:
            for name in [r['photo_file'],r['model_file'],*(c['swatch_file'] for c in r['colors'])]:
                if name:
                    dst=out/'media'/day/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(snap['folder']/'media'/name,dst)
        for b in [None]+GROUPS[group][1]:
            rows=[r for r in snap['products'] if b is None or r['brand']==b];suffix='_'+b if b else ''
            buyer_excel(out/f'All_Items_{day}{suffix}.xlsx',rows,status,snap,group)
            generated.add(f'All_Items_{day}{suffix}.xlsx')
            news=[r for r in rows if status[key(r)]=='NEW']
            if news:
                n=f'New_Arrivals_{day}{suffix}.xlsx';buyer_excel(out/n,news,status,snap,group);generated.add(n)
        fb=feedback_page(group,snap,known,reviewdb,new_reviews)
        if fb:
            generated.update([f'{day}-feedback.html',f'Guest_Feedback_{day}.xlsx',f'Guest_Feedback_Cumulative_{day}.xlsx',*(f'Guest_Feedback_{day}_{b}.xlsx' for b in GROUPS[group][1])])
        round_page(group,snap,prior,known,status,changes,details,removed,fb)
        generated.add(f'{day}.html')
        diff={'date':day,'previous':prior['date'] if prior else None,'new':[list(k) for k,v in status.items() if v=='NEW'],'returned':[list(k) for k,v in status.items() if v=='RETURNED'],'dropped':[list(key(r)) for r in removed],'price_changes':[{'brand':b['brand'],'style_id':b['style_id'],'old':a['retail'],'new':b['retail'],'old_sale':a['sale'],'new_sale':b['sale']} for a,b in changes]}
        save(out/f'{day}-diff.json',diff);generated.add(f'{day}-diff.json')
        color=[r['colorway_count'] for r in snap['products'] if r['colorway_count'] is not None]
        stats.append(dict(date=day,styles=len(current),new=sum(v=='NEW' for v in status.values()) if prior else None,price_changes=len(changes) if prior else None,colorways=sum(color) if color else None,reviews=len(snap['feedback']) if fb else None,brands={b:sum(r['brand']==b for r in current.values()) for b in GROUPS[group][1]},brand_new={b:sum(k[0]==b and v=='NEW' for k,v in status.items()) if prior else None for b in GROUPS[group][1]}))
        prior=snap
    # Remove obsolete generated links/files only when a corrected snapshot no longer warrants them.
    if state.exists():
        for name in set(read(state).get('files',[]))-generated:
            if re.fullmatch(r'(?:New_Arrivals_|Guest_Feedback_)[A-Za-z0-9_-]+\.xlsx|20\d\d-\d\d-\d\d-feedback\.html',name):
                (out/name).unlink(missing_ok=True)
    build_index(group,stats)
    if snaps:
        save(out/'catalog.json',{'generated':snaps[-1]['date'],'count':len(history),'items':list(history.values())})
        save(out/'feedback_db.json',list(reviewdb.values()))
    save(state,{'fingerprint':fp,'stats':stats,'files':sorted(generated)})
    return stats

def main():
    # Validate all files and cross-round feedback style links before publishing any reports.
    snaps={}
    for group in GROUPS:
        paths=sorted(SOURCE.glob(f'20??-??-??/{group}.json')) if SOURCE.exists() else []
        snaps[group]=[load_snapshot(p,group) for p in paths]
        known=set();review_styles={}
        for snap in snaps[group]:
            known.update(key(r) for r in snap['products'])
            for r in snap['feedback']:
                k=(r['brand'],r['review_id'])
                if (r['brand'],r['style_id']) not in known or (k in review_styles and review_styles[k]!=r['style_id']): raise ValueError('Invalid historical review link')
                review_styles[k]=r['style_id']
    stats={group:build_group(group,rows) for group,rows in snaps.items()}
    patch_home(stats)
    for group,v in stats.items(): print(group, len(v),'rounds',v[-1] if v else 'baseline pending')

if __name__=='__main__':main()
