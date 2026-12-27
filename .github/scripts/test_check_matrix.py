"""Check the CI planner with simulated GitHub responses and a local output file."""

import json
import runpy
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

SCRIPT = Path(__file__).with_name("check_matrix.py")
REPO = "example/bridge"
HEAD = "1" * 40
MERGE = "2" * 40
TREE = "3" * 40
PULLS = f"commits/{MERGE}/pulls"
RUNS = f"actions/workflows/ci.yml/runs?event=pull_request&head_sha={HEAD}"
JOBS = "actions/runs/42/jobs?filter=latest"
ARTIFACTS = "actions/runs/42/artifacts"


@pytest.fixture
def responses() -> dict:
    return {
        PULLS: [
            {
                "number": 7,
                "merged_at": "2026-01-01T00:00:00Z",
                "merge_commit_sha": MERGE,
                "base": {"ref": "main"},
                "head": {"ref": "feat/example", "sha": HEAD, "repo": {"full_name": REPO}},
            }
        ],
        RUNS: {
            "workflow_runs": [
                {
                    "id": 42,
                    "head_sha": HEAD,
                    "head_branch": "feat/example",
                    "head_repository": {"full_name": REPO},
                    "event": "pull_request",
                    "status": "completed",
                    "conclusion": "success",
                }
            ]
        },
        JOBS: {
            "jobs": [
                {"name": f"{os} / Python {version}", "conclusion": "success"}
                for os in ["ubuntu-latest", "windows-latest", "macos-latest"]
                for version in ["3.11", "3.12", "3.13", "3.14", "3.15"]
            ]
            + [{"name": "plan", "conclusion": "skipped"}]
        },
        ARTIFACTS: {"artifacts": [{"name": f"pr-7-tree-{TREE}", "expired": False}]},
    }


@pytest.fixture
def output(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, responses: dict) -> Path:
    output = tmp_path / "output"
    monkeypatch.setenv("GH_REPO", REPO)
    monkeypatch.setenv("GITHUB_SHA", MERGE)
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))

    def command(args: list[str], **kwargs: object) -> str:
        if args == ["git", "rev-parse", "HEAD^{tree}"]:
            return TREE
        assert args[:2] == ["gh", "api"]
        assert args[2].startswith(f"repos/{REPO}/")
        return json.dumps(responses[args[2].removeprefix(f"repos/{REPO}/")])

    monkeypatch.setattr(subprocess, "check_output", command)
    return output


def test_identical_tree_keeps_main_package_build(output: Path) -> None:
    runpy.run_path(str(SCRIPT), run_name="__main__")
    assert output.read_text() == "reuse=true\n"


@pytest.mark.parametrize("reason", ["missing", "ambiguous", "fork", "wrong-merge", "wrong-base"])
def test_require_matching_internal_merge(output: Path, responses: dict, reason: str) -> None:
    pulls = responses[PULLS]
    if reason == "missing":
        pulls.clear()
    elif reason == "ambiguous":
        pulls.append(pulls[0])
    elif reason == "fork":
        pulls[0]["head"]["repo"]["full_name"] = "fork/bridge"
    elif reason == "wrong-merge":
        pulls[0]["merge_commit_sha"] = HEAD
    else:
        pulls[0]["base"]["ref"] = "dev"
    runpy.run_path(str(SCRIPT), run_name="__main__")
    assert not output.exists()


@pytest.mark.parametrize(
    "change",
    [
        {"status": "in_progress"},
        {"conclusion": "failure"},
        {"head_sha": MERGE},
        {"head_branch": "other"},
        {"head_repository": {"full_name": "fork/bridge"}},
        {"event": "push"},
    ],
)
def test_newer_unverified_run_prevents_reuse(output: Path, responses: dict, change: dict) -> None:
    runs = responses[RUNS]["workflow_runs"]
    runs.append({**runs[0], "id": 43, **change})
    # Even a complete set of jobs and a marker cannot rescue an invalid run.
    responses[JOBS.replace("42", "43")] = responses[JOBS]
    responses[ARTIFACTS.replace("42", "43")] = responses[ARTIFACTS]
    runpy.run_path(str(SCRIPT), run_name="__main__")
    assert not output.exists()


@pytest.mark.parametrize("conclusion", ["cancelled", "skipped", "failure", None])
def test_one_missing_success_requires_full_matrix(
    output: Path, responses: dict, conclusion: str | None
) -> None:
    responses[JOBS]["jobs"][12]["conclusion"] = conclusion
    runpy.run_path(str(SCRIPT), run_name="__main__")
    assert not output.exists()


@pytest.mark.parametrize(
    "change", [{"name": f"pr-7-tree-{HEAD}"}, {"name": f"pr-8-tree-{TREE}"}, {"expired": True}]
)
def test_wrong_or_expired_marker(output: Path, responses: dict, change: dict) -> None:
    responses[ARTIFACTS]["artifacts"][0].update(change)
    runpy.run_path(str(SCRIPT), run_name="__main__")
    assert not output.exists()


@pytest.mark.parametrize("endpoint", [RUNS, JOBS, ARTIFACTS])
def test_missing_metadata(output: Path, responses: dict, endpoint: str) -> None:
    responses[endpoint] = {}
    runpy.run_path(str(SCRIPT), run_name="__main__")
    assert not output.exists()


def test_api_timeout(output: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = Mock(side_effect=[TREE, subprocess.TimeoutExpired("gh", 20)])
    monkeypatch.setattr(subprocess, "check_output", client)
    runpy.run_path(str(SCRIPT), run_name="__main__")
    assert not output.exists()
