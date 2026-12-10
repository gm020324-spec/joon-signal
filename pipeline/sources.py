"""데이터 수집: 트렌드 정리 페이지, 구글 뉴스 RSS, 서울 시그널 데이터."""
import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser

from . import net

MAX_PAGE_CHARS = 18000


class _TextExtractor(HTMLParser):
    """HTML에서 본문 글자만 뽑는다 (script, style, nav, footer 등은 버림)."""
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "iframe"}
    BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "tr", "br", "section", "article", "td"}

    def __init__(self):
        super().__init__()
        self.parts, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def page_text(html):
    p = _TextExtractor()
    p.feed(html)
    text = "".join(p.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text[:MAX_PAGE_CHARS]


BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}


def fetch_page(url):
    """트렌드 정리 페이지의 본문 글자. 글자가 너무 적으면(차단·빈 페이지) 오류."""
    r = net.get(url, retries=2, headers=BROWSER_HEADERS)
    text = page_text(r.text)
    if len(text) < 400:
        raise RuntimeError(f"본문이 너무 짧음({len(text)}자). 차단됐거나 페이지 구조가 바뀌었을 수 있어요")
    return text


def _hid(title):
    return hashlib.sha1(title.strip().lower().encode()).hexdigest()[:12]


def google_news(q, locale, days=7, lang=None):
    """구글 뉴스 RSS 검색 결과 (최근 days일)."""
    r = net.get("https://news.google.com/rss/search",
                params={"q": f"{q} when:{days}d", **locale})
    root = ET.fromstring(r.content)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        src_el = item.find("source")
        source = src_el.text.strip() if src_el is not None and src_el.text else ""
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3].strip()
        try:
            d = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc).date().isoformat()
        except Exception:
            d = datetime.now(timezone.utc).date().isoformat()
        if title:
            out.append({"id": _hid(title), "title": title, "url": item.findtext("link"),
                        "source": source, "date": d, "lang": lang})
    return out


def merge_news(lists, today, days=7, limit=40):
    """여러 검색 결과를 합치고 중복을 없앤 뒤 최근 순으로."""
    cutoff = (today - timedelta(days=days)).isoformat()
    by_id = {}
    for items in lists:
        for h in items:
            if (h.get("date") or "") >= cutoff and h["id"] not in by_id:
                by_id[h["id"]] = h
    items = sorted(by_id.values(), key=lambda h: h.get("date") or "", reverse=True)
    return items[:limit]


def seoul_signal(base_url):
    """서울 시그널이 공개한 데이터에서 이번 주에 쓸 부분만 추린다."""
    base = base_url.rstrip("/")
    stats = net.get(f"{base}/stats.json").json()
    meta = net.get(f"{base}/meta.json").json()
    try:
        insights = net.get(f"{base}/insights.json").json()
    except RuntimeError:
        insights = {}
    cats = meta.get("categories", {})
    series = stats.get("categories", {}).get("series", {})
    last7 = {k: sum(v[-7:]) for k, v in series.items()}
    prev7 = {k: sum(v[-14:-7]) for k, v in series.items()}
    total = sum(last7.values()) or 1
    shares = [{"key": k, "name": cats.get(k, {}).get("name", k),
               "views7": last7[k], "share": round(last7[k] / total * 100, 1),
               "change7": round((last7[k] - prev7[k]) / prev7[k] * 100, 1) if prev7.get(k) else None}
              for k in series]
    shares.sort(key=lambda r: r["views7"], reverse=True)
    spikes = []
    for s in stats.get("spikes", [])[:8]:
        spikes.append({"title": s["title"], "category": cats.get(s.get("category"), {}).get("name", s.get("category")),
                       "z": s.get("z"), "change7": s.get("change7"), "week": s.get("week")})
    latest = (insights or {}).get("latest") or {}
    return {"as_of": stats.get("as_of"), "shares": shares, "spikes": spikes,
            "brief": latest.get("brief", [])[:3]}
