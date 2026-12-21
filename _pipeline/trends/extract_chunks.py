import json,glob,os,re,sys
tag,n,out,base=sys.argv[1],int(sys.argv[2]),sys.argv[3],sys.argv[4]
parts={}
for f in sorted(glob.glob(os.path.join(base,'*.txt')),key=os.path.getmtime,reverse=True):
    raw=open(f,encoding='utf-8').read()
    if tag+'0' not in raw and not any(f'{tag}{i}_BEGIN' in raw for i in range(n)): continue
    try: txt=''.join(x.get('text','') for x in json.loads(raw))
    except Exception: txt=raw
    if txt.startswith('"'):
        try: txt,_=json.JSONDecoder().raw_decode(txt)
        except Exception: pass
    for i in range(n):
        if i in parts: continue
        m=re.search(f'{tag}{i}_BEGIN(.*?){tag}{i}_END',txt,re.S)
        if m:
            s=m.group(1)
            if s.startswith('"') and s.endswith('"'):
                try: s=json.loads(s)
                except Exception:
                    s=json.loads(s.strip('"').join(['"','"']))
            parts[i]=s
miss=[i for i in range(n) if i not in parts]
if miss: sys.exit(f'missing {miss}')
obj=json.loads(''.join(parts[i] for i in range(n)))
json.dump(obj,open(out,'w',encoding='utf-8'),ensure_ascii=False); print('ok')
