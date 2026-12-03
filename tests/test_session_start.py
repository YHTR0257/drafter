"""SessionStart sync against a local remote, without Gitea or network access."""

import importlib.util
import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".agents/hooks/start.py"
_spec = importlib.util.spec_from_file_location("session_start_hook", SCRIPT)
assert _spec is not None and _spec.loader is not None
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.hooksPath=/dev/null",
            *args,
        ],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


@pytest.fixture
def clones(tmp_path: Path) -> tuple[Path, Path]:
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "--bare", str(remote))
    upstream = tmp_path / "upstream"
    git(tmp_path, "init", "-b", "main", str(upstream))
    (upstream / "paper.md").write_text("initial\n")
    git(upstream, "add", "paper.md")
    git(upstream, "commit", "-m", "initial")
    git(upstream, "remote", "add", "origin", str(remote))
    git(upstream, "push", "-u", "origin", "main")
    local = tmp_path / "作業 コピー"
    git(tmp_path, "clone", "--branch", "main", str(remote), str(local))
    return upstream, local


@pytest.mark.parametrize("agent", ["codex", "claude"])
def test_agent_hook_pulls_from_subdirectory(clones: tuple[Path, Path], agent: str) -> None:
    upstream, local = clones
    (upstream / "paper.md").write_text("updated\n")
    git(upstream, "commit", "-am", "update")
    git(upstream, "push")
    target = local / ".agents/hooks/start.py"
    target.parent.mkdir(parents=True)
    shutil.copy(SCRIPT, target)
    config = ROOT / (".codex/hooks.json" if agent == "codex" else ".claude/settings.json")
    command = json.loads(config.read_text())["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    child = local / "subdirectory"
    child.mkdir()
    result = subprocess.run(
        command, cwd=child, shell=True, capture_output=True, timeout=20, check=False
    )
    assert result.returncode == 0
    assert result.stdout == result.stderr == b""
    assert (local / "paper.md").read_text() == "updated\n"
    assert git(local, "rev-parse", "HEAD") == git(upstream, "rev-parse", "HEAD")


@pytest.mark.parametrize("failure", ["offline", "conflict", "diverged"])
def test_pull_failure_preserves_local_work(clones: tuple[Path, Path], failure: str) -> None:
    upstream, local = clones
    if failure == "offline":
        git(local, "remote", "set-url", "origin", str(local / "missing.git"))
    else:
        (upstream / "paper.md").write_text("remote update\n")
        git(upstream, "commit", "-am", "remote update")
        git(upstream, "push")
    (local / "paper.md").write_text("local work\n")
    if failure == "diverged":
        git(local, "commit", "-am", "local update")
    before = git(local, "rev-parse", "HEAD")
    hook.pull_latest(local)
    assert git(local, "rev-parse", "HEAD") == before
    assert (local / "paper.md").read_text() == "local work\n"
    assert not (local / ".git/MERGE_HEAD").exists()
    assert git(local, "stash", "list") == ""


@pytest.mark.parametrize(
    "error", [OSError("git unavailable"), subprocess.TimeoutExpired("git", 15)]
)
def test_missing_git_and_timeout_do_not_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    command = Mock(side_effect=error)
    monkeypatch.setattr(subprocess, "run", command)
    hook.pull_latest(tmp_path)
    assert command.call_args.kwargs["timeout"] == 15
    assert command.call_args.kwargs["env"]["GIT_TERMINAL_PROMPT"] == "0"
