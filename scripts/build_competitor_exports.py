from pathlib import Path
from copy import copy
from io import BytesIO
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.parse import urlparse
import hashlib, os, json
from PIL import Image as PILImage, ImageOps
from openpyxl import load_workbook
from openpyxl.drawing.image import Image as XLImage
import re
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'reports/competitors'
BRANDS='walmart oldnavy gap abercrombie zara cottonon hm ao76 tns bellerose hanna pacsun'.split()
LOCAL_BRANDS={'next':'NEXT','ms':'MS'}
HEAD=['Brand','Collection Date','Age','Category','ID','Product Description','Program','Product URL','Photo URL','Colorways','Colors','Swatch URLs','Material / Fit / Vendor','Retail Price','Sale Price','Review','Status','Source Report']
def text(el): return el.get_text(' ',strip=True) if el else ''
def parse(p):
 if p.parent.name=='next':
  from build_next_reports import export_rows
  return export_rows(p.stem)
 if p.parent.name=='ms':
  from build_ms_reports import export_rows
  return export_rows(p.stem)
 s=BeautifulSoup(p.read_text(encoding='utf-8'),'html.parser'); h=next(x for x in s.find_all('h2') if '전 품목' in text(x)); expected=int(re.search(r'[\d,]+',text(h)).group().replace(',','')); new=set(); age=cat=''; rows=[]
 for t in s.select('table.rt'):
  if t.sourceline<h.sourceline:
   prev=t.find_previous(['h2','h3']);
   if '신상' in text(prev): new.update(text(x) for x in t.select('td.id'))
 for el in h.find_all_next(['h2','h3','table']):
  if el.name=='h2': age=text(el).split(' · ')[0]
  elif el.name=='h3': cat=text(el).split(' · ')[0]
  elif 'rt' in el.get('class',[]):
   for tr in el.select('tr'):
    td=tr.find_all('td',recursive=False)
    if len(td)<6: continue
    ident=text(td[1]); imp=td[3]; pr=td[5]; a=td[2].select_one('a[href]'); img=td[0].select_one('img'); colors=[x.get('title') or x.get('alt') or text(x) for x in imp.select('.sw,.chip')]; retail=text(pr.select_one('s') or pr.select_one('b')); sale=text(pr.select_one('.sale'))
    rows.append([p.parent.name,p.stem,age,cat,ident,text(td[2].select_one('.nm')),text(td[2].select_one('.st')),a.get('href','') if a else '',img.get('src','') if img else '',text(imp.select_one('.n')), ' | '.join(colors),' | '.join(x.get('src','') for x in imp.select('img.sw')),text(td[4]),retail,sale,text(td[6]) if len(td)>6 else '', 'New' if ident in new else '',str(p.relative_to(ROOT)), text(td[4].select_one('.m2')), text(td[4].select_one('.mat')).split('Vendor:')[0].strip(), text(pr.select_one('.off'))])
 if len(rows)!=expected: raise ValueError(f'{p}: {len(rows)} != {expected}')
 return rows

CACHE=ROOT/'.competitor-image-cache'
OFFLINE=os.environ.get('COMP_OFFLINE')=='1'
from functools import lru_cache
@lru_cache(maxsize=4096)
def fetch_image(url):
 # Local-brand photos come only from explicitly authorized, locally supplied media.
 local_brand=next((b for b in LOCAL_BRANDS if url.startswith(f'/Boys-woven/reports/competitors/{b}/media/')),None)
 if local_brand:
  prefix=f'/Boys-woven/reports/competitors/{local_brand}/media/'
  local_root=(BASE/local_brand/'media').resolve()
  local=(local_root/url[len(prefix):]).resolve()
  if not local.is_relative_to(local_root) or not local.is_file(): return None
  try:
   with PILImage.open(local) as im:
    im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((300,300)); out=BytesIO(); im.save(out,'JPEG',quality=82); return out.getvalue()
  except Exception: return None
 if not url.startswith('https://'): return None
 key=hashlib.sha256(url.encode()).hexdigest(); path=CACHE/(key+'.jpg')
 if path.exists(): return path.read_bytes()
 if OFFLINE: return None
 try:
  with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=8) as r:
   raw=r.read(8_000_001)
  if len(raw)>8_000_000: return None
  with PILImage.open(BytesIO(raw)) as im:
   im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((300,300)); out=BytesIO(); im.save(out,'JPEG',quality=82)
  CACHE.mkdir(exist_ok=True); path.write_bytes(out.getvalue()); return out.getvalue()
 except Exception: return None

def image_at(sheet,raw,col,row,maxw,maxh):
 if not raw: return False
 im=XLImage(BytesIO(raw)); scale=min(maxw/im.width,maxh/im.height); im.width=int(im.width*scale); im.height=int(im.height*scale); sheet.add_image(im,f'{get_column_letter(col)}{row}'); return True

def write(path,groups):
 w=Workbook(); w.remove(w.active); missing=0
 for brand,rows in groups.items():
  folder=BASE/brand; templates=sorted((BASE/'oldnavy' if brand in LOCAL_BRANDS else folder).glob('*NewArrivals*.xlsx')); template=load_workbook(templates[-1]) if templates else None
  bycat=defaultdict(list)
  for r in rows: bycat[r[3] or 'Other'].append(r)
  order=([c for c in template.sheetnames if c in bycat] if template else [])+[c for c in bycat if not template or c not in template.sheetnames]
  urls={u for r in rows for u in [r[8],*r[11].split(' | ')] if u and (brand not in LOCAL_BRANDS or u.startswith(f'/Boys-woven/reports/competitors/{brand}/media/'))}
  with ThreadPoolExecutor(max_workers=16) as pool: imgs=dict(zip(sorted(urls),pool.map(fetch_image,sorted(urls))))
  for cat in order:
   name=(cat if len(groups)==1 else brand+' '+cat); name=re.sub(r'[\\/*?:\[\]]','-',name)[:31]; sh=w.create_sheet(name)
   ref=(template[cat] if cat in template.sheetnames else template.active) if template else None
   labels=['M&S' if brand=='ms' else brand.upper(),'Vendor','Description','Photo','Retail Price (GBP)' if brand=='ms' else 'Retail Price','F. Contents','Colorways','Link','Model Shot','Style ID','Age · Gender','Swatch']
   for i,label in enumerate(labels,1):
    sh.cell(i,1,label); sh.row_dimensions[i].height=(ref.row_dimensions[i].height if ref else [17.4,17.4,45,149.25,30,33,45,32.25,40,17.4,17.4,48][i-1])
    sh.column_dimensions['A'].width=18; sh.freeze_panes='B3'; sh.sheet_view.showGridLines=False
   for col,r in enumerate(bycat[cat],2):
    sh.column_dimensions[get_column_letter(col)].width=27
    price=r[14]+('\n(reg '+r[13]+(' · '+r[20] if r[20] else '')+')' if r[14] else '') if r[14] else r[13]
    vals=[cat,r[18].removeprefix('Vendor:').strip(),r[5],None,price,r[19],r[9]+'\n'+r[10],r[7],None,r[4],r[2],None]
    for i,v in enumerate(vals,1):
     c=sh.cell(i,col,v); c.data_type='s' if isinstance(v,str) else c.data_type
    if r[7].startswith('https://'): sh.cell(8,col).hyperlink=r[7]
    if not image_at(sh,imgs.get(r[8]),col,4,175,188) and r[8]: sh.cell(4,col,'Photo URL').hyperlink=r[8]; missing+=1
    sw=[imgs.get(u) for u in r[11].split(' | ') if u]; sw=[x for x in sw if x]
    if sw:
     strip=PILImage.new('RGB',(192,60),'white'); size=min(60,192//len(sw))
     for j,raw in enumerate(sw):
      with PILImage.open(BytesIO(raw)) as im: strip.paste(ImageOps.contain(im,(size,60)),(j*size,0))
     out=BytesIO(); strip.save(out,'PNG'); image_at(sh,out.getvalue(),col,12,192,60)
    elif r[11]: sh.cell(12,col,'Swatch URL').hyperlink=r[11].split(' | ')[0]
   for row in sh.iter_rows():
    for c in row:
     if ref:
      src=ref.cell(c.row,1 if c.column==1 else 2)
      for attr in ('font','fill','border','alignment','number_format','protection'): setattr(c,attr,copy(getattr(src,attr)))
     else:
      c.alignment=Alignment(wrap_text=True,vertical='center',horizontal='center'); c.font=Font(bold=c.column==1 or c.row==1,color='163A55'); c.fill=PatternFill('solid',fgColor='E8F4ED' if c.column==1 else 'FFFFFF')
  if template: template.close()
 path.parent.mkdir(parents=True,exist_ok=True); w.save(path); print(path.name,'photo fallback',missing,flush=True)

def patch(p,body):
 s=p.read_text(encoding='utf-8'); s=re.sub(r'<!-- COMP-EXPORT:START -->.*?<!-- COMP-EXPORT:END -->','',s,flags=re.S); block='<!-- COMP-EXPORT:START --><div style="padding:14px;margin:12px 0;background:#e8f4ed;border-radius:8px;color:#163a55">'+body+'</div><!-- COMP-EXPORT:END -->'; m=re.search(r'<div class="wrap"[^>]*>',s); pos=m.end() if m else s.lower().index('</body>'); p.write_text(s[:pos]+block+s[pos:],encoding='utf-8')
def patch_rounds(p):
 raw=p.read_text(encoding='utf-8'); raw=re.sub(r'<!-- COMP-EXPORT:START -->.*?<!-- COMP-EXPORT:END -->','',raw,flags=re.S)
 raw=re.sub(r'<!-- COMP-ROUND:START -->.*?<!-- COMP-ROUND:END -->','',raw,flags=re.S)
 pattern=r'(<a\b[^>]*class="round"[^>]*href="(20\d\d-\d\d-\d\d)\.html"[^>]*>.*?</a>)'
 def add(m):
  date=m.group(2); name=f'All_Items_{date}.xlsx'
  if not (p.parent/name).exists(): return m.group(0)
  return m.group(1)+f'<!-- COMP-ROUND:START --><a class="comp-round-download" href="{name}" download>📊 Excel 다운로드</a><!-- COMP-ROUND:END -->'
 raw,n=re.subn(pattern,add,raw,flags=re.S)
 if not n: raise ValueError(f'No round cards: {p}')
 css='<style id="comp-round-css">.round:has(+ .comp-round-download){padding-right:190px;position:relative}.comp-round-download{display:block;position:relative;float:right;margin:-62px 20px 0 0;padding:9px 12px;background:#e8f4ed;color:#217346;border-radius:8px;font-weight:700;z-index:2}@media(max-width:600px){.round:has(+ .comp-round-download){padding-right:20px}.comp-round-download{float:none;margin:-8px 0 12px;text-align:right}}</style>'
 raw=re.sub(r'<style id="comp-round-css">.*?</style>','',raw,flags=re.S); raw=raw.replace('</head>',css+'</head>'); p.write_text(raw,encoding='utf-8')

def main():
 dates={}; total=0
 for brand in BRANDS+[b for b in LOCAL_BRANDS if any((BASE/b).glob('20??-??-??.html'))]:
  folder=BASE/brand; links=[]
  for p in sorted(folder.glob('20??-??-??.html'),reverse=True):
   rows=parse(p); total+=len(rows); dates.setdefault(p.stem,{})[brand]=rows; name=f'All_Items_{p.stem}.xlsx'; write(folder/name,{brand:rows}); link=f'<a href="{name}" download>📊 {p.stem} 전 품목 Excel ({len(rows):,})</a>'
   if brand in LOCAL_BRANDS:
    new_rows=[r for r in rows if r[16]=='New']
    new_path=folder/f'{LOCAL_BRANDS[brand]}_Kids_NewArrivals_{p.stem}.xlsx'
    if new_rows:
     write(new_path,{brand:new_rows})
     link+=f'<br><a href="{new_path.name}" download>📊 신상 Excel ({len(new_rows):,})</a>'
    elif new_path.exists():
     new_path.unlink()
   links.append(link); patch(p,link)
  patch_rounds(folder/'index.html')
 links=[]
 for date,groups in sorted(dates.items(),reverse=True):
  name=f'All_Brands_{date}.xlsx'; write(BASE/'exports'/name,groups); links.append(f'<a href="exports/{name}" download>📊 {date} 통합 Excel ({len(groups)} brands)</a>')
 patch(BASE/'index.html','<b>Competitor / Aspirational 통합 Excel</b><br>'+'<br>'.join(links)); patch(ROOT/'index.html','<b>Competitor / Aspirational Excel</b> · <a href="reports/competitors/">전체 회차 다운로드</a>'); print(f'{total} rows, {sum(map(len,dates.values()))} brand rounds')
if __name__=='__main__': main()
