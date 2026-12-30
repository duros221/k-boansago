"""HTTP 요청. 키는 로그에 남기지 않습니다."""
from __future__ import annotations

import ssl
import urllib.error
import urllib.request
from typing import Optional

from pipeline.config import USER_AGENT

_CTX = ssl.create_default_context()


class FetchError(Exception):
    def __init__(self, message: str, status: Optional[int] = None):
        super().__init__(message)
        self.status = status


def fetch(
    url: str,
    *,
    timeout: int = 25,
    max_bytes: int = 900_000,
    accept: str = "*/*",
    data: Optional[bytes] = None,
    headers: Optional[dict] = None,
    method: Optional[str] = None,
) -> tuple[int, str, bytes]:
    hdrs = {"User-Agent": USER_AGENT, "Accept": accept}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as resp:
            body = resp.read(max_bytes)
            return resp.status, resp.geturl(), body
    except urllib.error.HTTPError as exc:
        raise FetchError(f"HTTP {exc.code} {url}", status=exc.code) from exc
    except Exception as exc:  # noqa: BLE001
        raise FetchError(f"{type(exc).__name__}: {exc}") from exc
