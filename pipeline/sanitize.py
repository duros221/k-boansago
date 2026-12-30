"""모델·기사에서 온 문자열을 사이트에 넣기 전에 정리합니다."""
from __future__ import annotations

import html
import re
from urllib.parse import urlparse

from pipeline.config import MAX_FIELD_CHARS

_TAG_RE = re.compile(r"<[^>]*>")
_SCRIPT_RE = re.compile(r"(?is)<script[^>]*>.*?</script>")
_STYLE_RE = re.compile(r"(?is)<style[^>]*>.*?</style>")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_WS_RE = re.compile(r"\s+")
_JS_RE = re.compile(r"javascript\s*:[^\s]*", re.I)


def clean_text(value, *, max_chars: int = MAX_FIELD_CHARS) -> str:
    if value is None:
        return ""
    text = html.unescape(str(value))
    text = _SCRIPT_RE.sub("", text)
    text = _STYLE_RE.sub("", text)
    text = _TAG_RE.sub("", text)
    text = _CTRL_RE.sub("", text)
    text = _JS_RE.sub("", text)
    text = text.replace("<", "").replace(">", "")
    text = _WS_RE.sub(" ", text).strip()
    if len(text) > max_chars:
        text = text[: max_chars - 1].rstrip() + "…"
    return text


def clean_url(value: str) -> str:
    url = clean_text(value, max_chars=500)
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return ""
    if not parsed.netloc:
        return ""
    if parsed.username or parsed.password:
        return ""
    return url

