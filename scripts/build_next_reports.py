"""Publish NEXT rounds from explicitly authorized, complete CSV snapshots.
No HTTP requests, scraping, page downloads, or third-party image requests.
"""
from pathlib import Path
from datetime import date
from html import escape
from html.parser import HTMLParser
from collections import Counter, defaultdict
from urllib.parse import urlsplit
import csv
import json
import re
import shutil

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "reports/competitors"
OUT = BASE / "next"
SOURCE = ROOT / "incoming/next"
SEGMENTS = ("Girls", "Boys", "Baby")
FIELDS = (
    "segment", "category", "style_id", "description", "program", "vendor",
    "age_size", "retail_usd", "sale_usd", "colorway_count", "colors",
    "material", "fit", "review", "product_url", "photo_file", "swatch_files",
)
DATE = re.compile(r"20\d\d-\d\d-\d\d")
PRICE = re.compile(r"\$?\s*\d+(?:\.\d{1,2})?(?:\s*[-–]\s*\$?\s*\d+(?:\.\d{1,2})?)?")
IMAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.(?:jpg|jpeg|png|webp)", re.I)
MARKER = re.compile(r"<!-- NEXT-CARD:START -->.*?<!-- NEXT-CARD:END -->", re.S)

def e(v):
    return escape(str(v), quote=True)

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")

def norm_price(value):
    if not value:
        return ""
    if not PRICE.fullmatch(value):
        raise ValueError(f"Invalid USD price/range: {value!r}")
    amounts = [float(x) for x in re.findall(r"\d+(?:\.\d{1,2})?", value)]
    if any(x < 0 for x in amounts) or amounts != sorted(amounts):
        raise ValueError(f"Invalid USD price/range: {value!r}")
    return " - ".join(f"${x:.2f}" for x in amounts)

def media_name(folder, name):
    if not IMAGE.fullmatch(name):
        raise ValueError(f"Media filename not allowed: {name!r}")
    file = folder / "media" / name
    if not file.is_file() or file.is_symlink() or file.stat().st_size > 8_000_000:
        raise ValueError(f"Missing/invalid approved image: {file}")
    return name

def load_snapshot(folder):
    day = folder.name
    if not DATE.fullmatch(day):
        raise ValueError(f"Invalid date folder: {folder}")
    date.fromisoformat(day)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if (manifest.get("public_redistribution_authorized") is not True
        or manifest.get("complete_catalog") is not True
        or manifest.get("currency") != "USD"
        or manifest.get("market") != "US"
        or manifest.get("brand") != "NEXT"
        or manifest.get("scope") != "clothing"
        or not isinstance(manifest.get("source"), str)
        or not manifest["source"].strip()):
        raise ValueError(f"{day}: source, complete_catalog, US, NEXT, clothing, USD and public_redistribution_authorized required")
    with (folder / "items.csv").open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != list(FIELDS):
            raise ValueError(f"{day}: CSV header must exactly match input template")
        rows = []
        seen = set()
        for n, raw in enumerate(reader, 2):
            if None in raw or any(v is None for v in raw.values()):
                raise ValueError(f"{day} row {n}: invalid column count")
            r = {k: v.strip() for k, v in raw.items()}
            if not any(r.values()):
                continue
            if r["segment"] not in SEGMENTS or not all(r[x] for x in ("category", "style_id", "description", "retail_usd")):
                raise ValueError(f"{day} row {n}: segment/category/style_id/description/retail_usd required")
            if " · " in r["category"] or len(r["category"]) > 40:
                raise ValueError(f"{day} row {n}: invalid category")
            key = (r["segment"], r["style_id"])
            if key in seen:
                raise ValueError(f"{day} row {n}: duplicate segment + style ID {key}")
            seen.add(key)
            r["retail_usd"] = norm_price(r["retail_usd"])
            r["sale_usd"] = norm_price(r["sale_usd"])
            if r["colorway_count"] and not re.fullmatch(r"[1-9]\d*", r["colorway_count"]):
                raise ValueError(f"{day} row {n}: invalid colorway count")
            if r["product_url"]:
                u = urlsplit(r["product_url"])
                if u.scheme != "https" or not u.netloc or u.username or u.password:
                    raise ValueError(f"{day} row {n}: only approved HTTPS product URL")
            if r["photo_file"]:
                media_name(folder, r["photo_file"])
            if len(split(r["swatch_files"])) > 32:
                raise ValueError(f"{day} row {n}: max 32 swatch images per style")
            for name in split(r["swatch_files"]):
                media_name(folder, name)
            rows.append(r)
    counts = Counter(r["segment"] for r in rows)
    expected = manifest.get("expected_counts")
    if not isinstance(expected, dict) or set(expected) != set(SEGMENTS):
        raise ValueError(f"{day}: expected_counts must specify Girls, Boys and Baby")
    if any(type(expected[s]) is not int or expected[s] <= 0 or expected[s] != counts[s] for s in SEGMENTS):
        raise ValueError(f"{day}: incomplete snapshot, observed={dict(counts)}, expected={expected}")
    return {"date": day, "source": manifest["source"], "rows": rows, "folder": folder}

def split(value):
    return [x.strip() for x in value.split("|") if x.strip()]

def key(row):
    return row["segment"], row["style_id"]

def media_url(day, name):
    return f"/Boys-woven/reports/competitors/next/media/{day}/{name}"

def copy_media(snap):
    for row in snap["rows"]:
        for name in [row["photo_file"], *split(row["swatch_files"])]:
            if name:
                target = OUT / "media" / snap["date"] / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(snap["folder"] / "media" / name, target)

def table(rows, day, new_keys):
    cells = ['<div class="table-scroll"><table class="rt"><tr><th>Photo</th><th>ID</th><th>Program / URL</th><th>Impression</th><th>소재 / 핏 / 원단</th><th>가격 (USD)</th><th>Review</th></tr>']
    for r in rows:
        photo = f'<img class="ph" loading="lazy" alt="" src="{e(media_url(day, r["photo_file"]))}">' if r["photo_file"] else ""
        link = f'<a href="{e(r["product_url"])}" target="_blank" rel="noopener">상품 페이지 ↗</a>' if r["product_url"] else ""
        swatches = "".join(f'<img class="sw" alt="" src="{e(media_url(day,n))}">' for n in split(r["swatch_files"]))
        colors = "".join(f'<span class="chip">{e(c)}</span>' for c in split(r["colors"]))
        price = f'<s>{e(r["retail_usd"])}</s><br><span class="sale">{e(r["sale_usd"])}</span>' if r["sale_usd"] else f'<b>{e(r["retail_usd"])}</b>'
        mat = f'<div class="mat">{e(r["material"])}' + (f'<br>Vendor: {e(r["vendor"])}' if r["vendor"] else "") + '</div>'
        if r["vendor"]:
            mat += f'<div class="m2">Vendor: {e(r["vendor"])}</div>'
        if r["fit"]:
            mat += f'<div class="fit">{e(r["fit"])}</div>'
        cells.append(f'<tr data-new="{int(key(r) in new_keys)}" data-age-size="{e(r["age_size"])}"><td>{photo}</td><td class="id">{e(r["style_id"])}</td><td><div class="nm">{e(r["description"])}</div><div class="st">{e(r["program"])}</div>{link}<div class="st">{e(r["age_size"])}</div></td><td><div class="imp"><span class="n">{e(r["colorway_count"])}{"색" if r["colorway_count"] else ""}</span>{colors}{swatches}</div></td><td>{mat}</td><td><div class="pr">{price}</div></td><td>{e(r["review"])}</td></tr>')
    return "".join(cells) + "</table></div>"

def kpis(items):
    return '<div class="kpis">' + "".join(f'<div class="kpi"><div class="v">{e(value)}</div><div class="l">{e(label)}</div></div>' for label, value in items) + '</div>'

def page(title, body):
    ref = BASE / "pacsun/index.html"
    style = re.search(r"<style>(.*?)</style>", ref.read_text(encoding="utf-8"), re.S) if ref.exists() else None
    if not style:
        raise ValueError("Missing existing Aspirational stylesheet")
    css = style.group(1) + """
.table-scroll{overflow-x:auto;margin-bottom:12px}.table-scroll table{min-width:780px}
.table-scroll td{min-width:70px}.table-scroll td:nth-child(3){min-width:200px}
.round-actions{display:flex;gap:10px;flex-wrap:wrap;margin:4px 0 14px}
.next-headlink{color:var(--grp-deep);font-weight:700}.next-diff{margin-top:10px}
"""
    return f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}</title><link rel="icon" href="/Boys-woven/favicon.svg"><style>{css}</style></head><body class="asp"><div class="topbar"><a class="brand" href="/Boys-woven/">📊 Big Kids Hub</a><span class="sep">|</span><a href="/Boys-woven/reports/competitors/">Aspirational</a><span class="sep">|</span><a href="/Boys-woven/reports/competitors/next/">NEXT</a></div><div class="wrap">{body}</div></body></html>'

def build_round(snap, prior):
    rows, day = snap["rows"], snap["date"]
    current = {key(r): r for r in rows}
    previous = {key(r): r for r in prior["rows"]} if prior else {}
    new = set(current) - set(previous) if prior else set()
    removed = set(previous) - set(current) if prior else set()
    continued = set(current) & set(previous)
    price_changes = [k for k in sorted(continued) if any(current[k][x] != previous[k][x] for x in ("retail_usd", "sale_usd"))]
    colors_changes = [k for k in sorted(continued) if any(current[k][x] != previous[k][x] for x in ("colorway_count", "colors"))]
    counts = Counter(row["segment"] for row in rows)
    sales = sum(bool(r["sale_usd"]) for r in rows)
    reviews = sum(bool(r["review"]) for r in rows)
    body = f'<div class="hero"><div class="eyebrow">ASPIRATIONAL · 격주 트래킹</div><h1>NEXT 키즈 · {day}</h1><div class="meta">Girls · Boys · Baby | 미국 USD | 출처: {e(snap["source"])}<br>비교 기준: {prior["date"] if prior else "최초 기준선 (신상 비교는 다음 회차부터)"}</div></div>'
    body += '<h2>요약</h2>' + kpis([("스타일 (구분별 합계)", len(rows)), ("신상", len(new) if prior else "—"), ("할인 중", sales), ("가격 변경", len(price_changes) if prior else "—")])
    body += '<h2>연령 구성</h2>' + kpis([(s, counts[s]) for s in SEGMENTS])
    if prior:
        body += '<h2>직전 회차 대비</h2>' + kpis([("신상", len(new)), ("미확인/제외", len(removed)), ("가격 변경",len(price_changes)), ("컬러웨이 정보 변경",len(colors_changes))])
        if price_changes:
            body += '<div class="table-scroll"><table class="next-diff"><tr><th>구분</th><th>ID</th><th>상품</th><th>이전 정가 / 판매가</th><th>현재 정가 / 판매가</th></tr>'
            for k in price_changes:
                a,b = previous[k], current[k]
                body += f'<tr><td>{e(k[0])}</td><td>{e(k[1])}</td><td>{e(b["description"])}</td><td>{e(a["retail_usd"])} / {e(a["sale_usd"] or "—")}</td><td>{e(b["retail_usd"])} / {e(b["sale_usd"] or "—")}</td></tr>'
            body += '</table></div>'
        if removed:
            body += '<h3>이번 회차 미확인 스타일</h3><div class="box">' + '<br>'.join(f'{e(k[0])} · {e(k[1])} · {e(previous[k]["description"])}' for k in sorted(removed)) + '</div>'
        if new:
            body += f'<h2>신상 {len(new)}건</h2>'
            for segment in SEGMENTS:
                selected = [r for r in rows if key(r) in new and r["segment"] == segment]
                if selected:
                    body += f'<h3>{segment} · 신상 {len(selected)}</h3>' + table(selected,day,new)
    body += '<h2>카테고리 구성</h2><div class="box">' + '<br>'.join(f'{e(s)} · {e(c)}: {n}' for (s,c),n in sorted(Counter((r["segment"],r["category"]) for r in rows).items())) + '</div>'
    body += f'<h2 id="all">전 품목 {len(rows)}건</h2><div class="box">동일 ID가 서로 다른 연령 구분에 포함되면 각 구분에서 한 번 집계됩니다. 빈 소재·리뷰·사진은 미제공으로 유지합니다.</div>'
    for segment in SEGMENTS:
        body += f'<h2>{segment} · {counts[segment]}</h2>'
        cats = defaultdict(list)
        for r in rows:
            if r["segment"] == segment:
                cats[r["category"]].append(r)
        for cat, selected in sorted(cats.items()):
            body += f'<h3>{segment} - {e(cat)} · {len(selected)}</h3>' + table(selected,day,new)
    write(OUT / f"{day}.html", page(f"NEXT · {day}", body))
    return dict(date=day, styles=len(rows), new=len(new) if prior else None, sale=sales, reviews=reviews, segments=dict(counts), previous=prior["date"] if prior else None)

def build_brand_index(stats):
    body = '<div class="hero"><div class="eyebrow">ASPIRATIONAL · 격주 트래킹</div><h1>NEXT</h1><div class="meta">Girls · Boys · Baby · 미국 의류 · USD<br><a class="next-headlink" href="https://www.next.us/en" target="_blank" rel="noopener">NEXT 공식 사이트 ↗</a></div></div>'
    if not stats:
        body += '<div class="box"><b>첫 회차 데이터 준비 중</b><br>게시 허가가 확인된 Girls, Boys, Baby 전 품목 데이터가 입력되면 회차별 리포트와 Excel이 자동 생성됩니다. 아직 수집된 스타일 수는 집계하지 않습니다.</div>'
    else:
        latest=stats[-1]
        body += kpis([("스타일",latest["styles"]),("신상",latest["new"] if latest["new"] is not None else "—"),("할인 중",latest["sale"])])
        body += '<h2>격주 회차</h2>'
        for i,r in enumerate(reversed(stats)):
            label = "기준선" if r["previous"] is None else "격주 회차"
            body += f'<a class="round" href="{r["date"]}.html"><div class="head"><div class="t">{r["date"]} · {label}</div>{"<span class=latest>LATEST</span>" if i == 0 else ""}</div><div class="d">' + " · ".join(f'{s} {r["segments"][s]}' for s in SEGMENTS) + '</div><div class="foot">' + "".join(f'<div><b>{e(v)}</b><span>{l}</span></div>' for l,v in [("스타일",r["styles"]),("신상",r["new"] if r["new"] is not None else "—"),("할인 중",r["sale"])]) + '</div></a>'
    write(OUT / "index.html", page("Big Kids · NEXT", body))

class DivLocator(HTMLParser):
    def __init__(self, raw, section_classes):
        super().__init__(convert_charrefs=False)
        self.lines = raw.splitlines(keepends=True)
        self.stack = []
        self.section_classes = set(section_classes)
        self.ends = []
    def absolute_pos(self):
        line, col = self.getpos()
        return sum(map(len,self.lines[:line-1])) + col
    def handle_starttag(self, tag, attrs):
        if tag != "div": return
        classes = set(dict(attrs).get("class","").split())
        is_section = self.section_classes <= classes
        inside = any(item[0] for item in self.stack)
        self.stack.append((is_section, inside and "cards" in classes))
    def handle_endtag(self,tag):
        if tag == "div" and self.stack:
            _, cards = self.stack.pop()
            if cards: self.ends.append(self.absolute_pos())

def add_card(path, stats, home):
    raw=MARKER.sub("",path.read_text(encoding="utf-8"))
    # Avoid duplicate links if an upstream update independently introduces NEXT.
    if re.search(r'href=["\'][^"\']*reports/competitors/next/["\']',raw):
        return
    s=stats[-1] if stats else None
    day=s["date"] if s else "수집 대기"
    values=[("스타일",s["styles"] if s else "—"),("신상",s["new"] if s and s["new"] is not None else "—"),("할인 중",s["sale"] if s else "—")]
    foot='<div class="foot">'+''.join(f'<div><b>{e(v)}</b><span>{l}</span></div>' for l,v in values)+'</div>'
    review=("리뷰 제공" if s and s["reviews"] else "리뷰 미제공") if s else "리뷰 확인 대기"
    if home:
        card=f'<a class="card asp" href="reports/competitors/next/"><div class="head"><div><div class="t">NEXT</div><div class="d">Next US</div></div><span class="tag">{day}</span></div><div class="ages"><b>구분</b> Girls · Boys · Baby · {review}</div>{foot}</a>'
        selector=("s-asp",)
    else:
        card=f'<a class="bcard" href="/Boys-woven/reports/competitors/next/"><div><div class="t">NEXT</div><div class="s">Aspirational · {day}</div></div><div class="ages"><b>구분</b> Girls · Boys · Baby · {review}</div>{foot}</a>'
        selector=("sec","asp")
    finder=DivLocator(raw,selector); finder.feed(raw)
    if len(finder.ends)!=1:
        raise ValueError(f"{path}: expected one Aspirational card container, got {len(finder.ends)}")
    pos=finder.ends[0]
    write(path,raw[:pos]+"<!-- NEXT-CARD:START -->"+card+"<!-- NEXT-CARD:END -->"+raw[pos:])


def export_rows(day):
    """Adapter for the existing buyer-format Excel writer; no HTML parsing needed."""
    snap = load_snapshot(SOURCE / day)
    earlier = sorted(p for p in SOURCE.iterdir() if p.is_dir() and DATE.fullmatch(p.name) and p.name < day)
    old_keys = {key(r) for r in load_snapshot(earlier[-1])["rows"]} if earlier else set()
    rows = []
    for r in snap["rows"]:
        age = r["segment"] + (" · " + r["age_size"] if r["age_size"] else "")
        category = r["segment"] + " - " + r["category"]
        rows.append([
            "next", day, age, category, r["style_id"], r["description"], r["program"],
            r["product_url"], media_url(day,r["photo_file"]) if r["photo_file"] else "",
            (r["colorway_count"] + "색") if r["colorway_count"] else "",
            " | ".join(split(r["colors"])), " | ".join(media_url(day,n) for n in split(r["swatch_files"])),
            " · ".join(x for x in [r["material"],r["fit"],r["vendor"]] if x),
            r["retail_usd"], r["sale_usd"], r["review"],
            "New" if earlier and key(r) not in old_keys else "",
            f"reports/competitors/next/{day}.html", r["vendor"], r["material"], "",
        ])
    return rows

def main():
    folders=sorted(p for p in SOURCE.iterdir() if p.is_dir() and DATE.fullmatch(p.name)) if SOURCE.exists() else []
    snaps=[load_snapshot(p) for p in folders]  # validate all before writing anything
    existing={p.stem for p in OUT.glob("20??-??-??.html")}
    if existing - {s["date"] for s in snaps}:
        raise ValueError("NEXT input archive missing a previously published snapshot; keep earlier authorized inputs")
    stats=[]
    prior=None
    for snap in snaps:
        copy_media(snap)
        stats.append(build_round(snap,prior))
        prior=snap
    build_brand_index(stats)
    add_card(ROOT/"index.html",stats,True)
    add_card(BASE/"index.html",stats,False)
    print(f"NEXT: {len(stats)} verified rounds. " + ("First snapshot pending." if not stats else f"Latest styles: {stats[-1]['styles']}"))

if __name__ == "__main__":
    main()
