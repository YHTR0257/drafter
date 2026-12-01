"""Exercise Task routing with a stub uv executable."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

TASK_BIN = os.environ.get("TASK_BIN") or shutil.which("task")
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
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == ["run", "drafter", *expected]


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
        env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"},
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    run, flag, path, *rest = json.loads(result.stdout)
    assert (run, flag) == ("run", "--script")
    assert Path(path).resolve() == (project / "tools/go-task" / script).resolve()
    assert rest == expected


@pytest.mark.parametrize("args", [["compile:pdf"], ["setup", "os=windows"]])
def test_required_inputs(args: list[str]) -> None:
    result = subprocess.run([str(TASK_BIN), *args], cwd=ROOT, capture_output=True, timeout=30)
    assert result.returncode != 0


def test_help_without_configuration(tmp_path: Path) -> None:
    shutil.copy(ROOT / "Taskfile.yml", tmp_path)
    shutil.copytree(ROOT / "tools/go-task", tmp_path / "tools/go-task")
    for args in [[], ["help"], ["--list"]]:
        result = subprocess.run(
            [str(TASK_BIN), *args], cwd=tmp_path, text=True, capture_output=True, timeout=30
        )
        assert result.returncode == 0, result.stderr
        assert "compile:pdf" in result.stdout and "compile:docx" in result.stdout
