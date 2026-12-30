"""모델 제안을 검증하고 incidents.json 에만 반영합니다. 기존 사고는 삭제하지 않습니다."""
from __future__ import annotations

import copy
import json
import re
from datetime import datetime
from pathlib import Path

from pipeline.config import (
    COMP_KINDS,
    INC_FIELDS,
    INC_TYPES,
    MAX_ADDITIONS,
    MAX_UPDATES,
    UPDATE_FIELDS,
)
from pipeline.sanitize import clean_text, clean_url

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump_incidents(rows: list[dict]) -> str:
    return json.dumps(rows, ensure_ascii=False, indent=2) + "\n"


def replace_last_updated(site_text: str, stamp: str) -> str:
    updated, n = re.subn(
        r'("lastUpdated"\s*:\s*")[^"]+(")',
        rf"\g<1>{stamp}\2",
        site_text,
        count=1,
    )
    if n != 1:
        raise ValueError("site.json 에서 lastUpdated 를 한 번만 바꾸지 못했습니다.")
    return updated


def next_seq(incidents: list[dict]) -> int:
    seq = 0
    for row in incidents:
        m = re.search(r"-(\d+)$", str(row.get("id") or ""))
        if m:
            seq = max(seq, int(m.group(1)))
    return seq + 1


def make_id(date: str, org: str, seq: int) -> str:
    # 현재 gh-pages 목록과 같은 형식: inc-YYYY-MM-DD-NN
    return f"inc-{date}-{seq:02d}"


def _allowed_url(url: str, allowed: set[str]) -> str:
    cleaned = clean_url(url)
    if cleaned in allowed:
        return cleaned
    # 쿼리·끝 슬래시 차이만 있는 경우 수집 URL로 되돌립니다.
    for cand in allowed:
        if clean_url(cand).rstrip("/") == cleaned.rstrip("/"):
            return cand
    return ""


def _org_key(org: str) -> str:
    text = clean_text(org, max_chars=80)
    text = re.split(r"[(\[]", text, maxsplit=1)[0]
    return re.sub(r"\s+", "", text).lower()


def find_duplicate(org: str, date: str, incidents: list[dict]) -> dict | None:
    key = _org_key(org)
    if not key:
        return None
    for row in incidents:
        if _org_key(row.get("org") or "") != key:
            continue
        # 같은 기관의 기존 사고가 있으면 신규 추가로 보지 않습니다.
        return row
    return None


def sanitize_incident(raw: dict, allowed_urls: set[str], *, require_id: bool = False) -> dict | None:
    if not isinstance(raw, dict):
        return None
    src = _allowed_url(str(raw.get("src") or ""), allowed_urls)
    if not src:
        return None
    date = clean_text(raw.get("date"), max_chars=10)
    if not DATE_RE.match(date):
        return None
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        return None
    typ = clean_text(raw.get("type"), max_chars=40)
    if typ not in INC_TYPES:
        return None
    comp_kind = clean_text(raw.get("compKind"), max_chars=20)
    if comp_kind not in COMP_KINDS:
        return None
    size = raw.get("size")
    if size in ("", None):
        size = None
    else:
        try:
            size = int(size)
        except (TypeError, ValueError):
            size = None
        if size is not None and size < 0:
            size = None
    row = {
        "id": clean_text(raw.get("id"), max_chars=80) if require_id else "",
        "date": date,
        "org": clean_text(raw.get("org"), max_chars=80),
        "sector": clean_text(raw.get("sector"), max_chars=40) or "기타",
        "type": typ,
        "scale": clean_text(raw.get("scale"), max_chars=120) or "규모 미공개",
        "size": size,
        "cause": clean_text(raw.get("cause")),
        "follow": clean_text(raw.get("follow")) or "알려진 바 없음",
        "comp": clean_text(raw.get("comp")) or "알려진 바 없음",
        "compKind": comp_kind,
        "src": src,
        "srcLabel": clean_text(raw.get("srcLabel"), max_chars=40) or "출처",
        "accessControl": bool(raw.get("accessControl")),
    }
    if not row["org"] or not row["cause"]:
        return None
    chart_label = clean_text(raw.get("chartLabel"), max_chars=40)
    chart_scale = clean_text(raw.get("chartScale"), max_chars=40)
    if chart_label:
        row["chartLabel"] = chart_label
    if chart_scale:
        row["chartScale"] = chart_scale
    return row


def apply_proposal(
    incidents: list[dict],
    proposal: dict,
    allowed_urls: set[str],
) -> dict:
    current = copy.deepcopy(incidents)
    existing_ids = {row["id"] for row in current}
    additions = []
    updates = []
    rejected = []
    skipped = []

    for item in proposal.get("skipped") or []:
        if isinstance(item, dict):
            skipped.append(
                {
                    "title": clean_text(item.get("title"), max_chars=160),
                    "reason": clean_text(item.get("reason"), max_chars=200),
                }
            )

    leads = []
    for item in proposal.get("compensationLeads") or []:
        if not isinstance(item, dict):
            continue
        url = _allowed_url(str(item.get("url") or item.get("src") or ""), allowed_urls)
        leads.append(
            {
                "org": clean_text(item.get("org"), max_chars=80),
                "note": clean_text(item.get("note") or item.get("reason"), max_chars=240),
                "url": url,
            }
        )

    seq = next_seq(current)
    for raw in proposal.get("additions") or []:
        if len(additions) >= MAX_ADDITIONS:
            rejected.append({"reason": "추가 한도 초과", "org": clean_text((raw or {}).get("org"))})
            continue
        row = sanitize_incident(raw, allowed_urls)
        if not row:
            rejected.append({"reason": "추가 항목 검증 실패 또는 출처 URL이 수집 목록에 없음", "org": clean_text((raw or {}).get("org"))})
            continue
        dup = find_duplicate(row["org"], row["date"], current)
        if dup:
            rejected.append({"reason": f"기존 사고와 중복 ({dup['id']})", "org": row["org"]})
            continue
        row["id"] = make_id(row["date"], row["org"], seq)
        while row["id"] in existing_ids:
            seq += 1
            row["id"] = make_id(row["date"], row["org"], seq)
        seq += 1
        existing_ids.add(row["id"])
        # 필드 순서를 기존 파일과 맞춥니다.
        ordered = {k: row[k] for k in INC_FIELDS}
        if "chartLabel" in row:
            ordered["chartLabel"] = row["chartLabel"]
        if "chartScale" in row:
            ordered["chartScale"] = row["chartScale"]
        current.append(ordered)
        additions.append(ordered)

    by_id = {row["id"]: row for row in current}
    for raw in proposal.get("updates") or []:
        if len(updates) >= MAX_UPDATES:
            rejected.append({"reason": "수정 한도 초과", "id": clean_text((raw or {}).get("id"))})
            continue
        if not isinstance(raw, dict):
            continue
        inc_id = clean_text(raw.get("id"), max_chars=80)
        target = by_id.get(inc_id)
        if not target:
            rejected.append({"reason": "수정 대상 id 가 없음", "id": inc_id})
            continue
        fields = raw.get("fields") if isinstance(raw.get("fields"), dict) else raw
        changed = {}
        for key in UPDATE_FIELDS:
            if key not in fields:
                continue
            if key == "src":
                url = _allowed_url(str(fields.get("src") or ""), allowed_urls)
                if not url or url == target.get("src"):
                    continue
                changed["src"] = url
                continue
            if key == "size":
                size = fields.get("size")
                if size in ("", None):
                    continue
                try:
                    size = int(size)
                except (TypeError, ValueError):
                    continue
                if size < 0 or size == target.get("size"):
                    continue
                changed["size"] = size
                continue
            if key == "accessControl":
                val = bool(fields.get("accessControl"))
                if val != bool(target.get("accessControl")):
                    changed["accessControl"] = val
                continue
            if key == "type":
                val = clean_text(fields.get("type"), max_chars=40)
                if val in INC_TYPES and val != target.get("type"):
                    changed["type"] = val
                continue
            if key == "compKind":
                val = clean_text(fields.get("compKind"), max_chars=20)
                if val in COMP_KINDS and val != target.get("compKind"):
                    changed["compKind"] = val
                continue
            val = clean_text(fields.get(key), max_chars=120 if key in {"scale", "chartLabel", "chartScale", "srcLabel", "sector"} else 500)
            if not val or val == target.get(key):
                continue
            # 기존 문구를 통째로 짧게 덮어쓰지 않습니다.
            old = str(target.get(key) or "")
            if old and len(val) + 8 < len(old) and old not in val:
                continue
            changed[key] = val
        if not changed:
            rejected.append({"reason": "반영할 새 사실이 없음", "id": inc_id})
            continue
        before = {k: target.get(k) for k in changed}
        target.update(changed)
        updates.append(
            {
                "id": inc_id,
                "org": target.get("org"),
                "reason": clean_text(raw.get("reason"), max_chars=200),
                "before": before,
                "after": changed,
                "src": target.get("src"),
            }
        )

    original_ids = {row["id"] for row in incidents}
    if not original_ids.issubset({row["id"] for row in current}):
        raise RuntimeError("기존 사고가 결과에서 빠졌습니다.")

    return {
        "incidents": current,
        "additions": additions,
        "updates": updates,
        "rejected": rejected,
        "skipped": skipped,
        "compensationLeads": leads,
        "changed": bool(additions or updates),
    }
