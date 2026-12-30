"""한국어 실행 요약."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


def kst_stamp(now: datetime | None = None) -> str:
    now = now or datetime.now(KST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=KST)
    return now.astimezone(KST).strftime("%Y-%m-%dT%H:%M:%S+09:00")


def render_summary(result: dict) -> str:
    lines = []
    mode = "게시" if result.get("publish") else "미리보기(dry-run)"
    lines.append(f"# 보안사고 알리미 자동 업데이트 — {mode}")
    lines.append("")
    if result.get("missingKey"):
        lines.append(result.get("message") or "GEMINI_API_KEY 가 없어 종료했습니다.")
        lines.append("")
        lines.append("gh-pages 에는 아무 것도 쓰지 않았습니다.")
        return "\n".join(lines) + "\n"

    lines.append(f"- 조회 시작: {result.get('since')}")
    lines.append(f"- 모델: {result.get('model')}")
    lines.append(f"- Gemini 요청 수: {result.get('requests')}")
    lines.append(f"- 수집 기사: {result.get('articleCount')}건")
    lines.append("")
    lines.append("## 소스")
    for src in result.get("sources") or []:
        if src.get("ok"):
            lines.append(
                f"- {src.get('label')} (`{src.get('id')}`): 성공, 목록 {src.get('items')}건, 이번 후보 {src.get('kept')}건"
            )
        else:
            lines.append(
                f"- {src.get('label')} (`{src.get('id')}`): 실패 — {src.get('error') or '알 수 없음'}"
            )
    lines.append("")

    additions = result.get("additions") or []
    updates = result.get("updates") or []
    lines.append("## 추가 제안")
    if not additions:
        lines.append("- 없음")
    for row in additions:
        lines.append(
            f"- **{row.get('org')}** ({row.get('date')}, {row.get('type')})  \n"
            f"  규모: {row.get('scale')}  \n"
            f"  원인: {row.get('cause')}  \n"
            f"  후속: {row.get('follow')}  \n"
            f"  보상: {row.get('comp')}  \n"
            f"  출처: [{row.get('srcLabel')}]({row.get('src')})"
        )
    lines.append("")
    lines.append("## 기존 사고 수정 제안")
    if not updates:
        lines.append("- 없음")
    for row in updates:
        lines.append(f"- **{row.get('org')}** (`{row.get('id')}`): {row.get('reason') or '후속 반영'}")
        after = row.get("after") or {}
        for key, val in after.items():
            lines.append(f"  - {key}: {val}")
        if row.get("src"):
            lines.append(f"  - 출처: {row.get('src')}")
    lines.append("")
    lines.append("## 보상 단서 (compensation.json 은 수정하지 않음)")
    leads = result.get("compensationLeads") or []
    if not leads:
        lines.append("- 없음")
    for lead in leads:
        link = f" — {lead.get('url')}" if lead.get("url") else ""
        lines.append(f"- {lead.get('org')}: {lead.get('note')}{link}")
    lines.append("")
    lines.append("## 건너뛴 항목")
    skipped = result.get("skipped") or []
    rejected = result.get("rejected") or []
    if not skipped and not rejected:
        lines.append("- 없음")
    for item in skipped:
        lines.append(f"- {item.get('title')}: {item.get('reason')}")
    for item in rejected:
        label = item.get("org") or item.get("id") or ""
        lines.append(f"- 검증 제외 {label}: {item.get('reason')}")
    lines.append("")
    if result.get("publish"):
        if result.get("committed"):
            lines.append("gh-pages 에 반영했고 GitHub Pages 빌드를 요청했습니다.")
        elif result.get("changed"):
            lines.append("변경은 있었지만 커밋하지 못했습니다. 로그를 확인하세요.")
        else:
            lines.append("반영할 변경이 없어 커밋하지 않았습니다.")
    else:
        lines.append("dry-run 이므로 gh-pages 에는 쓰지 않았습니다. 제안 내용은 이 요약, 작업 로그, 아티팩트에서 확인할 수 있습니다.")
    lines.append("")
    return "\n".join(lines)
