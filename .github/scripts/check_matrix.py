"""Decide whether a main push still needs the full RB-DMX1 CI matrix."""

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

EXPECTED_JOBS = {
    f"{system}-latest / Python 3.{minor}"
    for system in ("ubuntu", "windows", "macos")
    for minor in range(11, 16)
}


def _api(endpoint: str) -> Any:
    url = f"repos/{os.environ['GH_REPO']}/{endpoint}"
    return json.loads(subprocess.check_output(["gh", "api", url], timeout=20))


def tested_tree(sha: str, tree: str) -> bool:
    """Require one merged internal PR, its latest complete matrix and its tree marker."""
    repo = os.environ["GH_REPO"]
    matches = [
        pull
        for pull in _api(f"commits/{sha}/pulls")
        if pull["merge_commit_sha"] == sha
        and pull["merged_at"]
        and pull["base"]["ref"] == "main"
        and pull["head"]["repo"]
        and pull["head"]["repo"]["full_name"] == repo
    ]
    if len(matches) != 1:
        return False

    pr = matches[0]
    head = pr["head"]["sha"]
    if not re.fullmatch(r"[a-f0-9]{40}", head):
        return False
    history = _api(f"actions/workflows/ci.yml/runs?event=pull_request&head_sha={head}")
    latest = max(history["workflow_runs"], key=lambda run: int(run["id"]), default=None)
    if not latest or (
        latest["event"] != "pull_request"
        or latest["head_sha"] != head
        or latest["head_branch"] != pr["head"]["ref"]
        or latest["head_repository"]["full_name"] != repo
        or latest["status"] != "completed"
        or latest["conclusion"] != "success"
    ):
        return False

    run = f"actions/runs/{int(latest['id'])}"
    jobs = _api(f"{run}/jobs?filter=latest")["jobs"]
    passed = {job["name"] for job in jobs if job["conclusion"] == "success"}
    if not EXPECTED_JOBS <= passed:
        return False

    # Compare names only. Release packages always come from the trusted main build.
    marker = f"pr-{int(pr['number'])}-tree-{tree}"
    return any(
        artifact["name"] == marker and artifact["expired"] is False
        for artifact in _api(f"{run}/artifacts")["artifacts"]
    )


def main() -> None:
    try:
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], text=True).strip()
        if not tested_tree(os.environ["GITHUB_SHA"], tree):
            print("No matching successful PR matrix. Running all 15 jobs.")
            return
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError):
        print("::warning::Could not verify the PR matrix. Running all 15 jobs.")
        return

    print(f"PR checks cover tree {tree}. Rebuilding and testing packages on Ubuntu.")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as output:
        print("reuse=true", file=output)


if __name__ == "__main__":
    main()
