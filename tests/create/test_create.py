"""Create script (tools/go-task/create/create.py): paper skeleton creation."""

import importlib.util
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

SCRIPT = Path(__file__).resolve().parents[2] / "tools/go-task/create/create.py"
_spec = importlib.util.spec_from_file_location("drafter_create_script", SCRIPT)
assert _spec is not None and _spec.loader is not None
create_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = create_mod
_spec.loader.exec_module(create_mod)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(create_mod, "ROOT", tmp_path)
    monkeypatch.delenv("PAPERS_DIR", raising=False)
    (tmp_path / "papers").mkdir()
    return tmp_path


def test_script_root_is_repository_root() -> None:
    assert (SCRIPT.parents[3] / "Taskfile.yml").is_file()


def test_japanese_creation_preserves_existing(repo: Path) -> None:
    runner = CliRunner()
    args = ["--paper", "日本語の 論文"]
    assert runner.invoke(create_mod.main, args).exit_code == 0
    paper = repo / "papers/日本語の 論文"
    assert len(list((paper / "sections").glob("*.tex"))) == 5
    assert (paper / "paper.yml").is_file() and (paper / ".latexmkrc").is_file()
    original = (paper / "main.tex").read_bytes()
    assert runner.invoke(create_mod.main, args).exit_code != 0
    assert (paper / "main.tex").read_bytes() == original


@pytest.mark.parametrize("name", ["..", "../outside", "a/b", "a\\b", "bad\nname"])
def test_invalid_names(repo: Path, name: str) -> None:
    assert CliRunner().invoke(create_mod.main, ["--paper", name]).exit_code != 0
    assert not list((repo / "papers").iterdir())
