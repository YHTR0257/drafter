"""Unified CLI settings, host dispatch, creation and setup."""

import dataclasses
import os
import platform
import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock

import click
import pytest
from click.testing import CliRunner
from dotenv import dotenv_values

from drafter import cli, workspace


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
    ]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DRAFTER_IN_CONTAINER", "1")
    (tmp_path / "papers").mkdir()
    return tmp_path


def test_japanese_creation_preserves_existing(repo: Path) -> None:
    runner = CliRunner()
    args = ["create-paper", "--paper", "日本語の 論文"]
    assert runner.invoke(cli.main, args).exit_code == 0
    paper = repo / "papers/日本語の 論文"
    assert len(list((paper / "sections").glob("*.tex"))) == 5
    assert (paper / "paper.yml").is_file() and (paper / ".latexmkrc").is_file()
    original = (paper / "main.tex").read_bytes()
    assert runner.invoke(cli.main, args).exit_code != 0
    assert (paper / "main.tex").read_bytes() == original


@pytest.mark.parametrize("name", ["..", "../outside", "a/b", "a\\b", "bad\nname"])
def test_invalid_names(repo: Path, name: str) -> None:
    assert CliRunner().invoke(cli.main, ["create-paper", "--paper", name]).exit_code != 0
    assert not list((repo / "papers").iterdir())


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


@pytest.mark.parametrize("target", ["macos", "wsl"])
def test_setup_preserves_env(repo: Path, monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    (repo / ".env").write_text("OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    command = Mock()
    monkeypatch.setattr(workspace, "run_setup_command", command)
    monkeypatch.setattr(workspace, "check_figure_tools", lambda *_a: [])
    result = CliRunner().invoke(cli.main, ["setup", "--os", target], input="n\nn\nn\nn\n")
    assert result.exit_code == 0, result.output
    assert (repo / ".env").read_text() == "OTHER=value\n"
    assert command.call_count == 2


def test_setup_updates_paths(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / ".env").write_text("OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(workspace, "run_setup_command", Mock())
    paths = [repo / "日本語の 論文", repo / "文献", repo / "fonts"]
    for path in paths:
        path.mkdir()
    answers = "y\n" + "\n".join(str(path) for path in paths) + "\nn\nn\nn\n"
    result = CliRunner().invoke(cli.main, ["setup", "--os", "macos"], input=answers)
    assert result.exit_code == 0, result.output
    values = dotenv_values(repo / ".env")
    assert values["OTHER"] == "value" and values["PAPERS_DIR"] == str(paths[0])


def test_windows_path_conversion(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = repo / "Windowsからの 論文"
    target.mkdir()
    command = Mock(return_value=f"{target}\n")
    monkeypatch.setattr(subprocess, "check_output", command)
    assert workspace.setup_path(r"C:\Users\name\論文", "wsl") == target
    command.assert_called_once_with(["wslpath", "-u", r"C:\Users\name\論文"], text=True)


@pytest.mark.parametrize("target", ["macos", "wsl"])
def test_setup_install_method(repo: Path, monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    (repo / ".env").write_text("OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: None if name == "task" else f"/bin/{name}")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: repo / "home"))
    monkeypatch.setenv("PATH", os.environ["PATH"])
    command = Mock()
    monkeypatch.setattr(workspace, "run_setup_command", command)
    result = CliRunner().invoke(cli.main, ["setup", "--os", target], input="y\nn\nn\nn\nn\n")
    assert result.exit_code == 0, result.output
    commands = [call.args[0] for call in command.call_args_list]
    if target == "macos":
        assert ["brew", "install", "go-task"] in commands
    else:
        assert any(
            args[0] == "curl" and "https://taskfile.dev/install.sh" in args for args in commands
        )
        assert any(args[0] == "sh" and "-b" in args for args in commands)


@pytest.mark.parametrize(
    ("target", "hint"), [("macos", "brew install --cask drawio"), ("wsl", "WSLg")]
)
def test_check_figure_tools_reports_missing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], target: str, hint: str
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    assert workspace.check_figure_tools(target) == ["drawio", "plantuml", "mmdc"]
    assert hint in capsys.readouterr().out


def test_check_figure_tools_all_present(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    assert workspace.check_figure_tools("macos") == []
    assert capsys.readouterr().out == ""


def test_check_figure_tools_installs_on_confirm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setattr(click, "confirm", lambda *_a, **_k: True)
    command = Mock()
    monkeypatch.setattr(workspace, "run_setup_command", command)
    still = workspace.check_figure_tools("macos", tmp_path)
    assert still == ["mmdc"]
    assert [c.args[0] for c in command.call_args_list] == [
        ["brew", "install", "--cask", "drawio"],
        ["brew", "install", "plantuml"],
    ]


@pytest.mark.parametrize("target", ["wsl", "linux"])
def test_check_figure_tools_apt_and_drawio_deb(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, target: str
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setattr(click, "confirm", lambda *_a, **_k: True)
    command = Mock()
    monkeypatch.setattr(workspace, "run_setup_command", command)
    monkeypatch.setattr(workspace, "install_drawio_deb", lambda _root: True)
    assert workspace.check_figure_tools(target, tmp_path) == ["mmdc"]
    assert command.call_args.args[0] == ["sudo", "apt", "install", "-y", "plantuml"]


def test_check_figure_tools_drawio_deb_falls_back_to_hint(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/bin/x" if name != "drawio" else None)
    monkeypatch.setattr(workspace, "install_drawio_deb", lambda _root: False)
    assert workspace.check_figure_tools("linux", tmp_path) == ["drawio"]
    assert "drawio-desktop/releases" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("system", "proc", "expected"),
    [
        ("Darwin", None, "macos"),
        ("Linux", "Linux version 5.15.153.1-microsoft-standard-WSL2", "wsl"),
        ("Linux", "Linux version 6.1.0 (debian)", "linux"),
        ("Linux", None, "linux"),
    ],
)
def test_detect_os(tmp_path: Path, system: str, proc: str | None, expected: str) -> None:
    version = tmp_path / "version"
    if proc is not None:
        version.write_text(proc)
    assert workspace.detect_os(system, version) == expected


def test_detect_os_rejects_windows(tmp_path: Path) -> None:
    with pytest.raises(click.ClickException, match="WSL"):
        workspace.detect_os("Windows", tmp_path / "version")


def test_setup_detects_os_and_allows_override(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / ".env").write_text("OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(workspace, "run_setup_command", Mock())
    monkeypatch.setattr(workspace, "check_figure_tools", lambda *_a: [])
    seen: list[str] = []
    monkeypatch.setattr(workspace, "setup_workspace", lambda _root, target: seen.append(target))
    monkeypatch.setattr(cli, "setup_workspace", workspace.setup_workspace)
    monkeypatch.setattr(cli, "detect_os", lambda: "linux")
    runner = CliRunner()
    auto = runner.invoke(cli.main, ["setup"])
    assert "Detected: linux (override with os=...)" in auto.output
    forced = runner.invoke(cli.main, ["setup", "--os", "wsl"])
    assert "Detected" not in forced.output
    assert seen == ["linux", "wsl"]
    assert runner.invoke(cli.main, ["setup", "--os", "windows"]).exit_code == 2


def test_profiles_cover_all_os() -> None:
    assert set(workspace.PROFILES) == {"macos", "wsl", "linux"}
    for profile in workspace.PROFILES.values():
        assert {"docker", "git", "uv"} <= set(profile.prerequisites)
        assert {"drawio", "plantuml", "mmdc"} <= set(profile.figure_hints)
    assert workspace.PROFILES["wsl"].wslpath and not workspace.PROFILES["linux"].wslpath


def test_linux_does_not_convert_windows_paths(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    command = Mock()
    monkeypatch.setattr(subprocess, "check_output", command)
    with pytest.raises(click.ClickException, match="absolute"):
        workspace.setup_path(r"C:\Users\name\論文", "linux")
    command.assert_not_called()


def test_missing_prerequisite_shows_os_hint(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None if name == "uv" else f"/bin/{name}")
    for target, hint in [("macos", "brew install uv"), ("wsl", "astral.sh/uv/install.sh")]:
        with pytest.raises(click.ClickException, match=hint):
            workspace.setup_workspace(repo, target)


def test_check_fonts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    fonts = tmp_path / "フォント"
    fonts.mkdir()
    (fonts / "TIMES.TTF").touch()
    assert workspace.check_fonts(fonts) == ["msmincho.ttc", "msgothic.ttc"]
    assert "msmincho.ttc, msgothic.ttc" in capsys.readouterr().out
    for name in ("msmincho.ttc", "msgothic.ttc"):
        (fonts / name).touch()
    assert workspace.check_fonts(fonts) == []


def test_wsl_font_default_is_suggested(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    windows_fonts = repo / "winfonts"
    windows_fonts.mkdir()
    profile = workspace.PROFILES["wsl"]
    monkeypatch.setitem(
        workspace.PROFILES, "wsl", dataclasses.replace(profile, font_default=str(windows_fonts))
    )
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(workspace, "run_setup_command", Mock())
    monkeypatch.setattr(workspace, "check_figure_tools", lambda *_a: [])
    papers, bib = repo / "p", repo / "b"
    papers.mkdir()
    bib.mkdir()
    answers = f"{papers}\n{bib}\n\nn\nn\nn\n"
    result = CliRunner().invoke(cli.main, ["setup", "--os", "wsl"], input=answers)
    assert result.exit_code == 0, result.output
    assert dotenv_values(repo / ".env")["FONTS_DIR"] == str(windows_fonts)
    assert "lacks times.ttf" in result.output


BASE = "https://github.com/jgraph/drawio-desktop/releases/download/v32.7.4/"
RELEASE: dict[str, object] = {
    "assets": [
        {
            "name": "drawio-amd64-32.7.4.deb",
            "browser_download_url": BASE + "drawio-amd64-32.7.4.deb",
        },
        {
            "name": "drawio-arm64-32.7.4.deb",
            "browser_download_url": BASE + "drawio-arm64-32.7.4.deb",
        },
        {
            "name": "drawio-x86_64-32.7.4.rpm",
            "browser_download_url": BASE + "drawio-x86_64-32.7.4.rpm",
        },
    ]
}


@pytest.mark.parametrize(
    ("machine", "url"),
    [
        (
            "x86_64",
            BASE + "drawio-amd64-32.7.4.deb",
        ),
        (
            "aarch64",
            BASE + "drawio-arm64-32.7.4.deb",
        ),
        ("riscv64", None),
    ],
)
def test_drawio_deb_url(machine: str, url: str | None) -> None:
    assert workspace.drawio_deb_url(RELEASE, machine) == url


def test_drawio_deb_url_rejects_non_https() -> None:
    release: dict[str, object] = {
        "assets": [{"name": "drawio-amd64-1.deb", "browser_download_url": "http://x"}]
    }
    assert workspace.drawio_deb_url(release, "x86_64") is None


def test_install_drawio_deb(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(workspace, "latest_drawio_release", lambda: RELEASE)
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(click, "confirm", lambda *_a, **_k: True)
    command = Mock()
    monkeypatch.setattr(workspace, "run_setup_command", command)
    assert workspace.install_drawio_deb(repo)
    commands = [c.args[0] for c in command.call_args_list]
    assert BASE + "drawio-amd64-32.7.4.deb" in commands[0]
    assert commands[1][:4] == ["sudo", "apt", "install", "-y"]


def test_install_drawio_deb_falls_back_on_network_error(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail() -> dict[str, object]:
        raise OSError("offline")

    monkeypatch.setattr(workspace, "latest_drawio_release", fail)
    command = Mock()
    monkeypatch.setattr(workspace, "run_setup_command", command)
    assert not workspace.install_drawio_deb(repo)
    command.assert_not_called()


def test_install_drawio_deb_skips_when_current(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    release: dict[str, object] = {"tag_name": "v32.7.4", "assets": RELEASE["assets"]}
    monkeypatch.setattr(workspace, "latest_drawio_release", lambda: release)
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(workspace, "installed_drawio_version", lambda: (32, 7, 4))
    command = Mock()
    monkeypatch.setattr(workspace, "run_setup_command", command)
    assert workspace.install_drawio_deb(tmp_path) is True
    command.assert_not_called()


def test_install_drawio_deb_installs_when_older(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    release: dict[str, object] = {"tag_name": "v32.7.4", "assets": RELEASE["assets"]}
    monkeypatch.setattr(workspace, "latest_drawio_release", lambda: release)
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(workspace, "installed_drawio_version", lambda: (27, 0, 1))
    monkeypatch.setattr(click, "confirm", lambda *_a, **_k: True)
    command = Mock()
    monkeypatch.setattr(workspace, "run_setup_command", command)
    assert workspace.install_drawio_deb(tmp_path) is True
    assert command.call_args_list[-1].args[0][:3] == ["sudo", "apt", "install"]


def test_drawio_deb_url_rejects_foreign_host() -> None:
    release: dict[str, object] = {
        "assets": [
            {
                "name": "drawio-amd64-1.0.0.deb",
                "browser_download_url": "https://example.com/drawio-amd64-1.0.0.deb",
            }
        ]
    }
    assert workspace.drawio_deb_url(release, "x86_64") is None


def test_check_figure_tools_twice_installs_once(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    present: set[str] = set()
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}" if name in present else None)
    monkeypatch.setattr(click, "confirm", lambda *_a, **_k: True)
    calls: list[list[str]] = []

    def fake_run(args: list[str], _root: Path) -> None:
        calls.append(args)
        present.add(args[-1])

    monkeypatch.setattr(workspace, "run_setup_command", fake_run)
    workspace.check_figure_tools("macos", tmp_path)
    first = len(calls)
    workspace.check_figure_tools("macos", tmp_path)
    assert first >= 1 and len(calls) == first
