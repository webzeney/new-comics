"""秋田書店：「発売予定」（/books/upcoming）と「新刊情報」（/books/new）、書籍ページ（/books/{ISBN-13}）から取得する。

2026年11月にサイトが作り直された。紙の本の書籍ページの URL の数字は ISBN-13 で、電子版は別の番号（取り込まない）。
一覧の書名は途中で省略されるので、書名・著者・定価・レーベルは書籍ページから取る。一度取った本は書籍ページを開き直さない。
データベースの本の番号（source_key）は、前のサイトと同じ ISBN-10 にそろえる（同じ本が2冊にならないように）。

「発売予定」のページには今月の分だけが載る（来月以降はタブを押したときに読み込むので取れない。楽天から取る本で補う）。
日付は、その日の最初の本にだけ「日」が付くので、前の本の日付を引き継ぐ。月は選ばれているタブの月。
"""
import json
import re
from datetime import date

import requests

from bs4 import BeautifulSoup

from ..normalize import clean_title, isbn13, parse_date, parse_price
from ..store import BookRecord

SLUG = "akitashoten"
NAME = "秋田書店"
BASE = "https://www.akitashoten.co.jp"
SOURCE_URL = BASE + "/books/upcoming"
FETCH_METHOD = "HTML"
UPCOMING_URL = BASE + "/books/upcoming"
NEW_URL = BASE + "/books/new?page={page}"
MAX_PAGES = 30
BOOK = re.compile(r"^/books/(97[89]\d{10})$")
EXCLUDED_LABEL = re.compile(r"マルチメディア|一般書|新書|声優パラダイス|^書籍扱い$")  # 「書籍扱い」は写真集などの漫画ではない本（「書籍扱いコミックス」は漫画）


def isbn13_to_10(code):
    core = code[3:12]
    total = sum(int(c) * (10 - i) for i, c in enumerate(core))
    check = (11 - total % 11) % 11
    return core + ("X" if check == 10 else str(check))


def year_for(month, today):
    """タブの月から年を決める（今の月より前の月なら来年）。"""
    return today.year + (1 if month < today.month else 0)


def parse_upcoming(html, today):
    soup = BeautifulSoup(html, "lxml")
    tab = soup.find(attrs={"role": "tab", "aria-selected": "true"}) or soup.find(attrs={"role": "tab"})
    m = re.search(r"(\d{1,2})\s*月", tab.get_text(" ", strip=True)) if tab else None
    if not m:
        return []
    month = int(m.group(1))
    year = year_for(month, today)
    panel = soup.find(attrs={"role": "tabpanel"}) or soup
    items, day = [], None
    for a in panel.find_all("a", href=True):
        if not re.match(r"^/books/", a["href"]):
            continue
        span = a.find("span")
        text = span.get_text(strip=True) if span else ""
        if re.fullmatch(r"\d{1,2}", text):
            day = int(text)
        bm = BOOK.match(a["href"])
        if not bm or day is None:
            continue
        try:
            release = date(year, month, day).isoformat()
        except ValueError:
            continue
        items.append({"code": bm.group(1), "url": BASE + a["href"], "release_date": release})
    return items


def parse_new(html):
    soup = BeautifulSoup(html, "lxml")
    items = []
    for a in soup.find_all("a", href=True):
        bm = BOOK.match(a["href"])
        if not bm:
            continue
        m = re.search(r"(\d{4})/(\d{1,2})/(\d{1,2})\s*発売", a.get_text(" ", strip=True))
        if not m:
            continue
        items.append({"code": bm.group(1), "url": BASE + a["href"], "release_date": f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"})
    return items


def parse_detail(html):
    soup = BeautifulSoup(html, "lxml")
    h1 = soup.find("h1")
    if h1 is None:
        return None
    title = clean_title(h1.get_text(" ", strip=True))
    p = h1.find_next_sibling("p")
    authors = [{"name": clean_title(a.get_text()), "role": None} for a in (p.find_all("a") if p else []) if clean_title(a.get_text())]
    head = h1.parent.parent.parent if h1.parent is not None and h1.parent.parent is not None else None
    label_el = head.find("span", recursive=False) if head is not None else None
    text = soup.get_text(" ", strip=True)
    dm = re.search(r"(\d{4})/(\d{1,2})/(\d{1,2})\s*発売", text)
    pm = re.search(r"定価[：:]\s*([\d,]+)\s*円", text)
    im = re.search(r"ISBN[：:]\s*([\d-]{10,17})", text)
    return {
        "title": title or None,
        "authors": authors,
        "price": parse_price(pm.group(1) + "円") if pm else None,
        "isbn13": isbn13(im.group(1)) if im else None,
        "label": clean_title(label_el.get_text()) if label_el is not None else None,
        "release_date": f"{int(dm.group(1)):04d}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}" if dm else None,
    }


def collect_new(client, start, end):
    found = []
    for page in range(1, MAX_PAGES + 1):
        try:
            html = client.get(NEW_URL.format(page=page))
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                break
            raise
        items = parse_new(html)
        if not items:
            break
        found.extend(i for i in items if start <= i["release_date"] <= end)
        if all(i["release_date"] < start for i in items):
            break
    return found


def fetch(client, conn, publisher_id, months, log, known=None, today=None):
    known = known or {}
    today = today or date.today()
    start = f"{months[0][0]:04d}-{months[0][1]:02d}-01"
    end = f"{months[-1][0]:04d}-{months[-1][1]:02d}-31"
    upcoming = [i for i in parse_upcoming(client.get(UPCOMING_URL), today) if start <= i["release_date"] <= end]
    items = upcoming + collect_new(client, start, end)
    seen, out, excluded = set(), [], 0
    for item in sorted(items, key=lambda i: i["release_date"]):
        if item["code"] in seen:
            continue
        seen.add(item["code"])
        key = f"{SLUG}:{isbn13_to_10(item['code'])}"
        prev = known.get(key)
        if prev is not None and prev["title_raw"]:
            out.append(BookRecord(
                source_key=key, title_raw=prev["title_raw"], release_date=item["release_date"],
                isbn13=prev["isbn13"] or item["code"], price=prev["price"],
                authors=json.loads(prev["authors"] or "[]"), source_url=item["url"],
            ))
            continue
        detail = parse_detail(client.get(item["url"]))
        if detail is None or not detail["title"]:
            continue
        if detail["label"] and EXCLUDED_LABEL.search(detail["label"]):
            excluded += 1
            continue
        out.append(BookRecord(
            source_key=key, title_raw=detail["title"], release_date=detail["release_date"] or item["release_date"],
            isbn13=detail["isbn13"] or item["code"], price=detail["price"], label=detail["label"],
            authors=detail["authors"], source_url=item["url"],
        ))
    log(f"{NAME}: 取得 {len(out)} 件（発売予定 {len(upcoming)} 件・対象外 {excluded} 件）")
    return out
