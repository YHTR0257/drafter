"""Public CLI settings and host dispatch."""

import os
from pathlib import Path
from unittest.mock import Mock

import pytest
from click.testing import CliRunner

from drafter import cli


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(cli, "REPO_ROOT", tmp_path)
    for name in [
        "PAPERS_DIR",
        "main_tex",
        "format",
        "skip_lint",
        "word_template",
        "word_template_dir",
        "citation_style",
    ]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DRAFTER_IN_CONTAINER", "1")
    (tmp_path / "papers").mkdir()
    return tmp_path


def test_host_dispatch(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DRAFTER_IN_CONTAINER")
    monkeypatch.setenv("DRAFTER_API_KEY", "test-secret")
    command = Mock()
    monkeypatch.setattr(cli, "execute", command)
    result = CliRunner().invoke(cli.main, ["compile", "--paper", "論文 名", "--to", "pdf"])
    assert result.exit_code == 0, result.output
    args, env = command.call_args.args
    assert args[-6:] == ["drafter", "compile", "--paper", "論文 名", "--to", "pdf"]
    assert "DRAFTER_API_KEY" in args and "test-secret" not in args
    assert env["HOST_UID"] == str(os.getuid())
    monkeypatch.setenv("citation_style", "nature")
    result = CliRunner().invoke(
        cli.main, ["compile", "--paper", "sample", "--to", "docx", "--citation-style", "ieee"]
    )
    assert result.exit_code == 0, result.output
    args, env = command.call_args.args
    assert args[-2:] == ["--citation-style", "ieee"]
    assert "citation_style" in args and env["citation_style"] == "nature"


def test_paper_defaults_and_cli_priority(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paper = repo / "papers/sample"
    paper.mkdir()
    for name in ["原稿.tex", "override.tex"]:
        (paper / name).write_text("content")
    templates = repo / "templates"
    templates.mkdir()
    for name in ["custom.docx", "cli.docx"]:
        (templates / name).touch()
    (paper / "paper.yml").write_text(
        f"main_tex: 原稿.tex\nword_template: custom.docx\nword_template_dir: {templates}\n"
    )
    monkeypatch.setattr(cli, "lint_paper", Mock(return_value=0))
    convert = Mock(return_value=0)
    monkeypatch.setattr(cli, "convert", convert)
    runner = CliRunner()
    args = ["compile", "--paper", "sample", "--to", "docx"]
    result = runner.invoke(cli.main, args)
    assert result.exit_code == 0, result.output
    assert convert.call_args.args[0] == Path("原稿.tex")
    assert convert.call_args.args[2] == templates / "custom.docx"
    monkeypatch.setenv("main_tex", "override.tex")
    result = runner.invoke(
        cli.main, args + ["--main-tex", "原稿.tex", "--word-template", "cli.docx"]
    )
    assert result.exit_code == 0, result.output
    assert convert.call_args.args[0] == Path("原稿.tex")
    assert convert.call_args.args[2] == templates / "cli.docx"


def test_lint_blocks_compile(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    paper = repo / "papers/sample"
    paper.mkdir()
    (paper / "main.tex").write_text("content")
    monkeypatch.setattr(cli, "lint_paper", Mock(return_value=1))
    command = Mock()
    monkeypatch.setattr(cli, "execute", command)
    runner = CliRunner()
    args = ["compile", "--paper", "sample"]
    assert runner.invoke(cli.main, args).exit_code == 1
    command.assert_not_called()
    result = runner.invoke(cli.main, args + ["--skip-lint", "1"])
    assert result.exit_code == 0, result.output
    assert command.call_args.args[0][0] == "latexmk"


@pytest.mark.parametrize("layout", ["article", "short", "review", "thesis-paper"])
def test_nature_citations_only_for_article(
    repo: Path, monkeypatch: pytest.MonkeyPatch, layout: str
) -> None:
    paper = repo / "papers/sample"
    paper.mkdir()
    (paper / "main.tex").write_text("content")
    monkeypatch.setattr(cli, "lint_paper", Mock(return_value=0))
    monkeypatch.setattr(cli, "generate_templates", Mock(return_value=0))
    convert = Mock(return_value=0)
    monkeypatch.setattr(cli, "convert", convert)
    result = CliRunner().invoke(
        cli.main, ["compile", "--paper", "sample", "--to", "docx", "--format", layout]
    )
    assert result.exit_code == 0, result.output
    expected = repo / "templates/pandoc/nature.csl" if layout == "article" else None
    assert convert.call_args.kwargs["csl"] == expected


@pytest.mark.parametrize(
    ("configured", "environment", "option", "expected"),
    [
        ("ieee", None, None, "ieee"),
        ("nature", "ieee", None, "ieee"),
        ("ieee", "ieee", "nature", "nature"),
        ("invalid", None, None, None),
    ],
)
def test_citation_style_priority_and_validation(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    configured: str,
    environment: str | None,
    option: str | None,
    expected: str | None,
) -> None:
    paper = repo / "papers/sample"
    paper.mkdir()
    (paper / "main.tex").write_text("content")
    (paper / "paper.yml").write_text(f"citation_style: {configured}\n")
    monkeypatch.setattr(cli, "lint_paper", Mock(return_value=0))
    monkeypatch.setattr(cli, "generate_templates", Mock(return_value=0))
    convert = Mock(return_value=0)
    monkeypatch.setattr(cli, "convert", convert)
    if environment is not None:
        monkeypatch.setenv("citation_style", environment)
    args = ["compile", "--paper", "sample", "--to", "docx"]
    if option:
        args += ["--citation-style", option]
    result = CliRunner().invoke(cli.main, args)
    if expected is None:
        assert result.exit_code != 0
        assert "citation_style must be nature or ieee" in result.output
        convert.assert_not_called()
    else:
        assert result.exit_code == 0, result.output
        assert convert.call_args.kwargs["csl"] == repo / f"templates/pandoc/{expected}.csl"
