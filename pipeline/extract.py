"""기사 HTML에서 본문 텍스트를 뽑습니다."""
from __future__ import annotations

import html
import re
from html.parser import HTMLParser

_SKIP = {"script", "style", "noscript", "svg", "iframe"}

# 매체별 본문 컨테이너. 앞에서부터 시도합니다.
_CONTAINERS = (
    ("id", "article-view-content-div"),
    ("id", "articleBody"),
    ("class", "article-view-content"),
    ("class", "article_body"),
    ("class", "article_content"),
    ("class", "article_view"),
    ("class", "story-news"),
    ("class", "viewer"),
    ("class", "article-body"),
)


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in _SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if self.skip:
            return
        text = data.strip()
        if text:
            self.parts.append(text)


class _CaptureParser(HTMLParser):
    def __init__(self, attr: str, value: str) -> None:
        super().__init__(convert_charrefs=True)
        self.attr = attr
        self.value = value
        self.capturing = False
        self.depth = 0
        self.skip = 0
        self.parts: list[str] = []
        self.done = False

    def handle_starttag(self, tag, attrs):
        if self.done:
            return
        ad = dict(attrs)
        if not self.capturing:
            raw = ad.get(self.attr) or ""
            hit = raw == self.value if self.attr == "id" else self.value in raw.split()
            if hit:
                self.capturing = True
                self.depth = 1
            return
        self.depth += 1
        if tag in _SKIP:
            self.skip += 1

    def handle_endtag(self, tag):
        if not self.capturing or self.done:
            return
        if tag in _SKIP and self.skip:
            self.skip -= 1
        self.depth -= 1
        if self.depth <= 0:
            self.capturing = False
            self.done = True

    def handle_data(self, data):
        if self.capturing and not self.skip:
            text = data.strip()
            if text:
                self.parts.append(text)


def html_to_text(raw: str) -> str:
    parser = _TextParser()
    try:
        parser.feed(raw)
    except Exception:  # noqa: BLE001
        return ""
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()


def extract_article_text(raw_html: str) -> str:
    for attr, value in _CONTAINERS:
        parser = _CaptureParser(attr, value)
        try:
            parser.feed(raw_html)
        except Exception:  # noqa: BLE001
            continue
        text = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()
        if len(text) >= 80:
            return html.unescape(text)
    fallback = html_to_text(raw_html)
    return fallback[:4000]


def extract_title(raw_html: str) -> str:
    m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.I | re.S)
    if not m:
        return ""
    title = html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))
    title = re.sub(r"\s+", " ", title).strip()
    title = re.sub(r"\s*[-|]\s*(디지털데일리|데일리시큐|보안뉴스|전자신문).*$", "", title)
    return title
