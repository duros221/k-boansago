"""Gemini에 한 번에 넣는 지시문."""
from __future__ import annotations

import json

from pipeline.config import COMP_KINDS, INC_TYPES, MAX_ADDITIONS, MAX_UPDATES


def build_prompt(*, incidents: list[dict], articles: list[dict], since: str) -> str:
    compact_inc = [
        {
            "id": row.get("id"),
            "date": row.get("date"),
            "org": row.get("org"),
            "type": row.get("type"),
            "scale": row.get("scale"),
            "cause": row.get("cause"),
            "follow": row.get("follow"),
            "comp": row.get("comp"),
            "compKind": row.get("compKind"),
        }
        for row in incidents
    ]
    compact_art = [
        {
            "id": art.get("id"),
            "srcLabel": art.get("srcLabel"),
            "title": art.get("title"),
            "url": art.get("url"),
            "publishedAt": art.get("publishedAt"),
            "text": (art.get("body") or art.get("description") or "")[:1800],
        }
        for art in articles
    ]
    return f"""당신은 국내 보안사고 공개 페이지 '보안사고 알리미'의 편집 보조입니다.
아래 기존 사고 목록과 수집 기사만 근거로 판단하세요. 기사에 없는 사실, 숫자, URL을 만들지 마세요.
기사 문장을 그대로 옮기지 말고, 기존 항목과 같은 짧은 한국어 개조식으로 다시 쓰세요.

목표:
- 기존 목록과 비슷한 규모의 주요 사고만 고릅니다. 단순 제품 출시, 칼럼, 해외 단독 사고, 루머는 제외합니다.
- 다크웹 게시자의 주장만 있고 기관·수사·언론이 확인하지 않은 내용은 넣지 않습니다.
- 아직 확인되지 않은 사고는 type 을 '해킹(랜섬웨어 추정)'으로 두거나 scale/cause 에 '추정'·'의심'을 밝힙니다.
- 기존 사고와 같은 사건은 추가하지 말고, 규모 수정·원인 확인·규제기관 조치·보상처럼 의미 있는 후속만 updates 에 넣습니다.
- 여러 매체가 같은 사고를 다루면 하나로 합칩니다.
- src 는 반드시 아래 기사 url 중 하나여야 합니다. 새 URL을 만들지 마세요.
- 보상 프로그램 신설·신청 링크는 compensationLeads 에만 적고 사고 보상 문구는 기사에 나온 사실만 씁니다.
- 추가 최대 {MAX_ADDITIONS}건, 수정 최대 {MAX_UPDATES}건.
- 조회 시작 시각: {since}

허용 type: {", ".join(INC_TYPES)}
허용 compKind: {", ".join(COMP_KINDS)}

기존 사고:
{json.dumps(compact_inc, ensure_ascii=False)}

수집 기사:
{json.dumps(compact_art, ensure_ascii=False)}

아래 JSON 객체만 반환하세요.
{{
  "additions": [
    {{
      "date": "YYYY-MM-DD",
      "org": "기관명",
      "sector": "업종",
      "type": "해킹",
      "scale": "규모",
      "size": null,
      "cause": "원인",
      "follow": "후속조치",
      "comp": "알려진 바 없음",
      "compKind": "없음",
      "src": "수집 기사 url",
      "srcLabel": "매체명",
      "accessControl": false
    }}
  ],
  "updates": [
    {{
      "id": "기존 id",
      "reason": "수정 이유",
      "fields": {{
        "scale": "새 규모",
        "cause": "새 원인",
        "follow": "새 후속",
        "comp": "새 보상",
        "compKind": "없음",
        "src": "수집 기사 url",
        "srcLabel": "매체명"
      }}
    }}
  ],
  "compensationLeads": [
    {{"org": "기관명", "note": "보상 단서", "url": "수집 기사 url"}}
  ],
  "skipped": [
    {{"title": "기사 제목", "reason": "제외 이유"}}
  ]
}}
"""
