#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["click", "python-dotenv"]
# ///
"""Host-side figure generation (run by `task generate:fig*`; no drafter package needed)."""

from __future__ import annotations

import base64
import os
import re
import struct
import subprocess
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from urllib.parse import unquote

import click
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
MISSING_TOOLS = {
    "plantuml": "plantuml not found. Install PlantUML (see docs/operations/figures.md).",
    "mmdc": "mmdc not found. Install Mermaid CLI (see docs/operations/figures.md).",
    "drawio": "drawio not found. Install draw.io Desktop (see docs/operations/figures.md).",
}


def missing_tool_error(exc: OSError, tool: str) -> click.ClickException:
    if isinstance(exc, FileNotFoundError) and tool in MISSING_TOOLS:
        return click.ClickException(MISSING_TOOLS[tool])
    return click.ClickException(str(exc))


def is_inside(path: Path, parent: Path) -> bool:
    """is_relative_to that ignores Unicode normalization (macOS cwd is NFD, Task paths NFC)."""

    def nfc(value: Path) -> Path:
        return Path(unicodedata.normalize("NFC", str(value)))

    return nfc(path).is_relative_to(nfc(parent))


def output_path(source: Path, name: str, figures: Path) -> Path:
    output = (source.parent / name).resolve()
    if not is_inside(output, figures) or output.suffix.lower() not in {".svg", ".png", ".pdf"}:
        raise click.ClickException(f"output must be an SVG, PNG or PDF path under {figures}.")
    output.parent.mkdir(parents=True, exist_ok=True)
    return output


DRAWIO_PNG_SCALE = 3
DRAWIO_PNG_DPI = 72 * DRAWIO_PNG_SCALE  # one draw.io unit prints as 1 pt at 100%
DEFAULT_MAX_SIZE = {"FIGURE_MAX_WIDTH": 438.0, "FIGURE_MAX_HEIGHT": 600.0}  # pt, jlreq A4 text area


def png_chunks(data: bytes) -> list[tuple[bytes, bytes]]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise click.ClickException("Not a PNG file.")
    chunks, index = [], 8
    while index < len(data):
        (length,) = struct.unpack(">I", data[index : index + 4])
        chunks.append((data[index + 4 : index + 8], data[index + 8 : index + 8 + length]))
        index += 12 + length
    return chunks


def set_png_dpi(path: Path, dpi: int) -> tuple[int, int]:
    """Write a pHYs chunk so the PNG has a print size; return its pixel size."""
    chunks = [(kind, body) for kind, body in png_chunks(path.read_bytes()) if kind != b"pHYs"]
    width, height = struct.unpack(">II", chunks[0][1][:8])
    per_metre = round(dpi / 0.0254)
    chunks.insert(1, (b"pHYs", struct.pack(">IIB", per_metre, per_metre, 1)))
    output = b"\x89PNG\r\n\x1a\n" + b"".join(
        struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
        for kind, body in chunks
    )
    path.write_bytes(output)
    return width, height


def max_print_size() -> tuple[float, float]:
    values = []
    for key, default in DEFAULT_MAX_SIZE.items():
        raw = os.environ.get(key, "").strip()
        try:
            values.append(float(raw) if raw else default)
        except ValueError as exc:
            raise click.ClickException(f"{key} must be a number in pt.") from exc
    return values[0], values[1]


def finish_drawio_png(path: Path) -> None:
    width, height = set_png_dpi(path, DRAWIO_PNG_DPI)
    size = (width * 72 / DRAWIO_PNG_DPI, height * 72 / DRAWIO_PNG_DPI)
    limit = max_print_size()
    if size[0] > limit[0] or size[1] > limit[1]:
        click.echo(
            f"Warning: {path.name} is {size[0]:.0f} x {size[1]:.0f} pt at 100%, "
            f"larger than {limit[0]:.0f} x {limit[1]:.0f} pt "
            "(FIGURE_MAX_WIDTH / FIGURE_MAX_HEIGHT).",
            err=True,
        )


def drawio_page_base() -> int:
    """draw.io numbers --page-index from 1 since v27.0.2 (0-based before)."""
    try:
        result = subprocess.run(
            ["drawio", "--version"], capture_output=True, text=True, check=False
        )
    except FileNotFoundError as exc:
        raise missing_tool_error(exc, "drawio") from exc
    except OSError as exc:
        raise click.ClickException(f"Cannot run drawio: {exc}") from exc
    lines = result.stdout.strip().splitlines() if isinstance(result.stdout, str) else []
    match = re.match(r"(\d+)\.(\d+)\.(\d+)", lines[-1]) if lines else None
    if match is None:
        raise click.ClickException("Cannot read the version from `drawio --version`.")
    return 1 if tuple(map(int, match.groups())) >= (27, 0, 2) else 0


def render_plantuml(source: Path, output: Path) -> None:
    """Render through a temporary file so a failure never damages an existing output."""
    command = [
        "plantuml",
        "-pipe",
        f"-t{output.suffix[1:]}",
        "-charset",
        "UTF-8",
        *(["-Sdpi=300"] if output.suffix.lower() == ".png" else []),
    ]
    descriptor, name = tempfile.mkstemp(dir=output.parent, prefix=f".{output.name}.", suffix=".tmp")
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            result = subprocess.run(
                command,
                input=source.read_bytes(),
                stdout=stream,
                cwd=source.parent,
                check=False,
            )
        if result.returncode:
            raise click.exceptions.Exit(result.returncode)
        if temporary.stat().st_size == 0:
            raise click.ClickException("PlantUML produced no output; the existing file is kept.")
        os.replace(temporary, output)
    except OSError as exc:
        raise missing_tool_error(exc, "plantuml") from exc
    finally:
        temporary.unlink(missing_ok=True)


def figures_root(root: Path) -> Path:
    """FIGURES_DIR (absolute path from .env or the environment), else <repo>/figures."""
    configured = os.environ.get("FIGURES_DIR", "").strip()
    if not configured:
        return (root / "figures").resolve()
    figures = Path(configured).expanduser()
    if not figures.is_absolute():
        raise click.ClickException("FIGURES_DIR must be an absolute path.")
    return figures.resolve()


def render(mode: str | None, path: Path, root: Path) -> None:
    source = path.resolve()
    figures = figures_root(root)
    if not source.is_file() or not is_inside(source, figures):
        raise click.ClickException(f"Specify an existing source file under {figures}.")
    expected = {
        "drawio": {".drawio"},
        "mermaid": {".mmd", ".mermaid"},
        "plantuml": {".puml", ".plantuml"},
        "python": {".py"},
    }
    if mode is None:
        mode = next(
            (name for name, suffixes in expected.items() if source.suffix.lower() in suffixes), None
        )
    if mode is None:
        raise click.ClickException("Cannot detect figure type from the file extension.")
    if source.suffix.lower() not in expected[mode]:
        raise click.ClickException(f"Source extension does not match mode {mode}.")
    commands: list[list[str]] = []
    pngs: list[Path] = []
    if mode == "python":
        commands.append(["uv", "run", "--script", str(source)])
    elif mode in {"mermaid", "plantuml"}:
        marker = "%%" if mode == "mermaid" else "'"
        names = re.findall(
            rf"^\s*{marker}\s*output:\s*(.+?)\s*$", source.read_text(encoding="utf-8"), re.MULTILINE
        )
        if len(names) != 1:
            raise click.ClickException(f"Set exactly one '{marker} output: filename.svg' comment.")
        output = output_path(source, names[0], figures)
        if mode == "mermaid":
            commands.append(["mmdc", "-i", str(source), "-o", str(output)])
        else:
            render_plantuml(source, output)
            return
    else:
        try:
            document = ET.parse(source).getroot()
            pages = document.findall("diagram") if document.tag == "mxfile" else [document]
            outputs: set[Path] = set()
            page_base = drawio_page_base()
            for index, page in enumerate(pages):
                model = page.find("mxGraphModel") if page.tag == "diagram" else page
                if model is None:
                    model = ET.fromstring(
                        unquote(
                            zlib.decompress(
                                base64.b64decode(page.text or ""),
                                -15,
                            ).decode("utf-8")
                        )
                    )
                names = [cell.get("output") for cell in model.iter() if cell.get("id") == "0"]
                if not names or not names[0]:
                    raise click.ClickException(
                        "Set the draw.io page's global data property 'output'."
                    )
                output = output_path(source, names[0], figures)
                if output in outputs:
                    raise click.ClickException(
                        "Each draw.io page must have a distinct output path."
                    )
                outputs.add(output)
                command = [
                    "drawio",
                    "--export",
                    "--format",
                    output.suffix[1:],
                    "--page-index",
                    str(index + page_base),
                    "--output",
                    str(output),
                    str(source),
                ]
                if output.suffix.lower() == ".png":
                    command.extend(["--scale", str(DRAWIO_PNG_SCALE)])
                    pngs.append(output)
                if output.suffix.lower() == ".svg":
                    command.extend(["--svg-theme", "light", "--embed-svg-fonts", "false"])
                commands.append(command)
            if not pages:
                raise click.ClickException("No diagram pages found.")
        except (ET.ParseError, ValueError, zlib.error) as exc:
            raise click.ClickException(f"Invalid draw.io source: {exc}") from exc
    for command in commands:
        try:
            result = subprocess.run(command, cwd=source.parent, check=False)
        except OSError as exc:
            raise missing_tool_error(exc, command[0]) from exc
        if result.returncode:
            raise click.exceptions.Exit(result.returncode)
    for png in pngs:
        finish_drawio_png(png)


@click.command()
@click.option("--mode", type=click.Choice(["drawio", "mermaid", "plantuml", "python"]))
@click.option("--path", required=True, type=click.Path(path_type=Path))
def main(mode: str | None, path: Path) -> None:
    """Generate a figure using the source's own output settings."""
    load_dotenv(ROOT / ".env", override=False, interpolate=False)
    render(mode, path, ROOT)


if __name__ == "__main__":
    main()
