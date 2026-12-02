#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["click", "python-dotenv"]
# ///
"""Host-side interactive setup (run by `task setup`; no drafter package needed)."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import click
from dotenv import dotenv_values, set_key

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class OsProfile:
    """Everything that differs per OS. Add or change OS-specific behaviour only here."""

    name: str
    wslpath: bool = False  # convert Windows paths with wslpath
    brew_task: bool = False  # install go-task with Homebrew (else the official script)
    font_default: str | None = None  # suggested FONTS_DIR when .env has none
    prerequisites: dict[str, str] = field(default_factory=dict)  # tool -> install hint
    figure_hints: dict[str, str] = field(default_factory=dict)
    figure_commands: dict[str, list[str]] = field(default_factory=dict)
    drawio_deb: bool = False  # fetch the draw.io .deb from GitHub releases


_UV_SCRIPT = "curl -LsSf https://astral.sh/uv/install.sh | sh"
_APT_FIGURES = {
    "drawio": "install the .deb from https://github.com/jgraph/drawio-desktop/releases",
    "plantuml": "sudo apt install plantuml",
    "mmdc": "npm install -g @mermaid-js/mermaid-cli",
}
_APT_PLANTUML = {"plantuml": ["sudo", "apt", "install", "-y", "plantuml"]}
PROFILES: dict[str, OsProfile] = {
    "macos": OsProfile(
        "macos",
        brew_task=True,
        prerequisites={
            "docker": "brew install --cask docker",
            "git": "brew install git",
            "uv": "brew install uv",
            "brew": "install Homebrew from https://brew.sh/",
        },
        figure_hints={
            "drawio": "brew install --cask drawio",
            "plantuml": "brew install plantuml",
            "mmdc": "npm install -g @mermaid-js/mermaid-cli",
        },
        figure_commands={
            "drawio": ["brew", "install", "--cask", "drawio"],
            "plantuml": ["brew", "install", "plantuml"],
        },
    ),
    "wsl": OsProfile(
        "wsl",
        wslpath=True,
        font_default="/mnt/c/Windows/Fonts",
        prerequisites={
            "docker": "install Docker Desktop and enable its WSL integration",
            "git": "sudo apt install git",
            "uv": _UV_SCRIPT,
        },
        figure_hints={**_APT_FIGURES, "drawio": _APT_FIGURES["drawio"] + " (needs WSLg)"},
        figure_commands=_APT_PLANTUML,
        drawio_deb=True,
    ),
    "linux": OsProfile(
        "linux",
        prerequisites={
            "docker": "see https://docs.docker.com/engine/install/ (and Compose v2)",
            "git": "sudo apt install git",
            "uv": _UV_SCRIPT,
        },
        figure_hints=_APT_FIGURES,
        figure_commands=_APT_PLANTUML,
        drawio_deb=True,
    ),
}
# Fonts that paper skeletons and typical main.tex files load via Path=/usr/share/fonts/ms-fonts/.
REQUIRED_FONTS = ("times.ttf", "msmincho.ttc", "msgothic.ttc")


def detect_os(system: str | None = None, proc_version: Path = Path("/proc/version")) -> str:
    """Return macos, wsl or linux for the running host."""
    system = system or platform.system()
    if system == "Darwin":
        return "macos"
    if system == "Linux":
        try:
            text = proc_version.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            text = ""
        return "wsl" if "microsoft" in text.casefold() else "linux"
    raise click.ClickException(
        f"Unsupported OS: {system}. On Windows, run drafter inside WSL (Windows native is not "
        "supported because the toolchain needs a POSIX shell and Docker Compose bind mounts)."
    )


def run_setup_command(args: list[str], root: Path) -> None:
    try:
        subprocess.run(args, cwd=root, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise click.ClickException(str(exc)) from exc


def setup_path(value: str, target_os: str) -> Path:
    if PROFILES[target_os].wslpath and (
        re.match(r"^[A-Za-z]:[\\/]", value) or value.startswith("\\\\")
    ):
        try:
            value = subprocess.check_output(["wslpath", "-u", value], text=True).strip()
        except (OSError, subprocess.CalledProcessError) as exc:
            raise click.ClickException(f"Cannot convert Windows path with wslpath: {exc}") from exc
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise click.ClickException("Enter an absolute path.")
    if not path.exists():
        click.confirm(f"Create directory {path}?", abort=True)
        path.mkdir(parents=True)
    if not path.is_dir():
        raise click.ClickException(f"Not a directory: {path}")
    return path.resolve()


def missing_fonts(fonts_dir: Path) -> list[str]:
    """Return the required font files that FONTS_DIR lacks."""
    present = (
        {entry.name.casefold() for entry in fonts_dir.iterdir()} if fonts_dir.is_dir() else set()
    )
    return [name for name in REQUIRED_FONTS if name.casefold() not in present]


def check_fonts(fonts_dir: Path) -> list[str]:
    """Warn about required font files missing from FONTS_DIR; return their names."""
    missing = missing_fonts(fonts_dir)
    if missing:
        click.echo(f"Warning: {fonts_dir} lacks {', '.join(missing)} (PDF builds will fail).")
    return missing


DRAWIO_RELEASE_PREFIX = "https://github.com/jgraph/drawio-desktop/releases/download/"


def drawio_deb_url(release: dict[str, object], machine: str) -> str | None:
    """Pick the .deb asset matching the CPU architecture from a GitHub release payload."""
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(machine)
    assets = release.get("assets")
    if arch is None or not isinstance(assets, list):
        return None
    for asset in assets:
        name = str(asset.get("name", "")) if isinstance(asset, dict) else ""
        if name.startswith(f"drawio-{arch}-") and name.endswith(".deb"):
            url = asset.get("browser_download_url")
            if isinstance(url, str) and url.startswith(DRAWIO_RELEASE_PREFIX):
                return url
            return None
    return None


def latest_drawio_release() -> dict[str, object]:
    request = urllib.request.Request(
        "https://api.github.com/repos/jgraph/drawio-desktop/releases/latest",
        headers={"Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        payload = json.load(response)
    return payload if isinstance(payload, dict) else {}


def install_drawio_deb(root: Path) -> bool:
    """Download and install the latest draw.io .deb. Return False to fall back to hints.

    Only called when drawio is missing; re-running setup skips it via shutil.which.
    """
    try:
        url = drawio_deb_url(latest_drawio_release(), platform.machine())
    except (OSError, ValueError):
        url = None
    if url is None:
        click.echo("Could not find a draw.io .deb for this machine.")
        return False
    if not click.confirm(f"Install draw.io from {url} with apt?"):
        return False
    with tempfile.TemporaryDirectory(prefix="drafter-drawio-") as temporary:
        package = Path(temporary) / "drawio.deb"
        run_setup_command(["curl", "--proto", "=https", "-fLsS", url, "-o", str(package)], root)
        run_setup_command(["sudo", "apt", "install", "-y", str(package)], root)
    return True


def check_figure_tools(target_os: str, root: Path | None = None) -> list[str]:
    """Offer to install missing optional figure tools; return those still missing."""
    profile = PROFILES[target_os]
    missing = [tool for tool in ("drawio", "plantuml", "mmdc") if shutil.which(tool) is None]
    still_missing = []
    for tool in missing:
        command = profile.figure_commands.get(tool)
        installed = False
        hint = profile.figure_hints[tool]
        try:
            if root is not None and tool == "drawio" and profile.drawio_deb:
                installed = install_drawio_deb(root)
            elif (
                command
                and root is not None
                and click.confirm(f"Install {tool} with `{' '.join(command)}`?")
            ):
                run_setup_command(command, root)
                installed = True
        except click.ClickException as exc:
            click.echo(f"Optional: {tool} install failed: {exc.message}. Install: {hint}")
            still_missing.append(tool)
            continue
        if not installed:
            click.echo(f"Optional: {tool} not found. Install: {hint}")
            still_missing.append(tool)
    if shutil.which("plantuml") and shutil.which("java") is None:
        click.echo("Optional: java not found (required by plantuml).")
    return still_missing


def install_task(profile: OsProfile, root: Path) -> None:
    if profile.brew_task:
        if shutil.which("brew") is None:
            raise click.ClickException(f"Install Homebrew first: {profile.prerequisites['brew']}")
        click.confirm("Install go-task with brew install go-task?", abort=True)
        run_setup_command(["brew", "install", "go-task"], root)
        return
    click.confirm("Install go-task using https://taskfile.dev/install.sh?", abort=True)
    if shutil.which("curl") is None:
        raise click.ClickException("Install curl first.")
    with tempfile.TemporaryDirectory(prefix="drafter-task-") as temporary:
        installer = Path(temporary) / "install.sh"
        run_setup_command(
            [
                "curl",
                "--proto",
                "=https",
                "--tlsv1.2",
                "-LsSf",
                "https://taskfile.dev/install.sh",
                "-o",
                str(installer),
            ],
            root,
        )
        target = Path.home() / ".local/bin"
        target.mkdir(parents=True, exist_ok=True)
        run_setup_command(["sh", str(installer), "-d", "-b", str(target)], root)
        os.environ["PATH"] = str(target) + os.pathsep + os.environ.get("PATH", "")


def setup_workspace(root: Path, target_os: str) -> None:
    profile = PROFILES[target_os]
    for tool in ("docker", "git", "uv"):
        if shutil.which(tool) is None:
            raise click.ClickException(f"Install {tool} first: {profile.prerequisites[tool]}")
    run_setup_command(["docker", "compose", "version"], root)
    run_setup_command(["docker", "info"], root)
    if shutil.which("task") is None:
        install_task(profile, root)
    if shutil.which("prek") is None:
        if not click.confirm(
            "prek is required for host development setup. Install it with uv tool install prek?",
            default=False,
        ):
            raise click.ClickException("prek is required for host development setup.")
        run_setup_command(["uv", "tool", "install", "prek"], root)
        tool_dir = subprocess.check_output(["uv", "tool", "dir", "--bin"], text=True).strip()
        os.environ["PATH"] = tool_dir + os.pathsep + os.environ.get("PATH", "")
    env_file = root / ".env"
    existing = env_file.exists()
    configure = not existing or click.confirm("Update the paths in existing .env?", default=False)
    defaults = dotenv_values(env_file, interpolate=False) if existing else {}
    if not configure:
        click.echo("Keeping existing .env.")
        fonts = defaults.get("FONTS_DIR")
        if fonts:
            check_fonts(Path(fonts))
        # Docker would create a missing bind-mount source as root on native Linux.
        figures = Path(defaults.get("FIGURES_DIR") or root / "figures").expanduser()
        if figures.is_absolute() and not figures.exists():
            figures.mkdir(parents=True)
            click.echo(f"Created: {figures}")
    else:
        if profile.wslpath:
            click.echo(
                r"Windows paths such as C:\Users\name\papers are accepted (converted by wslpath)."
            )
        values: dict[str, str] = {}
        for key in ("PAPERS_DIR", "BIB_DIR", "FONTS_DIR", "FIGURES_DIR"):
            suggestion = defaults.get(key)
            if not suggestion and key == "FONTS_DIR" and profile.font_default:
                suggestion = profile.font_default if Path(profile.font_default).is_dir() else None
            if not suggestion and key == "FIGURES_DIR":
                suggestion = str(root / "figures")
            value = click.prompt(key, default=suggestion or None, type=str)
            values[key] = str(setup_path(value, target_os))
        check_fonts(Path(values["FONTS_DIR"]))
        if not existing:
            with env_file.open("x", encoding="utf-8"):
                pass
        for key, value in values.items():
            set_key(env_file, key, value, quote_mode="always")
        os.environ.update(values)
    if click.confirm("Run uv sync --locked?", default=False):
        run_setup_command(["uv", "sync", "--locked"], root)
    if click.confirm("Install Git hooks with prek install?", default=False):
        run_setup_command(["prek", "install"], root)
    if click.confirm("Build the Docker image now (task docker:build)?", default=False):
        run_setup_command(["task", "docker:build"], root)
    click.echo("Generating Word and PowerPoint templates (task compile:templates).")
    run_setup_command(["task", "compile:templates"], root)
    check_figure_tools(target_os, root)
    click.echo("Setup steps finished. Run task help for commands.")


NEEDS = {
    "papers": "PAPERS_DIR",
    "bib": "BIB_DIR",
    "fonts": "FONTS_DIR",
    "figures": "FIGURES_DIR",
}


def check_workspace(
    root: Path, needs: list[str], environ: Mapping[str, str] | None = None
) -> list[str]:
    """Return what is missing for the requested items. Read-only: never writes or creates.

    Values resolve like Docker Compose: the environment first, then `.env`.
    """
    environ = os.environ if environ is None else environ
    env_file = root / ".env"
    file_values = dotenv_values(env_file, interpolate=False) if env_file.is_file() else {}
    problems: list[str] = []
    unresolved = False
    for need in needs:
        key = NEEDS[need]
        value = environ.get(key) or file_values.get(key) or ""
        if not value and need == "figures":
            value = str(root / "figures")  # same default as generate.py and docker-compose.yml
        if not value:
            unresolved = True
            problems.append(f"{key} is not set")
            continue
        path = Path(value).expanduser()
        if not path.is_absolute():
            problems.append(f"{key} must be an absolute path: {value}")
        elif not path.is_dir():
            problems.append(f"{key} does not exist: {path}")
        elif need == "fonts" and (lacking := missing_fonts(path)):
            problems.append(f"{key} lacks {', '.join(lacking)}: {path}")
    if unresolved and not env_file.is_file():
        problems.insert(0, f".env not found: {env_file}")
    return problems


def setup_command(root: Path) -> str:
    """How to run setup: `task setup`, or the script itself when go-task is not installed."""
    if shutil.which("task"):
        return "task setup"
    return f"uv run --script {root / 'tools/go-task/setup/setup.py'}"


@click.group(invoke_without_command=True)
@click.option(
    "--os",
    "target_os",
    type=click.Choice(sorted(PROFILES)),
    help="Target OS. Detected from the host when omitted.",
)
@click.pass_context
def main(ctx: click.Context, target_os: str | None) -> None:
    """Set up the workspace (default) or verify it with `check`."""
    if ctx.invoked_subcommand is not None:
        return
    if target_os is None:
        target_os = detect_os()
        click.echo(f"Detected: {target_os} (override with os=...)")
    setup_workspace(ROOT, target_os)


@main.command()
@click.option(
    "--need",
    default=",".join(NEEDS),
    show_default=True,
    help="Comma-separated items to require: papers, bib, fonts, figures.",
)
def check(need: str) -> None:
    """Verify the setup without prompting, installing or writing. Exit 1 when incomplete."""
    needs = [item.strip() for item in need.split(",") if item.strip()]
    unknown = [item for item in needs if item not in NEEDS]
    if unknown:
        raise click.UsageError(f"Unknown item(s): {', '.join(unknown)}. Choose from {list(NEEDS)}.")
    problems = check_workspace(ROOT, needs)
    if problems:
        click.echo("Setup is incomplete:", err=True)
        for problem in problems:
            click.echo(f"  - {problem}", err=True)
        click.echo(f"Run: {setup_command(ROOT)}", err=True)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
