#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.apply import apply_proposal, dump_incidents, replace_last_updated
from pipeline.collect import is_relevant, lookback_start, parse_rss, parse_when
from pipeline.gemini import MissingKey, generate_json
from pipeline.sanitize import clean_text, clean_url

KST = timezone(timedelta(hours=9))
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def sample_incidents():
    return [
        {
            "id": "inc-2026-12-29-76",
            "date": "2026-12-29",
            "org": "네오위즈(피망)",
            "sector": "게임",
            "type": "해킹",
            "scale": "인원 미공개(회원번호·연계정보(CI)·중복가입확인정보)",
            "size": None,
            "cause": "클라우드 서비스 접근 키를 이용한 외부 무단 접근",
            "follow": "접근키 전면 차단, 개인정보위·KISA 신고",
            "comp": "알려진 바 없음",
            "compKind": "없음",
            "src": "https://www.yna.co.kr/view/AKR20261230032100017",
            "srcLabel": "연합뉴스",
            "accessControl": False,
        }
    ]


class SanitizeTests(unittest.TestCase):
    def test_strips_html_and_script(self):
        text = clean_text('<script>alert(1)</script>사고 <b>요약</b> javascript:alert(1)')
        self.assertNotIn("<", text)
        self.assertNotIn(">", text)
        self.assertNotIn("script", text.lower())
        self.assertNotIn("alert", text.lower())
        self.assertIn("사고", text)
        self.assertIn("요약", text)

    def test_rejects_non_http_url(self):
        self.assertEqual(clean_url("javascript:alert(1)"), "")
        self.assertTrue(clean_url("https://www.yna.co.kr/view/1").startswith("https://"))


class CollectTests(unittest.TestCase):
    def test_parse_rss_fixture(self):
        xml = (FIXTURES / "sample-rss.xml").read_bytes()
        items = parse_rss(xml)
        self.assertEqual(len(items), 2)
        self.assertIn("해킹", items[0]["title"])
        self.assertTrue(items[0]["link"].startswith("https://"))

    def test_lookback_at_least_one_day(self):
        now = datetime(2026, 12, 30, 18, 0, tzinfo=KST)
        since = lookback_start("2026-12-30T17:00:00+09:00", now)
        self.assertEqual(since, now - timedelta(days=1))
        older = lookback_start("2026-12-27T09:00:00+09:00", now)
        self.assertEqual(older, parse_when("2026-12-27T09:00:00+09:00"))

    def test_relevance_ignores_unrelated_org_mentions(self):
        tokens = ["토스", "네오위즈", "기아"]
        self.assertTrue(is_relevant("네오위즈 피망 해킹으로 개인정보 유출", "", tokens))
        self.assertTrue(is_relevant("네오위즈, 유출 규모 5만7천명으로 수정", "", tokens))
        self.assertFalse(is_relevant("신세계푸드 냉동 샌드위치 토스트 출시", "", tokens))
        self.assertFalse(is_relevant("기아 엔진 결함 합의", "", tokens))
        self.assertFalse(is_relevant("한파에 피부 노출 주의", "", tokens))


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.allowed = {
            "https://www.yna.co.kr/view/AKR20261230032100017",
            "https://www.dailysecu.com/news/articleView.html?idxno=210594",
            "https://www.newsis.com/view/NISX20261229_0003928330",
        }

    def test_rejects_invented_url_and_html(self):
        proposal = {
            "additions": [
                {
                    "date": "2026-12-29",
                    "org": "테스트몰",
                    "sector": "쇼핑",
                    "type": "해킹",
                    "scale": "1만 명",
                    "size": 10000,
                    "cause": "<img src=x onerror=alert(1)>서버 침해",
                    "follow": "신고",
                    "comp": "알려진 바 없음",
                    "compKind": "없음",
                    "src": "https://evil.example/not-collected",
                    "srcLabel": "가짜",
                    "accessControl": False,
                }
            ]
        }
        result = apply_proposal(sample_incidents(), proposal, self.allowed)
        self.assertEqual(result["additions"], [])
        self.assertEqual(len(result["incidents"]), 1)

    def test_adds_sanitized_incident_and_keeps_existing(self):
        proposal = json.loads((FIXTURES / "mock-proposal.json").read_text(encoding="utf-8"))
        result = apply_proposal(sample_incidents(), proposal, self.allowed)
        self.assertEqual(len(result["incidents"]), 2)
        self.assertEqual(result["incidents"][0]["id"], "inc-2026-12-29-76")
        added = result["additions"][0]
        self.assertEqual(added["id"], "inc-2026-12-29-77")
        self.assertEqual(added["src"], "https://www.newsis.com/view/NISX20261229_0003928330")
        self.assertNotIn("<", added["cause"])
        self.assertTrue(result["changed"])

    def test_duplicate_org_is_not_added(self):
        proposal = {
            "additions": [
                {
                    "date": "2026-12-30",
                    "org": "네오위즈(피망)",
                    "sector": "게임",
                    "type": "해킹",
                    "scale": "5만 7천명",
                    "size": 57000,
                    "cause": "클라우드 접근 키 악용",
                    "follow": "신고",
                    "comp": "알려진 바 없음",
                    "compKind": "없음",
                    "src": "https://www.dailysecu.com/news/articleView.html?idxno=210594",
                    "srcLabel": "데일리시큐",
                    "accessControl": False,
                }
            ]
        }
        result = apply_proposal(sample_incidents(), proposal, self.allowed)
        self.assertEqual(result["additions"], [])
        self.assertEqual(len(result["incidents"]), 1)

    def test_update_does_not_delete(self):
        proposal = {
            "updates": [
                {
                    "id": "inc-2026-12-29-76",
                    "reason": "규모 확인",
                    "fields": {
                        "scale": "약 5만 7천 명(회원번호·연계정보 등)",
                        "size": 57000,
                        "src": "https://www.dailysecu.com/news/articleView.html?idxno=210594",
                        "srcLabel": "데일리시큐",
                    },
                }
            ]
        }
        result = apply_proposal(sample_incidents(), proposal, self.allowed)
        self.assertEqual(len(result["updates"]), 1)
        self.assertEqual(result["incidents"][0]["size"], 57000)
        self.assertEqual(len(result["incidents"]), 1)

    def test_json_format_and_last_updated_only(self):
        dumped = dump_incidents(sample_incidents())
        self.assertTrue(dumped.endswith("\n"))
        self.assertIn('\n  {\n    "id":', dumped)
        site = '{\n  "title": "보안사고 알리미",\n  "lastUpdated": "2026-12-30T09:55:28+09:00",\n  "kpis": []\n}\n'
        updated = replace_last_updated(site, "2026-12-30T18:00:00+09:00")
        self.assertIn("2026-12-30T18:00:00+09:00", updated)
        self.assertIn('"title": "보안사고 알리미"', updated)
        self.assertIn('"kpis": []', updated)


class GeminiTests(unittest.TestCase):
    def test_missing_key(self):
        old = os.environ.pop("GEMINI_API_KEY", None)
        try:
            with self.assertRaises(MissingKey):
                generate_json("{}", mock_response=None)
        finally:
            if old is not None:
                os.environ["GEMINI_API_KEY"] = old

    def test_mock_response(self):
        parsed, meta = generate_json("{}", mock_response={"additions": []})
        self.assertEqual(parsed["additions"], [])
        self.assertTrue(meta["mocked"])
        self.assertEqual(meta["requests"], 0)


class RunDryRunTests(unittest.TestCase):
    def test_dry_run_does_not_write_site_and_missing_key_exits_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            site = tmp_path / "site"
            out = tmp_path / "out"
            (site / "data").mkdir(parents=True)
            (site / "scripts").mkdir()
            incidents = sample_incidents()
            (site / "data" / "incidents.json").write_text(dump_incidents(incidents), encoding="utf-8")
            (site / "data" / "site.json").write_text(
                '{\n  "lastUpdated": "2026-12-30T09:55:28+09:00"\n}\n',
                encoding="utf-8",
            )
            before_inc = (site / "data" / "incidents.json").read_text(encoding="utf-8")
            before_site = (site / "data" / "site.json").read_text(encoding="utf-8")

            env = os.environ.copy()
            env.pop("GEMINI_API_KEY", None)
            env.pop("AUTO_PUBLISH", None)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pipeline.run",
                    "--site-dir",
                    str(site),
                    "--out-dir",
                    str(out),
                ],
                cwd=str(ROOT),
                env=env,
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertIn("GEMINI_API_KEY", proc.stdout)
            self.assertEqual((site / "data" / "incidents.json").read_text(encoding="utf-8"), before_inc)
            self.assertEqual((site / "data" / "site.json").read_text(encoding="utf-8"), before_site)

    def test_mock_run_writes_proposal_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            site = tmp_path / "site"
            out = tmp_path / "out"
            (site / "data").mkdir(parents=True)
            incidents = sample_incidents()
            (site / "data" / "incidents.json").write_text(dump_incidents(incidents), encoding="utf-8")
            (site / "data" / "site.json").write_text(
                '{\n  "lastUpdated": "2026-12-29T09:00:00+09:00"\n}\n',
                encoding="utf-8",
            )
            # 수집은 네트워크를 타므로 mock 실행은 apply 단위에서 검증하고,
            # 여기서는 수집 결과가 비어도 사이트가 안 바뀌는지 확인합니다.
            env = os.environ.copy()
            env["GEMINI_API_KEY"] = "test-key-not-real"
            articles = {
                "since": "2026-12-29T09:00:00+09:00",
                "now": "2026-12-30T18:00:00+09:00",
                "sources": [{"id": "newsis-industry", "label": "뉴시스", "ok": True, "items": 1, "kept": 1, "error": ""}],
                "articles": [
                    {
                        "id": "a001",
                        "title": "콜센터 위탁사 해킹",
                        "url": "https://www.newsis.com/view/NISX20261229_0003928330",
                        "srcLabel": "뉴시스",
                        "publishedAt": "2026-12-29T18:16:26+09:00",
                        "description": "고객정보 유출",
                        "body": "콜센터 위탁사 해킹으로 고객정보가 유출됐다.",
                    }
                ],
                "allowedUrls": ["https://www.newsis.com/view/NISX20261229_0003928330"],
            }
            articles_path = tmp_path / "articles.json"
            articles_path.write_text(json.dumps(articles, ensure_ascii=False), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pipeline.run",
                    "--site-dir",
                    str(site),
                    "--out-dir",
                    str(out),
                    "--mock-response",
                    str(FIXTURES / "mock-proposal.json"),
                    "--articles-json",
                    str(articles_path),
                ],
                cwd=str(ROOT),
                env=env,
                text=True,
                capture_output=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
            self.assertEqual(
                (site / "data" / "incidents.json").read_text(encoding="utf-8"),
                dump_incidents(incidents),
            )
            proposed = json.loads((out / "proposed-incidents.json").read_text(encoding="utf-8"))
            self.assertEqual(len(proposed), 2)
            summary = (out / "summary.md").read_text(encoding="utf-8")
            self.assertIn("미리보기", summary)
            self.assertIn("뉴시스", summary)


if __name__ == "__main__":
    unittest.main()
