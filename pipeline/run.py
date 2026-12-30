"""수집 → Gemini → 검증 → dry-run 또는 게시."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from pipeline.apply import apply_proposal, dump_incidents, load_json, replace_last_updated
from pipeline.collect import collect_articles
from pipeline.config import auto_publish_enabled
from pipeline.gemini import GeminiError, MissingKey, generate_json
from pipeline.prompt import build_prompt
from pipeline.publish import (
    PublishError,
    commit_and_push,
    github_token,
    request_pages_build,
    validate_site,
    wait_for_pages_build,
)
from pipeline.report import kst_stamp, render_summary


def write_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def append_step_summary(text: str) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(text)
        if not text.endswith("\n"):
            fh.write("\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="보안사고 알리미 자동 업데이트")
    p.add_argument("--site-dir", required=True, help="gh-pages 체크아웃 경로")
    p.add_argument("--out-dir", required=True, help="제안·요약 산출물 경로")
    p.add_argument("--collect-only", action="store_true", help="수집만 하고 Gemini를 호출하지 않음")
    p.add_argument("--mock-response", help="Gemini 대신 사용할 JSON 파일")
    p.add_argument("--articles-json", help="수집을 건너뛰고 사용할 기사 JSON")
    p.add_argument("--publish", action="store_true", help="AUTO_PUBLISH 와 함께일 때만 실제 반영")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    site_dir = Path(args.site_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    incidents_path = site_dir / "data" / "incidents.json"
    site_path = site_dir / "data" / "site.json"
    incidents = load_json(incidents_path)
    site = load_json(site_path)
    last_updated = site.get("lastUpdated") or ""

    mock = None
    if args.mock_response:
        mock = json.loads(Path(args.mock_response).read_text(encoding="utf-8"))

    if (
        not args.collect_only
        and mock is None
        and not (os.environ.get("GEMINI_API_KEY") or "").strip()
    ):
        msg = (
            "저장소 시크릿 GEMINI_API_KEY 가 없습니다. "
            "GitHub 저장소 Settings → Secrets and variables → Actions 에서 "
            "이름이 정확히 GEMINI_API_KEY 인 시크릿을 추가하세요. "
            "키가 없어 이번 실행은 데이터를 바꾸지 않고 종료합니다."
        )
        result = {
            "publish": False,
            "missingKey": True,
            "message": msg,
        }
        summary = render_summary(result)
        (out_dir / "summary.md").write_text(summary, encoding="utf-8")
        print(msg)
        append_step_summary(summary)
        return 0

    if args.articles_json:
        collection = load_json(Path(args.articles_json))
    else:
        collection = collect_articles(incidents=incidents, last_updated=last_updated)
    write_json(out_dir / "collection.json", collection)

    result = {
        "publish": False,
        "since": collection["since"],
        "sources": collection["sources"],
        "articleCount": len(collection["articles"]),
        "model": "",
        "requests": 0,
        "additions": [],
        "updates": [],
        "rejected": [],
        "skipped": [],
        "compensationLeads": [],
        "changed": False,
        "committed": False,
    }

    if args.collect_only:
        result["model"] = "(수집만)"
        summary = render_summary(result)
        (out_dir / "summary.md").write_text(summary, encoding="utf-8")
        print(summary)
        print(f"수집 기사 {len(collection['articles'])}건. 산출물: {out_dir}")
        return 0

    if not collection["articles"]:
        result["model"] = "(호출 안 함)"
        summary = render_summary(result)
        (out_dir / "summary.md").write_text(summary, encoding="utf-8")
        print(summary)
        append_step_summary(summary)
        return 0

    prompt = build_prompt(
        incidents=incidents,
        articles=collection["articles"],
        since=collection["since"],
    )
    (out_dir / "prompt.txt").write_text(prompt, encoding="utf-8")

    try:
        proposal, meta = generate_json(prompt, mock_response=mock)
    except MissingKey as exc:
        result["missingKey"] = True
        result["message"] = str(exc)
        summary = render_summary(result)
        (out_dir / "summary.md").write_text(summary, encoding="utf-8")
        print(str(exc))
        append_step_summary(summary)
        return 0
    except GeminiError as exc:
        result["model"] = meta_model_fallback()
        summary = render_summary(result)
        (out_dir / "summary.md").write_text(summary + f"\nGemini 오류: {exc}\n", encoding="utf-8")
        print(f"Gemini 오류: {exc}")
        append_step_summary(summary + f"\nGemini 오류: {exc}\n")
        return 1

    write_json(out_dir / "gemini-proposal.json", proposal)
    allowed = set(collection["allowedUrls"])
    applied = apply_proposal(incidents, proposal, allowed)
    result.update(
        {
            "model": meta.get("model"),
            "requests": meta.get("requests"),
            "additions": applied["additions"],
            "updates": applied["updates"],
            "rejected": applied["rejected"],
            "skipped": applied["skipped"],
            "compensationLeads": applied["compensationLeads"],
            "changed": applied["changed"],
        }
    )

    proposed_incidents = dump_incidents(applied["incidents"])
    (out_dir / "proposed-incidents.json").write_text(proposed_incidents, encoding="utf-8")
    stamp = kst_stamp()
    proposed_site = replace_last_updated(site_path.read_text(encoding="utf-8"), stamp)
    (out_dir / "proposed-site.json").write_text(proposed_site, encoding="utf-8")
    write_json(out_dir / "proposal-applied.json", {
        "additions": applied["additions"],
        "updates": applied["updates"],
        "rejected": applied["rejected"],
        "skipped": applied["skipped"],
        "compensationLeads": applied["compensationLeads"],
        "changed": applied["changed"],
        "lastUpdated": stamp if applied["changed"] else last_updated,
    })

    publish = bool(args.publish and auto_publish_enabled())
    result["publish"] = publish

    if publish and applied["changed"]:
        incidents_path.write_text(proposed_incidents, encoding="utf-8")
        site_path.write_text(proposed_site, encoding="utf-8")
        try:
            validate_site(site_dir)
            sha = commit_and_push(
                site_dir,
                "자동 업데이트: 주요 보안사고 데이터",
            )
            result["committed"] = bool(sha)
            token = github_token()
            repo = os.environ.get("GITHUB_REPOSITORY") or ""
            if sha and token and repo:
                request_pages_build(repo, token)
                wait_for_pages_build(repo, token, sha)
        except PublishError as exc:
            # 검증 실패 시 작업 트리의 데이터 파일을 되돌립니다.
            run_restore(site_dir)
            summary = render_summary(result) + f"\n게시 실패: {exc}\n"
            (out_dir / "summary.md").write_text(summary, encoding="utf-8")
            print(summary)
            append_step_summary(summary)
            return 1
    elif publish and not applied["changed"]:
        result["committed"] = False

    summary = render_summary(result)
    (out_dir / "summary.md").write_text(summary, encoding="utf-8")
    print(summary)
    append_step_summary(summary)
    # 검토자가 로그에서도 제안 JSON을 볼 수 있게 합니다.
    print("----- proposed additions/updates -----")
    print(json.dumps({
        "additions": applied["additions"],
        "updates": applied["updates"],
        "compensationLeads": applied["compensationLeads"],
    }, ensure_ascii=False, indent=2))
    return 0


def meta_model_fallback() -> str:
    return os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite"


def run_restore(site_dir: Path) -> None:
    import subprocess

    subprocess.run(
        ["git", "checkout", "--", "data/incidents.json", "data/site.json"],
        cwd=str(site_dir),
        check=False,
    )


if __name__ == "__main__":
    raise SystemExit(main())
