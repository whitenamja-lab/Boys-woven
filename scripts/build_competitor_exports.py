from pathlib import Path
import re
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'reports/competitors'
BRANDS='walmart oldnavy gap abercrombie zara cottonon hm ao76 tns bellerose hanna pacsun'.split()
HEAD=['Brand','Collection Date','Age','Category','ID','Product Description','Program','Product URL','Photo URL','Colorways','Colors','Swatch URLs','Material / Fit / Vendor','Retail Price','Sale Price','Review','Status','Source Report']
def text(el): return el.get_text(' ',strip=True) if el else ''
def parse(p):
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
    rows.append([p.parent.name,p.stem,age,cat,ident,text(td[2].select_one('.nm')),text(td[2].select_one('.st')),a.get('href','') if a else '',img.get('src','') if img else '',text(imp.select_one('.n')), ' | '.join(colors),' | '.join(x.get('src','') for x in imp.select('img.sw')),text(td[4]),retail,sale,text(td[6]) if len(td)>6 else '', 'New' if ident in new else '',str(p.relative_to(ROOT))])
 if len(rows)!=expected: raise ValueError(f'{p}: {len(rows)} != {expected}')
 return rows

def write(path,groups):
 w=Workbook(); w.remove(w.active)
 for name,rows in groups.items():
  s=w.create_sheet(name); s.append(HEAD)
  for row in rows:
   s.append(row)
   for c in next(s.iter_rows(min_row=s._current_row,max_row=s._current_row,max_col=len(HEAD))):
    if isinstance(c.value,str): c.data_type='s'
  s.freeze_panes='F2'; s.auto_filter.ref=s.dimensions
  for c in s[1]: c.fill=PatternFill('solid',fgColor='163A55'); c.font=Font(color='FFFFFF',bold=True)
  for i,width in enumerate([18,16,14,22,22,45,28,45,45,14,40,45,45,16,16,20,14,40],1): s.column_dimensions[get_column_letter(i)].width=width
  for row in s.iter_rows(min_row=2):
   for i in (7,8):
    c=row[i]
    if str(c.value).startswith(('https://','http://')): c.font=Font(color='0563C1',underline='single')
 path.parent.mkdir(parents=True,exist_ok=True); w.save(path)
def patch(p,body):
 s=p.read_text(encoding='utf-8'); s=re.sub(r'<!-- COMP-EXPORT:START -->.*?<!-- COMP-EXPORT:END -->','',s,flags=re.S); block='<!-- COMP-EXPORT:START --><div style="padding:14px;margin:12px 0;background:#e8f4ed;border-radius:8px;color:#163a55">'+body+'</div><!-- COMP-EXPORT:END -->'; m=re.search(r'<div class="wrap"[^>]*>',s); pos=m.end() if m else s.lower().index('</body>'); p.write_text(s[:pos]+block+s[pos:],encoding='utf-8')
def main():
 dates={}; total=0
 for brand in BRANDS:
  folder=BASE/brand; links=[]
  for p in sorted(folder.glob('20??-??-??.html'),reverse=True):
   rows=parse(p); total+=len(rows); dates.setdefault(p.stem,{})[brand]=rows; name=f'All_Items_{p.stem}.xlsx'; write(folder/name,{'All Items':rows}); link=f'<a href="{name}" download>📊 {p.stem} 전 품목 Excel ({len(rows):,})</a>'; links.append(link); patch(p,link)
  patch(folder/'index.html','<b>회차별 전 품목 Excel</b><br>'+'<br>'.join(links))
 links=[]
 for date,groups in sorted(dates.items(),reverse=True):
  name=f'All_Brands_{date}.xlsx'; write(BASE/'exports'/name,groups); links.append(f'<a href="exports/{name}" download>📊 {date} 통합 Excel ({len(groups)} brands)</a>')
 patch(BASE/'index.html','<b>Competitor / Aspirational 통합 Excel</b><br>'+'<br>'.join(links)); patch(ROOT/'index.html','<b>Competitor / Aspirational Excel</b> · <a href="reports/competitors/">전체 회차 다운로드</a>'); print(f'{total} rows, {sum(map(len,dates.values()))} brand rounds')
if __name__=='__main__': main()
