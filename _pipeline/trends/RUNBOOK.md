# Woven Boys Trend Intelligence — 갱신 절차

페이지: `reports/trends/index.html` (https://whitenamja-lab.github.io/Boys-woven/reports/trends/)
입력: 이 사이트에 이미 올라가 있는 경쟁사 회차 페이지(Zara · H&M · Gap · Cotton On · Old Navy · Walmart) + Target 신규 부서 46·38·328 목록.
경쟁사 회차가 새로 게시된 뒤에 돌린다(외부 사이트는 다시 수집하지 않는다).

1. **추출** — 인앱 브라우저로 사이트를 열고 `extract_competitors.js` 의 `DATES` 에 새 회차를 더해 실행.
   `CHECK` 의 「전 품목 N건 / N」 이 모두 같은지 확인. 이어서 25만 자 조각(`CMP0`, `CMP1`, …)으로 반환.
2. **합치기** — `python _pipeline/trends/extract_chunks.py CMP <조각수> _pipeline/trends/state/cmp_raw.json <도구결과 폴더>`
3. **집계** — `cd _pipeline/trends && python build_trends.py state/cmp_raw.json ../.. state/trend_data_<D>.json`
4. **페이지** — `python _pipeline/trends/make_page.py _pipeline/trends/state/trend_data_<D>.json`
5. **확인** — 페이지를 열어 Weekly Report · Tracker · 점수표가 그려지는지, 회차 수가 늘었는지 본다.
6. **게시** — `git add reports/trends _pipeline/trends && git commit -m "Trend Intelligence <D>" && git push`

## 규칙
- 범위: 연령 Kids·Toddler, 소녀 제외, 신발·액세서리·속옷·잠옷·수영복·원피스 제외. Woven = 니트 단서 없는 셔츠·데님·아우터·바지.
- 비중은 브랜드별 비중을 **브랜드 균등 평균** (Zara 물량 편향 방지). 성장률 = 마지막 회차 − 기준선 (%p).
- 브랜드 확산 = 최신 회차에 해당 요소가 2건 이상인 브랜드 수. 최신 회차 합계 3건 미만 요소는 집계 제외.
- 분류 규칙은 `taxonomy.py` 하나에서 고친다(태그 추가 = 정규식 한 줄). 시즌 적합성 기본값도 같은 파일.
- 점수 슬라이더 조정값은 보는 사람의 브라우저에만 저장된다(공유되지 않음).
