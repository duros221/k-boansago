"""gh-pages 게시. dry-run 에서는 호출하지 않습니다."""
from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path


class PublishError(Exception):
    pass


def run_git(args: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=check,
        text=True,
        capture_output=True,
    )


def validate_site(site_dir: Path) -> None:
    proc = subprocess.run(
        ["python3", "scripts/validate.py"],
        cwd=str(site_dir),
        text=True,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise PublishError(
            "scripts/validate.py 실패로 커밋하지 않습니다.\n"
            + (proc.stdout or "")
            + (proc.stderr or "")
        )


def commit_and_push(site_dir: Path, message: str, retries: int = 3) -> str:
    run_git(["config", "user.name", "github-actions[bot]"], site_dir)
    run_git(
        ["config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"],
        site_dir,
    )
    run_git(["add", "--", "data/incidents.json", "data/site.json"], site_dir)
    status = run_git(["status", "--porcelain", "--", "data/incidents.json", "data/site.json"], site_dir)
    if not status.stdout.strip():
        return ""
    run_git(["commit", "-m", message], site_dir)
    last_err = ""
    for attempt in range(1, retries + 1):
        push = run_git(["push", "origin", "HEAD:gh-pages"], site_dir, check=False)
        if push.returncode == 0:
            sha = run_git(["rev-parse", "HEAD"], site_dir).stdout.strip()
            return sha
        last_err = (push.stderr or push.stdout or "").strip()
        # 다른 커밋이 먼저 올라간 경우 최신 gh-pages 위로 다시 올립니다.
        fetch = run_git(["fetch", "origin", "gh-pages"], site_dir, check=False)
        if fetch.returncode != 0:
            time.sleep(2 * attempt)
            continue
        rebase = run_git(["pull", "--rebase", "origin", "gh-pages"], site_dir, check=False)
        if rebase.returncode != 0:
            run_git(["rebase", "--abort"], site_dir, check=False)
            raise PublishError(
                "gh-pages 동시 푸시와 충돌했습니다. 데이터 파일을 확인한 뒤 다시 실행하세요.\n"
                + (rebase.stderr or rebase.stdout or last_err)
            )
        time.sleep(2 * attempt)
    raise PublishError(f"gh-pages 푸시에 실패했습니다: {last_err}")


def request_pages_build(repo: str, token: str) -> dict:
    url = f"https://api.github.com/repos/{repo}/pages/builds"
    req = urllib.request.Request(
        url,
        data=b"{}",
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "k-boansago-updater",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise PublishError(f"Pages 빌드 요청 실패 HTTP {exc.code}: {body[:300]}") from exc


def wait_for_pages_build(repo: str, token: str, commit: str, timeout_sec: int = 180) -> str:
    url = f"https://api.github.com/repos/{repo}/pages/builds/latest"
    deadline = time.time() + timeout_sec
    last = ""
    while time.time() < deadline:
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "k-boansago-updater",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            last = str(exc)
            time.sleep(5)
            continue
        last = f"{data.get('status')} {data.get('commit')}"
        if data.get("commit") == commit and data.get("status") == "built":
            return "built"
        if data.get("commit") == commit and data.get("status") == "errored":
            raise PublishError(f"Pages 빌드 실패: {data.get('error')}")
        time.sleep(5)
    return last or "timeout"


def github_token() -> str:
    return (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
