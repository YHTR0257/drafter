"""Exercise Task routing with a stub uv executable."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

TASK_BIN = os.environ.get("TASK_BIN") or shutil.which("task")
# go-task prints GitHub annotations to stdout when GITHUB_ACTIONS is set; tests parse stdout.
BASE_ENV = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
pytestmark = pytest.mark.skipif(not TASK_BIN, reason="go-task required (or set TASK_BIN)")
ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("task", "options", "expected"),
    [
        (
            "compile:pdf",
            ["paper=日本語の 論文"],
            ["compile", "--paper", "日本語の 論文", "--to", "pdf"],
        ),
        (
            "compile:docx",
            ["paper=sample", "format=review"],
            ["compile", "--paper", "sample", "--to", "docx", "--format", "review"],
        ),
        ("lint", ["paper=sample"], ["lint", "--paper", "sample"]),
        (
            "compile:docx",
            ["paper=sample", "citation_style=ieee"],
            ["compile", "--paper", "sample", "--to", "docx", "--citation-style", "ieee"],
        ),
        ("review", ["paper=sample"], ["review", "--paper", "sample"]),
    ],
)
def test_routes(tmp_path: Path, task: str, options: list[str], expected: list[str]) -> None:
    shutil.copy(ROOT / "Taskfile.yml", tmp_path)
    shutil.copytree(ROOT / "tools/go-task", tmp_path / "tools/go-task")
    stub = tmp_path / "uv"
    stub.write_text("#!/usr/bin/env python3\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n")
    stub.chmod(0o755)
    result = subprocess.run(
        [str(TASK_BIN), task, *options],
        cwd=tmp_path,
        env={**BASE_ENV, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    check, command = [json.loads(line) for line in result.stdout.splitlines()]
    assert check[-3:-1] == ["check", "--need"] and check[-1] == "papers,bib,fonts,figures"
    assert command == ["run", "drafter", *expected]


@pytest.mark.parametrize(
    ("task", "options", "script", "expected"),
    [
        ("setup", [], "setup/setup.py", []),
        ("setup", ["os=macos"], "setup/setup.py", ["--os", "macos"]),
        ("setup", ["os=wsl"], "setup/setup.py", ["--os", "wsl"]),
        ("create:paper", ["paper=新規 論文"], "create/create.py", ["--paper", "新規 論文"]),
        (
            "generate:fig",
            ["path=figures/図 1.mmd"],
            "generate/generate.py",
            ["--path", "figures/図 1.mmd"],
        ),
        (
            "generate:fig:plantuml",
            ["path=figures/図.puml"],
            "generate/generate.py",
            ["--path", "figures/図.puml", "--mode", "plantuml"],
        ),
    ],
)
def test_script_tasks_run_from_any_path(
    tmp_path: Path, task: str, options: list[str], script: str, expected: list[str]
) -> None:
    project = tmp_path / "日本語の 作業場"
    project.mkdir()
    shutil.copy(ROOT / "Taskfile.yml", project)
    shutil.copytree(ROOT / "tools/go-task", project / "tools/go-task")
    stub = tmp_path / "uv"
    stub.write_text("#!/usr/bin/env python3\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n")
    stub.chmod(0o755)
    result = subprocess.run(
        [str(TASK_BIN), task, *options],
        cwd=project,
        env={**BASE_ENV, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    *checks, last = [json.loads(line) for line in result.stdout.splitlines()]
    run, flag, path, *rest = last
    assert (run, flag) == ("run", "--script")
    assert Path(path).resolve() == (project / "tools/go-task" / script).resolve()
    assert rest == expected
    if task.startswith(("create", "generate")):
        need = "papers" if task.startswith("create") else "figures"
        assert checks[0][-3:] == ["check", "--need", need]
    else:
        assert checks == []  # setup itself is never preceded by the check


def stub_project(tmp_path: Path) -> dict[str, str]:
    """Copy the Task files and put a stub uv first on PATH; return the environment."""
    shutil.copy(ROOT / "Taskfile.yml", tmp_path)
    shutil.copytree(ROOT / "tools/go-task", tmp_path / "tools/go-task")
    stub = tmp_path / "uv"
    stub.write_text("#!/usr/bin/env python3\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n")
    stub.chmod(0o755)
    return {**BASE_ENV, "PATH": f"{tmp_path}:{os.environ['PATH']}"}


def test_missing_paper_fails_in_task_layer(tmp_path: Path) -> None:
    env = stub_project(tmp_path)
    result = subprocess.run(
        [str(TASK_BIN), "compile:pdf"],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert "paper" in result.stderr
    assert result.stdout == ""  # the stub uv was never reached


def test_invalid_os_is_passed_to_the_script(tmp_path: Path) -> None:
    """Task does not validate os; the script rejects it (see tests/setup)."""
    env = stub_project(tmp_path)
    result = subprocess.run(
        [str(TASK_BIN), "setup", "os=windows"],
        cwd=tmp_path,
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)[-2:] == ["--os", "windows"]


def test_help_without_configuration(tmp_path: Path) -> None:
    shutil.copy(ROOT / "Taskfile.yml", tmp_path)
    shutil.copytree(ROOT / "tools/go-task", tmp_path / "tools/go-task")
    for args in [[], ["help"], ["--list"]]:
        result = subprocess.run(
            [str(TASK_BIN), *args],
            cwd=tmp_path,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "compile:pdf" in result.stdout and "compile:docx" in result.stdout


NEEDS_BY_TASK = [
    ("compile:pdf", ["paper=x"], "papers,bib,fonts,figures"),
    ("compile:docx", ["paper=x"], "papers,bib,fonts,figures"),
    ("compile:templates", [], "papers,bib,fonts,figures"),
    ("lint", ["paper=x"], "papers,bib,fonts,figures"),
    ("review", ["paper=x"], "papers,bib,fonts,figures"),
    ("docker:build", [], "papers,bib,fonts,figures"),
    ("docker:up", [], "papers,bib,fonts,figures"),
    ("docker:down", [], "papers,bib,fonts,figures"),
    ("docker:bash", [], "papers,bib,fonts,figures"),
    ("create:paper", ["paper=x"], "papers"),
    ("generate:fig", ["path=figures/a.puml"], "figures"),
    ("generate:fig:drawio", ["path=figures/a.drawio"], "figures"),
]


@pytest.mark.parametrize(("task", "options", "need"), NEEDS_BY_TASK)
def test_failed_check_stops_the_task(
    tmp_path: Path, task: str, options: list[str], need: str
) -> None:
    """The preflight runs first with the task's own items; its failure stops everything."""
    shutil.copy(ROOT / "Taskfile.yml", tmp_path)
    shutil.copytree(ROOT / "tools/go-task", tmp_path / "tools/go-task")
    stub = tmp_path / "uv"
    stub.write_text(
        "#!/usr/bin/env python3\nimport json, sys\n"
        "print(json.dumps(sys.argv[1:]))\n"
        "sys.exit(1 if 'check' in sys.argv else 0)\n"
    )
    stub.chmod(0o755)
    result = subprocess.run(
        [str(TASK_BIN), task, *options],
        cwd=tmp_path,
        env={**BASE_ENV, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    calls = [json.loads(line) for line in result.stdout.splitlines()]
    assert len(calls) == 1  # only the check ran; the real command never started
    assert calls[0][-3:] == ["check", "--need", need]


def test_setup_help_and_list_skip_the_check(tmp_path: Path) -> None:
    env = stub_project(tmp_path)
    (tmp_path / "uv").write_text("#!/bin/sh\necho CHECK-CALLED >&2\nexit 1\n")
    for args in [[], ["help"], ["--list"]]:
        result = subprocess.run(
            [str(TASK_BIN), *args],
            cwd=tmp_path,
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "CHECK-CALLED" not in result.stderr
