"""Setup script (tools/go-task/setup/setup.py): OS detection, prerequisites, figure tools."""

import dataclasses
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import click
import pytest
from click.testing import CliRunner
from dotenv import dotenv_values

SCRIPT = Path(__file__).resolve().parents[2] / "tools/go-task/setup/setup.py"
_spec = importlib.util.spec_from_file_location("drafter_setup_script", SCRIPT)
assert _spec is not None and _spec.loader is not None
setup_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = setup_mod
_spec.loader.exec_module(setup_mod)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(setup_mod, "ROOT", tmp_path)
    return tmp_path


def test_script_root_is_repository_root() -> None:
    assert (Path(SCRIPT).parents[3] / "Taskfile.yml").is_file()


@pytest.mark.parametrize("target", ["macos", "wsl"])
def test_setup_preserves_env(repo: Path, monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    (repo / ".env").write_text("OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    command = Mock()
    monkeypatch.setattr(setup_mod, "run_setup_command", command)
    monkeypatch.setattr(setup_mod, "check_figure_tools", lambda *_a: [])
    result = CliRunner().invoke(setup_mod.main, ["--os", target], input="n\nn\nn\nn\n")
    assert result.exit_code == 0, result.output
    assert (repo / ".env").read_text() == "OTHER=value\n"
    assert command.call_count == 3
    assert command.call_args.args == (["task", "compile:templates"], repo)


@pytest.mark.parametrize("build", [False, True])
def test_setup_generates_templates_after_optional_build(
    repo: Path, monkeypatch: pytest.MonkeyPatch, build: bool
) -> None:
    (repo / ".env").write_text("OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    command = Mock()
    monkeypatch.setattr(setup_mod, "run_setup_command", command)
    monkeypatch.setattr(setup_mod, "check_figure_tools", lambda *_a: [])
    answers = "n\nn\nn\n" + ("y\n" if build else "n\n")
    result = CliRunner().invoke(setup_mod.main, ["--os", "macos"], input=answers)
    assert result.exit_code == 0, result.output
    commands = [call.args[0] for call in command.call_args_list]
    assert commands[-1] == ["task", "compile:templates"]
    assert (["task", "docker:build"] in commands) is build


def test_setup_does_not_report_success_when_template_generation_fails(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (repo / ".env").write_text("OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")

    def command(args: list[str], root: Path) -> None:
        if args == ["task", "compile:templates"]:
            raise click.ClickException("Template generation failed")

    monkeypatch.setattr(setup_mod, "run_setup_command", command)
    result = CliRunner().invoke(setup_mod.main, ["--os", "macos"], input="n\nn\nn\nn\n")
    assert result.exit_code == 1
    assert "Template generation failed" in result.output
    assert "Setup steps finished" not in result.output


def test_setup_updates_paths(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / ".env").write_text("OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(setup_mod, "run_setup_command", Mock())
    paths = [repo / "日本語の 論文", repo / "文献", repo / "fonts", repo / "図 置き場"]
    for path in paths:
        path.mkdir()
    answers = "y\n" + "\n".join(str(path) for path in paths) + "\nn\nn\nn\n"
    result = CliRunner().invoke(setup_mod.main, ["--os", "macos"], input=answers)
    assert result.exit_code == 0, result.output
    values = dotenv_values(repo / ".env")
    assert values["OTHER"] == "value" and values["PAPERS_DIR"] == str(paths[0])
    assert values["FIGURES_DIR"] == str(paths[3])


def test_figures_dir_defaults_to_existing_value_then_repo(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = repo / "既存の 図"
    kept.mkdir()
    (repo / ".env").write_text(f'FIGURES_DIR="{kept}"\n')
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(setup_mod, "run_setup_command", Mock())
    monkeypatch.setattr(setup_mod, "check_figure_tools", lambda *_a: [])
    dirs = [repo / "p", repo / "b", repo / "f"]
    for path in dirs:
        path.mkdir()
    answers = "y\n" + "\n".join(str(path) for path in dirs) + "\n\nn\nn\nn\n"
    result = CliRunner().invoke(setup_mod.main, ["--os", "macos"], input=answers)
    assert result.exit_code == 0, result.output
    assert dotenv_values(repo / ".env")["FIGURES_DIR"] == str(kept)


def test_figures_dir_default_is_repo_figures(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(setup_mod, "run_setup_command", Mock())
    monkeypatch.setattr(setup_mod, "check_figure_tools", lambda *_a: [])
    dirs = [repo / "p", repo / "b", repo / "f", repo / "figures"]
    for path in dirs:
        path.mkdir()
    answers = "\n".join(str(path) for path in dirs[:3]) + "\n\nn\nn\nn\n"
    result = CliRunner().invoke(setup_mod.main, ["--os", "macos"], input=answers)
    assert result.exit_code == 0, result.output
    assert dotenv_values(repo / ".env")["FIGURES_DIR"] == str(repo / "figures")


def test_windows_path_conversion(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = repo / "Windowsからの 論文"
    target.mkdir()
    command = Mock(return_value=f"{target}\n")
    monkeypatch.setattr(subprocess, "check_output", command)
    assert setup_mod.setup_path(r"C:\Users\name\論文", "wsl") == target
    command.assert_called_once_with(["wslpath", "-u", r"C:\Users\name\論文"], text=True)


@pytest.mark.parametrize("target", ["macos", "wsl"])
def test_setup_install_method(repo: Path, monkeypatch: pytest.MonkeyPatch, target: str) -> None:
    (repo / ".env").write_text("OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: None if name == "task" else f"/bin/{name}")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: repo / "home"))
    monkeypatch.setenv("PATH", os.environ["PATH"])
    command = Mock()
    monkeypatch.setattr(setup_mod, "run_setup_command", command)
    result = CliRunner().invoke(setup_mod.main, ["--os", target], input="y\nn\nn\nn\nn\n")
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
    assert setup_mod.check_figure_tools(target) == ["drawio", "plantuml", "mmdc"]
    assert hint in capsys.readouterr().out


def test_check_figure_tools_all_present(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    assert setup_mod.check_figure_tools("macos") == []
    assert capsys.readouterr().out == ""


def test_check_figure_tools_installs_on_confirm(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setattr(click, "confirm", lambda *_a, **_k: True)
    command = Mock()
    monkeypatch.setattr(setup_mod, "run_setup_command", command)
    still = setup_mod.check_figure_tools("macos", tmp_path)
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
    monkeypatch.setattr(setup_mod, "run_setup_command", command)
    monkeypatch.setattr(setup_mod, "install_drawio_deb", lambda _root: True)
    assert setup_mod.check_figure_tools(target, tmp_path) == ["mmdc"]
    assert command.call_args.args[0] == ["sudo", "apt", "install", "-y", "plantuml"]


def test_check_figure_tools_drawio_deb_falls_back_to_hint(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/bin/x" if name != "drawio" else None)
    monkeypatch.setattr(setup_mod, "install_drawio_deb", lambda _root: False)
    assert setup_mod.check_figure_tools("linux", tmp_path) == ["drawio"]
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
    assert setup_mod.detect_os(system, version) == expected


def test_detect_os_rejects_windows(tmp_path: Path) -> None:
    with pytest.raises(click.ClickException, match="WSL"):
        setup_mod.detect_os("Windows", tmp_path / "version")


def test_setup_detects_os_and_allows_override(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / ".env").write_text("OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(setup_mod, "run_setup_command", Mock())
    monkeypatch.setattr(setup_mod, "check_figure_tools", lambda *_a: [])
    seen: list[str] = []
    monkeypatch.setattr(setup_mod, "setup_workspace", lambda root, target: seen.append(target))
    monkeypatch.setattr(setup_mod, "detect_os", lambda: "linux")
    runner = CliRunner()
    auto = runner.invoke(setup_mod.main, [])
    assert "Detected: linux (override with os=...)" in auto.output
    forced = runner.invoke(setup_mod.main, ["--os", "wsl"])
    assert "Detected" not in forced.output
    assert seen == ["linux", "wsl"]
    assert runner.invoke(setup_mod.main, ["--os", "windows"]).exit_code == 2


def test_profiles_cover_all_os() -> None:
    assert set(setup_mod.PROFILES) == {"macos", "wsl", "linux"}
    for profile in setup_mod.PROFILES.values():
        assert {"docker", "git", "uv"} <= set(profile.prerequisites)
        assert {"drawio", "plantuml", "mmdc"} <= set(profile.figure_hints)
    assert setup_mod.PROFILES["wsl"].wslpath and not setup_mod.PROFILES["linux"].wslpath


def test_linux_does_not_convert_windows_paths(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    command = Mock()
    monkeypatch.setattr(subprocess, "check_output", command)
    with pytest.raises(click.ClickException, match="absolute"):
        setup_mod.setup_path(r"C:\Users\name\論文", "linux")
    command.assert_not_called()


def test_missing_prerequisite_shows_os_hint(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None if name == "uv" else f"/bin/{name}")
    for target, hint in [("macos", "brew install uv"), ("wsl", "astral.sh/uv/install.sh")]:
        with pytest.raises(click.ClickException, match=hint):
            setup_mod.setup_workspace(repo, target)


def test_check_fonts(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    fonts = tmp_path / "フォント"
    fonts.mkdir()
    (fonts / "TIMES.TTF").touch()
    assert setup_mod.check_fonts(fonts) == ["msmincho.ttc", "msgothic.ttc"]
    assert "msmincho.ttc, msgothic.ttc" in capsys.readouterr().out
    for name in ("msmincho.ttc", "msgothic.ttc"):
        (fonts / name).touch()
    assert setup_mod.check_fonts(fonts) == []


def test_wsl_font_default_is_suggested(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    windows_fonts = repo / "winfonts"
    windows_fonts.mkdir()
    profile = setup_mod.PROFILES["wsl"]
    monkeypatch.setitem(
        setup_mod.PROFILES, "wsl", dataclasses.replace(profile, font_default=str(windows_fonts))
    )
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(setup_mod, "run_setup_command", Mock())
    monkeypatch.setattr(setup_mod, "check_figure_tools", lambda *_a: [])
    papers, bib = repo / "p", repo / "b"
    papers.mkdir()
    bib.mkdir()
    figures = repo / "figs"
    figures.mkdir()
    answers = f"{papers}\n{bib}\n\n{figures}\nn\nn\nn\n"
    result = CliRunner().invoke(setup_mod.main, ["--os", "wsl"], input=answers)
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
    assert setup_mod.drawio_deb_url(RELEASE, machine) == url


def test_drawio_deb_url_rejects_non_https() -> None:
    release: dict[str, object] = {
        "assets": [{"name": "drawio-amd64-1.deb", "browser_download_url": "http://x"}]
    }
    assert setup_mod.drawio_deb_url(release, "x86_64") is None


def test_install_drawio_deb(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(setup_mod, "latest_drawio_release", lambda: RELEASE)
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(click, "confirm", lambda *_a, **_k: True)
    command = Mock()
    monkeypatch.setattr(setup_mod, "run_setup_command", command)
    assert setup_mod.install_drawio_deb(repo)
    commands = [c.args[0] for c in command.call_args_list]
    assert BASE + "drawio-amd64-32.7.4.deb" in commands[0]
    assert commands[1][:4] == ["sudo", "apt", "install", "-y"]


def test_install_drawio_deb_falls_back_on_network_error(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail() -> dict[str, object]:
        raise OSError("offline")

    monkeypatch.setattr(setup_mod, "latest_drawio_release", fail)
    command = Mock()
    monkeypatch.setattr(setup_mod, "run_setup_command", command)
    assert not setup_mod.install_drawio_deb(repo)
    command.assert_not_called()


def test_drawio_deb_url_rejects_foreign_host() -> None:
    release: dict[str, object] = {
        "assets": [
            {
                "name": "drawio-amd64-1.0.0.deb",
                "browser_download_url": "https://example.com/drawio-amd64-1.0.0.deb",
            }
        ]
    }
    assert setup_mod.drawio_deb_url(release, "x86_64") is None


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

    monkeypatch.setattr(setup_mod, "run_setup_command", fake_run)
    setup_mod.check_figure_tools("macos", tmp_path)
    first = len(calls)
    setup_mod.check_figure_tools("macos", tmp_path)
    assert first >= 1 and len(calls) == first


def test_check_figure_tools_install_failure_is_not_fatal(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    monkeypatch.setattr(click, "confirm", lambda *_a, **_k: True)

    def fail(_args: list[str], _root: Path) -> None:
        raise click.ClickException("brew exploded")

    monkeypatch.setattr(setup_mod, "run_setup_command", fail)
    still = setup_mod.check_figure_tools("macos", tmp_path)
    assert still == ["drawio", "plantuml", "mmdc"]
    out = capsys.readouterr().out
    assert (
        "Optional: drawio install failed: brew exploded. Install: brew install --cask drawio" in out
    )
    assert "Optional: plantuml install failed: brew exploded." in out


def test_prerequisite_failure_still_stops_setup(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None if name == "docker" else f"/bin/{name}")
    result = CliRunner().invoke(setup_mod.main, ["--os", "macos"])
    assert result.exit_code == 1
    assert "Install docker first" in result.output


def test_missing_prek_prompt_says_it_is_required(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None if name == "prek" else f"/bin/{name}")
    monkeypatch.setattr(setup_mod, "run_setup_command", Mock())
    result = CliRunner().invoke(setup_mod.main, ["--os", "macos"], input="n\n")
    assert result.exit_code == 1
    assert "prek is required for host development setup. Install it with" in result.output


@pytest.mark.parametrize("configured", [False, True])
def test_setup_creates_missing_figures_dir_when_keeping_env(
    repo: Path, monkeypatch: pytest.MonkeyPatch, configured: bool
) -> None:
    target = repo / "外 図" if configured else repo / "figures"
    (repo / ".env").write_text(f'FIGURES_DIR="{target}"\n' if configured else "OTHER=value\n")
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(setup_mod, "run_setup_command", Mock())
    monkeypatch.setattr(setup_mod, "check_figure_tools", lambda *_a: [])
    result = CliRunner().invoke(setup_mod.main, ["--os", "macos"], input="n\nn\nn\nn\n")
    assert result.exit_code == 0, result.output
    assert target.is_dir()
    assert f"Created: {target}" in result.output


FONT_FILES = ("times.ttf", "msmincho.ttc", "msgothic.ttc")


def ready_workspace(root: Path) -> dict[str, str]:
    """Create the four directories and fonts; return an environment that points at them."""
    dirs = {
        key: root / name
        for key, name in [
            ("PAPERS_DIR", "papers"),
            ("BIB_DIR", "bib"),
            ("FONTS_DIR", "fonts"),
            ("FIGURES_DIR", "図 面"),
        ]
    }
    for directory in dirs.values():
        directory.mkdir()
    for name in FONT_FILES:
        (dirs["FONTS_DIR"] / name).write_text("")
    return {key: str(value) for key, value in dirs.items()}


def test_check_passes_when_everything_is_ready(tmp_path: Path) -> None:
    env = ready_workspace(tmp_path)
    all_items = ["papers", "bib", "fonts", "figures"]
    assert setup_mod.check_workspace(tmp_path, all_items, env) == []


def test_check_reads_dotenv_and_environment_wins(tmp_path: Path) -> None:
    env = ready_workspace(tmp_path)
    (tmp_path / ".env").write_text("".join(f'{k}="{v}"\n' for k, v in env.items()))
    assert setup_mod.check_workspace(tmp_path, ["papers", "fonts"], {}) == []
    problems = setup_mod.check_workspace(tmp_path, ["papers"], {"PAPERS_DIR": "/nonexistent"})
    assert problems == ["PAPERS_DIR does not exist: /nonexistent"]


def test_check_reports_missing_env_file_and_keys(tmp_path: Path) -> None:
    problems = setup_mod.check_workspace(tmp_path, ["papers", "bib"], {})
    assert problems[0] == f".env not found: {tmp_path / '.env'}"
    assert "PAPERS_DIR is not set" in problems and "BIB_DIR is not set" in problems


def test_check_does_not_blame_env_file_when_environment_has_the_keys(tmp_path: Path) -> None:
    env = ready_workspace(tmp_path)
    assert setup_mod.check_workspace(tmp_path, ["papers"], env) == []


def test_check_reports_relative_and_missing_directories(tmp_path: Path) -> None:
    env = ready_workspace(tmp_path)
    env["BIB_DIR"] = "relative/bib"
    env["PAPERS_DIR"] = str(tmp_path / "gone")
    problems = setup_mod.check_workspace(tmp_path, ["papers", "bib"], env)
    assert f"PAPERS_DIR does not exist: {tmp_path / 'gone'}" in problems
    assert "BIB_DIR must be an absolute path: relative/bib" in problems


def test_check_reports_missing_fonts(tmp_path: Path) -> None:
    env = ready_workspace(tmp_path)
    (Path(env["FONTS_DIR"]) / "msgothic.ttc").unlink()
    problems = setup_mod.check_workspace(tmp_path, ["fonts"], env)
    assert problems == [f"FONTS_DIR lacks msgothic.ttc: {env['FONTS_DIR']}"]


def test_check_figures_default_is_the_repo_figures_dir_and_is_not_created(
    tmp_path: Path,
) -> None:
    problems = setup_mod.check_workspace(tmp_path, ["figures"], {})
    assert problems == [f"FIGURES_DIR does not exist: {tmp_path / 'figures'}"]
    assert not (tmp_path / "figures").exists()  # the check is read-only
    (tmp_path / "figures").mkdir()
    assert setup_mod.check_workspace(tmp_path, ["figures"], {}) == []


def test_check_only_requires_the_requested_items(tmp_path: Path) -> None:
    env = ready_workspace(tmp_path)
    env.pop("FONTS_DIR")
    assert setup_mod.check_workspace(tmp_path, ["papers", "figures"], env) == []


def run_check(
    repo: Path, monkeypatch: pytest.MonkeyPatch, env: dict[str, str], *args: str
) -> "click.testing.Result":
    for key in ("PAPERS_DIR", "BIB_DIR", "FONTS_DIR", "FIGURES_DIR"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return CliRunner().invoke(setup_mod.main, ["check", *args])


def test_check_command_succeeds_silently(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result = run_check(repo, monkeypatch, ready_workspace(repo))
    assert result.exit_code == 0, result.output
    assert result.output == ""


def test_check_command_fails_with_guidance(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: "/bin/task" if name == "task" else None)
    result = run_check(repo, monkeypatch, {}, "--need", "papers")
    assert result.exit_code == 1
    assert "Setup is incomplete:" in result.output
    assert "  - PAPERS_DIR is not set" in result.output
    assert "Run: task setup" in result.output


def test_check_command_suggests_the_script_when_task_is_missing(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    result = run_check(repo, monkeypatch, {}, "--need", "papers")
    assert result.exit_code == 1
    assert f"Run: uv run --script {repo / 'tools/go-task/setup/setup.py'}" in result.output


def test_check_command_rejects_unknown_items(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    result = run_check(repo, monkeypatch, {}, "--need", "papers,bogus")
    assert result.exit_code == 2
    assert "Unknown item(s): bogus" in result.output


def test_check_command_never_prompts_or_writes(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    prompts = Mock()
    monkeypatch.setattr(click, "prompt", prompts)
    monkeypatch.setattr(click, "confirm", prompts)
    command = Mock()
    monkeypatch.setattr(setup_mod, "run_setup_command", command)
    run_check(repo, monkeypatch, {})
    prompts.assert_not_called()
    command.assert_not_called()
    assert not (repo / ".env").exists()
