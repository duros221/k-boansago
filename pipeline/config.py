"""파이프라인 설정. 모델·한도는 환경 변수로 바꿀 수 있습니다."""
from __future__ import annotations

import os

# 2026-12-30 기준 AI Studio 가격표에서 Free Tier 입·출력이 Free of charge 인 모델.
# 검색 그라운딩은 무료가 아니므로 쓰지 않습니다.
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODEL = "gemini-3.8-flash"

INC_TYPES = (
    "해킹",
    "위탁·공급망",
    "계정 도용",
    "설정오류·노출",
    "랜섬웨어",
    "관리 부실(분실)",
    "유출",
    "해킹(랜섬웨어 추정)",
)
COMP_KINDS = ("발표", "없음", "조건부·검토")

INC_FIELDS = (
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
    "accessControl",
)

UPDATE_FIELDS = (
    "scale",
    "size",
    "cause",
    "follow",
    "comp",
    "compKind",
    "src",
    "srcLabel",
    "type",
    "accessControl",
    "chartLabel",
    "chartScale",
    "sector",
)

# 한 실행에서 허용하는 최대 변경. 과도한 자동 수정을 막습니다.
MAX_ADDITIONS = 5
MAX_UPDATES = 3
MAX_ARTICLES_FOR_MODEL = 36
MAX_BODY_CHARS = 1800
MAX_FIELD_CHARS = 500

USER_AGENT = (
    "Mozilla/5.0 (compatible; k-boansago-updater/1.0; "
    "+https://k-boansago.ovione.co.kr)"
)

# 서버에서 기사 목록이 실제로 내려오는 무료 소스만 넣었습니다.
RSS_SOURCES = (
    {
        "id": "dailysecu",
        "label": "데일리시큐",
        "url": "https://www.dailysecu.com/rss/allArticle.xml",
    },
    {
        "id": "boannews",
        "label": "보안뉴스",
        "url": "https://www.boannews.com/rss/allArticle.xml",
    },
    {
        "id": "boannews-cdn",
        "label": "보안뉴스",
        "url": "https://cdn.boannews.com/rss/gn_rss_allArticle.xml",
    },
    {
        "id": "yna-industry",
        "label": "연합뉴스",
        "url": "https://www.yna.co.kr/rss/industry.xml",
    },
    {
        "id": "yna-society",
        "label": "연합뉴스",
        "url": "https://www.yna.co.kr/rss/society.xml",
    },
    {
        "id": "etnews-sec",
        "label": "전자신문",
        "url": "https://rss.etnews.com/04045.xml",
    },
    {
        "id": "etnews-it",
        "label": "전자신문",
        "url": "https://rss.etnews.com/03.xml",
    },
    {
        "id": "newsis-industry",
        "label": "뉴시스",
        "url": "https://www.newsis.com/RSS/industry.xml",
    },
    {
        "id": "newsis-society",
        "label": "뉴시스",
        "url": "https://www.newsis.com/RSS/society.xml",
    },
    {
        "id": "zdnet",
        "label": "ZDNet Korea",
        "url": "https://feeds.feedburner.com/zdkorea",
    },
    {
        "id": "gnews-incidents",
        "label": "Google News",
        "url": (
            "https://news.google.com/rss/search?"
            "q=%ED%95%B4%ED%82%B9+%EA%B0%9C%EC%9D%B8%EC%A0%95%EB%B3%B4+%EC%9C%A0%EC%B6%9C"
            "&hl=ko&gl=KR&ceid=KR:ko"
        ),
        "google_news": True,
    },
    {
        "id": "gnews-ddaily",
        "label": "디지털데일리",
        "url": (
            "https://news.google.com/rss/search?"
            "q=site:ddaily.co.kr+(%ED%95%B4%ED%82%B9+OR+%EC%9C%A0%EC%B6%9C+OR+%EB%9E%9C%EC%84%AC+OR+%EA%B0%9C%EC%9D%B8%EC%A0%95%EB%B3%B4)"
            "&hl=ko&gl=KR&ceid=KR:ko"
        ),
        "google_news": True,
    },
)

DDAILY_HOME = "https://www.ddaily.co.kr/"

INCIDENT_KEYWORDS = (
    "해킹",
    "유출",
    "랜섬",
    "랜섬웨어",
    "개인정보 유출",
    "개인정보유출",
    "정보 유출",
    "정보유출",
    "계정 탈취",
    "계정탈취",
    "계정 도용",
    "무단 접근",
    "무단접근",
    "악성코드",
    "디도스",
)

FOLLOWUP_KEYWORDS = (
    "해킹",
    "유출",
    "침해",
    "사고",
    "조사",
    "신고",
    "보상",
    "과징금",
    "규모",
    "확인",
    "개인정보위",
    "KISA",
    "압수수색",
    "랜섬",
)


def env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def model_name() -> str:
    return env("GEMINI_MODEL", DEFAULT_MODEL)


def fallback_model_name() -> str:
    return env("GEMINI_FALLBACK_MODEL", DEFAULT_FALLBACK_MODEL)


def auto_publish_enabled() -> bool:
    return env("AUTO_PUBLISH").lower() in {"1", "true", "yes", "on"}
