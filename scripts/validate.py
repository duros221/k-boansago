#!/usr/bin/env python3
"""Quick consistency check for 보안사고 알리미 data files."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
INC_TYPES = {
    "해킹",
    "위탁·공급망",
    "계정 도용",
    "설정오류·노출",
    "랜섬웨어",
    "관리 부실(분실)",
    "유출",
    "해킹(랜섬웨어 추정)",
}
COMP_KINDS = {"발표", "없음", "조건부·검토"}
PROG_STATUS = {"open", "auto", "done", "closed", "unknown"}
INC_FIELDS = [
    "id",
    "date",
    "org",
    "sector",
    "type",
    "scale",
    "size",
    "cause",
    "follow",
    "comp",
    "compKind",
    "src",
    "srcLabel",
]
PROG_FIELDS = ["id", "name", "status", "badge", "benefit", "how", "deadlineText", "deadline", "links"]


def fail(errors: list[str], msg: str) -> None:
    errors.append(msg)


def load(path: Path, errors: list[str]):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        fail(errors, f"{path.relative_to(ROOT)}: JSON을 읽지 못했습니다 ({exc})")
        return None


def check_date(errors: list[str], value, label: str, allow_none: bool = False) -> None:
    if value is None and allow_none:
        return
    if not isinstance(value, str) or not DATE_RE.match(value):
        fail(errors, f"{label}: 날짜는 YYYY-MM-DD 여야 합니다 ({value!r})")
        return
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        fail(errors, f"{label}: 존재하지 않는 날짜입니다 ({value})")


def main() -> int:
    errors: list[str] = []
    site = load(ROOT / "data" / "site.json", errors)
    incidents = load(ROOT / "data" / "incidents.json", errors)
    programs = load(ROOT / "data" / "compensation.json", errors)
    config_text = (ROOT / "data" / "config.js").read_text(encoding="utf-8")
    cname = (ROOT / "CNAME").read_text(encoding="utf-8").strip()

    expected_host = "k-boansago.ovione.co.kr"
    expected_url = "https://k-boansago.ovione.co.kr/"
    if cname != expected_host:
        fail(errors, f"CNAME 값이 올바르지 않습니다: {cname!r}")
    if not (ROOT / ".nojekyll").exists():
        fail(errors, ".nojekyll 파일이 없습니다")
    index_path = ROOT / "index.html"
    if not index_path.exists():
        fail(errors, "index.html 이 없습니다")
    else:
        index_html = index_path.read_text(encoding="utf-8")
        if f'rel="canonical" href="{expected_url}"' not in index_html:
            fail(errors, "index.html canonical 이 https://k-boansago.ovione.co.kr/ 가 아닙니다")
        if f'property="og:url" content="{expected_url}"' not in index_html:
            fail(errors, "index.html og:url 이 https://k-boansago.ovione.co.kr/ 가 아닙니다")
        if "ovione.io" in index_html:
            fail(errors, "index.html 에 이전 도메인 ovione.io 가 남아 있습니다")

    m = re.search(r'goatcounterCode:\s*"([^"]*)"', config_text)
    if not m:
        fail(errors, "data/config.js 에서 goatcounterCode 를 찾지 못했습니다")
    else:
        code = m.group(1).strip()
        if code and not re.fullmatch(r"[A-Za-z0-9_-]+", code):
            fail(errors, f"GoatCounter 사이트 코드 형식이 올바르지 않습니다: {code!r}")

    if site:
        if "lastUpdated" not in site:
            fail(errors, "site.json: lastUpdated 가 없습니다")
        else:
            try:
                datetime.fromisoformat(site["lastUpdated"])
            except ValueError:
                fail(errors, "site.json: lastUpdated 는 ISO-8601 이어야 합니다")
            if "+09:00" not in site["lastUpdated"] and not site["lastUpdated"].endswith("+09:00"):
                if "+09:00" not in site["lastUpdated"]:
                    fail(errors, "site.json: lastUpdated 는 KST(+09:00)로 적어 주세요")
        if site.get("canonical") != "https://k-boansago.ovione.co.kr/":
            fail(errors, "site.json canonical 이 https://k-boansago.ovione.co.kr/ 가 아닙니다")
        check_date(errors, site.get("periodStart"), "site.json periodStart")
        for key in ("kpis", "monthlyTrend", "privacyReports", "timeline"):
            if key not in site:
                fail(errors, f"site.json: {key} 가 없습니다")
        for kpi in site.get("kpis", []):
            if not kpi.get("fixed"):
                fail(errors, f"KPI {kpi.get('value')} 는 외부 집계이므로 fixed: true 여야 합니다")
        trend = site.get("monthlyTrend") or {}
        if not trend.get("fixed"):
            fail(errors, "monthlyTrend 는 외부 집계이므로 fixed: true 여야 합니다")
        privacy = site.get("privacyReports") or {}
        if not privacy.get("fixed"):
            fail(errors, "privacyReports 는 외부 집계이므로 fixed: true 여야 합니다")
        for i, item in enumerate(site.get("timeline") or []):
            check_date(errors, item.get("date"), f"timeline[{i}]")

    ids = set()
    if isinstance(incidents, list):
        if not incidents:
            fail(errors, "incidents.json 이 비어 있습니다")
        for i, row in enumerate(incidents):
            loc = f"incidents[{i}]"
            for field in INC_FIELDS:
                if field not in row:
                    fail(errors, f"{loc}: {field} 가 없습니다")
            if row.get("id") in ids:
                fail(errors, f"{loc}: id 가 중복입니다 ({row.get('id')})")
            ids.add(row.get("id"))
            check_date(errors, row.get("date"), f"{loc} date")
            if row.get("type") not in INC_TYPES:
                fail(errors, f"{loc}: 알 수 없는 type {row.get('type')!r}")
            if row.get("compKind") not in COMP_KINDS:
                fail(errors, f"{loc}: 알 수 없는 compKind {row.get('compKind')!r}")
            size = row.get("size")
            if size is not None and (not isinstance(size, int) or size < 0):
                fail(errors, f"{loc}: size 는 0 이상 정수이거나 null 이어야 합니다")
            src = row.get("src") or ""
            if not str(src).startswith("http"):
                fail(errors, f"{loc}: src 는 http(s) URL 이어야 합니다")
    elif incidents is not None:
        fail(errors, "incidents.json 은 배열이어야 합니다")

    pids = set()
    if isinstance(programs, list):
        for i, row in enumerate(programs):
            loc = f"compensation[{i}]"
            for field in PROG_FIELDS:
                if field not in row:
                    fail(errors, f"{loc}: {field} 가 없습니다")
            pid = row.get("id")
            if pid in pids:
                fail(errors, f"{loc}: id 가 중복입니다 ({pid})")
            pids.add(pid)
            if pid and not ID_RE.match(str(pid)):
                fail(errors, f"{loc}: id 는 영문 소문자·숫자·하이픈만 사용하세요 ({pid})")
            if row.get("status") not in PROG_STATUS:
                fail(errors, f"{loc}: 알 수 없는 status {row.get('status')!r}")
            check_date(errors, row.get("deadline"), f"{loc} deadline", allow_none=True)
            for j, link in enumerate(row.get("links") or []):
                href = link.get("href") or ""
                if not str(href).startswith("http"):
                    fail(errors, f"{loc} links[{j}]: href 는 http(s) URL 이어야 합니다")
    elif programs is not None:
        fail(errors, "compensation.json 은 배열이어야 합니다")

    if errors:
        print("검증 실패")
        for e in errors:
            print(" -", e)
        return 1

    print("검증 통과")
    print(f" - 사고 {len(incidents)}건")
    print(f" - 보상 프로그램 {len(programs)}건")
    print(f" - 마지막 업데이트 {site['lastUpdated']}")
    print(f" - GoatCounter 코드 {m.group(1)!r}" if m else "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
