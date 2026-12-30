"""무료 뉴스 소스에서 최근 보안사고 기사를 모읍니다. 한 소스가 실패해도 계속합니다."""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Iterable
from urllib.parse import urljoin, urlparse

from pipeline.config import (
    DDAILY_HOME,
    FOLLOWUP_KEYWORDS,
    INCIDENT_KEYWORDS,
    MAX_ARTICLES_FOR_MODEL,
    MAX_BODY_CHARS,
    RSS_SOURCES,
)
from pipeline.extract import extract_article_text, extract_title
from pipeline.http import fetch
from pipeline.sanitize import clean_text, clean_url

KST = timezone(timedelta(hours=9))
_KEYWORD_RE = re.compile("|".join(re.escape(k) for k in INCIDENT_KEYWORDS))
_FOLLOW_RE = re.compile("|".join(re.escape(k) for k in FOLLOWUP_KEYWORDS))


def now_kst() -> datetime:
    return datetime.now(KST)


def parse_when(value: str) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt.astimezone(KST)
    except (TypeError, ValueError, OverflowError):
        pass
    for fmt, width in (("%Y-%m-%d %H:%M:%S", 19), ("%Y-%m-%d %H:%M", 16), ("%Y-%m-%d", 10)):
        try:
            dt = datetime.strptime(raw[:width], fmt).replace(tzinfo=KST)
            # 날짜만 있는 값은 그날 늦게 난 기사로 보고 조회 창에서 빠지지 않게 합니다.
            if fmt == "%Y-%m-%d":
                dt = dt.replace(hour=23, minute=59, second=59)
            return dt
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=KST)
        return dt.astimezone(KST)
    except ValueError:
        return None


def lookback_start(last_updated: str, now: datetime | None = None) -> datetime:
    now = now or now_kst()
    day_ago = now - timedelta(days=1)
    parsed = parse_when(last_updated) if last_updated else None
    if parsed is None:
        return day_ago
    return min(parsed, day_ago)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_rss(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    items = []
    for node in root.iter():
        if _local(node.tag) != "item":
            continue
        data = {"title": "", "link": "", "description": "", "pubDate": ""}
        for child in list(node):
            name = _local(child.tag)
            text = (child.text or "").strip()
            if name in data and text:
                data[name] = text
            if name == "link" and not data["link"]:
                href = child.attrib.get("href")
                if href:
                    data["link"] = href
        if data["title"] or data["link"]:
            items.append(data)
    return items


def _strip_html(value: str) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", value or ""))
    return re.sub(r"\s+", " ", text).strip()


def _norm_title(title: str) -> str:
    text = clean_text(title, max_chars=180).lower()
    text = re.sub(r"\s*[-|]\s*(데일리시큐|보안뉴스|연합뉴스|전자신문|뉴시스|디지털데일리|zdnet korea|지디넷코리아).*$", "", text)
    text = re.sub(r"[^0-9a-z가-힣]+", "", text)
    return text


def org_tokens(incidents: Iterable[dict]) -> list[str]:
    tokens = []
    for row in incidents:
        org = str(row.get("org") or "")
        base = re.split(r"[(\[]", org, maxsplit=1)[0].strip()
        if len(base) >= 2:
            tokens.append(base)
    # 긴 이름부터 맞춰 짧은 부분 문자열 오탐을 줄입니다.
    return sorted(set(tokens), key=len, reverse=True)


def _has_org(blob: str, tokens: list[str]) -> bool:
    for tok in tokens:
        if len(tok) < 2:
            continue
        if re.search(rf"(?<![가-힣A-Za-z0-9]){re.escape(tok)}(?![가-힣A-Za-z0-9])", blob):
            return True
    return False


def is_relevant(title: str, description: str, tokens: list[str]) -> bool:
    blob = f"{title} {description}"
    if _KEYWORD_RE.search(blob):
        return True
    # 기존 사고 후속은 기관명이 독립적으로 나오고 조사·보상 같은 단서가 있을 때만 남깁니다.
    return _has_org(blob, tokens) and bool(_FOLLOW_RE.search(blob))


def collect_articles(
    *,
    incidents: list[dict],
    last_updated: str,
    now: datetime | None = None,
    fetch_bodies: bool = True,
) -> dict:
    now = now or now_kst()
    since = lookback_start(last_updated, now)
    tokens = org_tokens(incidents)
    source_reports = []
    raw_items: list[dict] = []

    for source in RSS_SOURCES:
        report = {
            "id": source["id"],
            "label": source["label"],
            "url": source["url"],
            "ok": False,
            "items": 0,
            "kept": 0,
            "error": "",
        }
        try:
            _status, _final, body = fetch(source["url"], accept="application/rss+xml, application/xml, text/xml, */*")
            parsed = parse_rss(body)
            report["ok"] = True
            report["items"] = len(parsed)
            for item in parsed:
                raw_items.append(
                    {
                        "sourceId": source["id"],
                        "srcLabel": source["label"] if source["label"] != "Google News" else _gnews_label(item.get("title") or ""),
                        "title": _strip_html(item.get("title") or ""),
                        "url": item.get("link") or "",
                        "description": _strip_html(item.get("description") or ""),
                        "published": item.get("pubDate") or "",
                        "googleNews": bool(source.get("google_news")),
                    }
                )
        except Exception as exc:  # noqa: BLE001
            report["error"] = str(exc)
        source_reports.append(report)

    ddaily_report = {
        "id": "ddaily-home",
        "label": "디지털데일리",
        "url": DDAILY_HOME,
        "ok": False,
        "items": 0,
        "kept": 0,
        "error": "",
    }
    try:
        _status, _final, body = fetch(DDAILY_HOME, accept="text/html")
        html_text = body.decode("utf-8", "replace")
        links = _ddaily_links(html_text)
        ddaily_report["ok"] = True
        ddaily_report["items"] = len(links)
        for title, url in links:
            raw_items.append(
                {
                    "sourceId": "ddaily-home",
                    "srcLabel": "디지털데일리",
                    "title": title,
                    "url": url,
                    "description": "",
                    "published": _ddaily_date_from_url(url),
                    "googleNews": False,
                }
            )
    except Exception as exc:  # noqa: BLE001
        ddaily_report["error"] = str(exc)
    source_reports.append(ddaily_report)

    # 기간·관련성 필터
    filtered = []
    for item in raw_items:
        when = parse_when(item["published"])
        item["publishedAt"] = when.isoformat() if when else ""
        if when and when < since:
            continue
        if not is_relevant(item["title"], item["description"], tokens):
            continue
        url = clean_url(item["url"])
        if not url:
            continue
        item["url"] = url
        filtered.append(item)

    # Google News 링크는 원문 URL로 바꾸거나, 이미 모은 기사 제목과 맞춥니다.
    originals = [x for x in filtered if not x.get("googleNews")]
    resolved = []
    for item in filtered:
        if not item.get("googleNews"):
            resolved.append(item)
            continue
        match = _match_title(item["title"], originals)
        if match:
            continue
        # 원문 URL을 얻지 못하면 사이트 출처로 쓰지 않고 참고만 남깁니다.
        item["unresolvedGoogleNews"] = True
        resolved.append(item)

    # URL·제목 중복 제거. 원문 URL을 우선합니다.
    deduped = []
    seen_url = set()
    seen_title = set()
    for item in sorted(resolved, key=lambda x: (x.get("googleNews") is True, x.get("publishedAt") or ""), reverse=False):
        url_key = _canonical_url(item["url"])
        title_key = _norm_title(item["title"])
        if url_key in seen_url:
            continue
        if title_key and title_key in seen_title and not item.get("unresolvedGoogleNews"):
            continue
        seen_url.add(url_key)
        if title_key:
            seen_title.add(title_key)
        deduped.append(item)

    usable = [x for x in deduped if not x.get("unresolvedGoogleNews")]
    usable.sort(key=lambda a: (_keyword_score(a), a.get("publishedAt") or ""), reverse=True)
    selected_raw = usable[:MAX_ARTICLES_FOR_MODEL]

    # 선별된 기사만 본문을 가져옵니다. 실패한 기사는 요약만 남깁니다.
    articles = []
    for idx, item in enumerate(selected_raw, start=1):
        article = {
            "id": f"a{idx:03d}",
            "title": clean_text(item["title"], max_chars=180),
            "url": item["url"],
            "srcLabel": clean_text(item["srcLabel"], max_chars=40) or "출처",
            "publishedAt": item.get("publishedAt") or "",
            "description": clean_text(item.get("description") or "", max_chars=400),
            "body": "",
            "googleNews": bool(item.get("googleNews")),
            "unresolvedGoogleNews": bool(item.get("unresolvedGoogleNews")),
            "sourceId": item.get("sourceId") or "",
        }
        if fetch_bodies:
            try:
                _st, final, raw = fetch(article["url"], accept="text/html", max_bytes=700_000)
                final_url = clean_url(final) or article["url"]
                article["url"] = final_url
                page = raw.decode("utf-8", "replace")
                body_text = extract_article_text(page)
                if not article["title"]:
                    article["title"] = clean_text(extract_title(page), max_chars=180)
                article["body"] = clean_text(body_text, max_chars=MAX_BODY_CHARS)
            except Exception:  # noqa: BLE001
                article["body"] = article["description"]
        else:
            article["body"] = article["description"]
        articles.append(article)

    selected = articles

    kept_by_source = {}
    for art in selected:
        kept_by_source[art["sourceId"]] = kept_by_source.get(art["sourceId"], 0) + 1
    for report in source_reports:
        report["kept"] = kept_by_source.get(report["id"], 0)

    return {
        "since": since.isoformat(),
        "now": now.isoformat(),
        "sources": source_reports,
        "articles": selected,
        "allRelevantCount": len(deduped),
        "allowedUrls": sorted({a["url"] for a in selected}),
    }


def _gnews_label(title: str) -> str:
    m = re.search(r"\s[-|]\s*([^-|]{2,20})$", title)
    if m:
        return clean_text(m.group(1), max_chars=40)
    return "Google News"


def _ddaily_links(html_text: str) -> list[tuple[str, str]]:
    found = []
    seen = set()
    for href, title in re.findall(r'href="(/page/view/\d+)"[^>]*>([^<]{8,160})', html_text):
        url = urljoin(DDAILY_HOME, href)
        if url in seen:
            continue
        seen.add(url)
        found.append((clean_text(html.unescape(title), max_chars=180), url))
    return found


def _ddaily_date_from_url(url: str) -> str:
    m = re.search(r"/page/view/(\d{8})", url)
    if not m:
        return ""
    raw = m.group(1)
    return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"


def _canonical_url(url: str) -> str:
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc.lower()}{parsed.path}?{parsed.query}".rstrip("?")


def _keyword_score(item: dict) -> int:
    blob = f"{item.get('title') or ''} {item.get('description') or ''}"
    return len(_KEYWORD_RE.findall(blob))


def _match_title(title: str, articles: list[dict]) -> dict | None:
    key = _norm_title(title)
    if not key:
        return None
    for art in articles:
        other = _norm_title(art["title"])
        if other and (other == key or other in key or key in other):
            return art
    return None
