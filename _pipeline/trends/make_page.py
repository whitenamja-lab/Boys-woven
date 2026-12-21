"""trend_data.json + template.html → reports/trends/index.html
사용(저장소 루트): python _pipeline/trends/make_page.py _pipeline/trends/state/trend_data_YYYY-MM-DD.json
"""
import sys, os
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.abspath(os.path.join(here, '..', '..'))
d = open(sys.argv[1], encoding='utf-8').read().replace('</', '<\\/')
t = open(os.path.join(here, 'template.html'), encoding='utf-8').read().replace('__DATA__', d)
out = os.path.join(root, 'reports', 'trends', 'index.html'); os.makedirs(os.path.dirname(out), exist_ok=True)
open(out, 'w', encoding='utf-8').write(t); print(out, len(t))
