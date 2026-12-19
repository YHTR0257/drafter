"""Figure script (tools/go-task/generate/generate.py): output names come from the sources."""

import base64
import importlib.util
import os
import subprocess
import sys
import unicodedata
import zlib
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import quote

import click
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "tools/go-task/generate/generate.py"
_spec = importlib.util.spec_from_file_location("drafter_generate_script", SCRIPT)
assert _spec is not None and _spec.loader is not None
figures = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = figures
_spec.loader.exec_module(figures)


@pytest.fixture(autouse=True)
def _no_figures_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FIGURES_DIR", raising=False)
    monkeypatch.delenv("FIGURE_MAX_WIDTH", raising=False)
    monkeypatch.delenv("FIGURE_MAX_HEIGHT", raising=False)


def fake_plantuml(payload: bytes = b"<svg/>", returncode: int = 0) -> Mock:
    """A subprocess.run stand-in that writes payload to the stdout stream like plantuml."""

    def run(*_args: object, **kwargs: object) -> Mock:
        stream = kwargs["stdout"]
        assert hasattr(stream, "write")
        stream.write(payload)
        return Mock(returncode=returncode)

    return Mock(side_effect=run)


@pytest.mark.parametrize("compressed", [False, True])
def test_drawio_global_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, compressed: bool
) -> None:
    directory = tmp_path / "figures/日本語の 図"
    directory.mkdir(parents=True)
    model = (
        '<mxGraphModel><root><object id="0" output="図.svg">'
        "<mxCell/></object></root></mxGraphModel>"
    )
    if compressed:
        compressor = zlib.compressobj(wbits=-15)
        data = compressor.compress(quote(model).encode()) + compressor.flush()
        content = base64.b64encode(data).decode()
    else:
        content = model
    source = directory / "source.drawio"
    source.write_text(f"<mxfile><diagram>{content}</diagram></mxfile>")
    command = Mock(return_value=Mock(returncode=0))
    monkeypatch.setattr(subprocess, "run", command)
    monkeypatch.setattr(figures, "drawio_page_base", lambda: 1)
    figures.render("drawio", source, tmp_path)
    args = command.call_args.args[0]
    assert args[args.index("--output") + 1] == str(directory / "図.svg")
    assert args[args.index("--page-index") + 1] == "1"
    assert "--svg-theme" in args


def test_mermaid_output_comment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    directory = tmp_path / "figures"
    directory.mkdir()
    source = directory / "flow.mmd"
    source.write_text("%% output: 日本語の 図.svg\nflowchart LR\n A --> B\n")
    command = Mock(return_value=Mock(returncode=0))
    monkeypatch.setattr(subprocess, "run", command)
    figures.render(None, source, tmp_path)
    assert command.call_args.args[0] == [
        "mmdc",
        "-i",
        str(source),
        "-o",
        str(directory / "日本語の 図.svg"),
    ]


def test_python_uses_script_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    directory = tmp_path / "figures"
    directory.mkdir()
    source = directory / "plot.py"
    source.touch()
    command = Mock(return_value=Mock(returncode=0))
    monkeypatch.setattr(subprocess, "run", command)
    figures.render("python", source, tmp_path)
    command.assert_called_once_with(
        ["uv", "run", "--script", str(source)], cwd=directory, check=False
    )


def test_output_must_stay_in_figures(tmp_path: Path) -> None:
    directory = tmp_path / "figures"
    directory.mkdir()
    source = directory / "flow.mmd"
    source.write_text("%% output: ../outside.svg\nflowchart LR\n A --> B\n")
    with pytest.raises(click.ClickException, match="under .*figures"):
        figures.render(None, source, tmp_path)


def test_plantuml_detects_type_and_uses_source_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "figures"
    directory.mkdir()
    source = directory / "model.puml"
    source.write_text("' output: model.svg\n@startuml\nA -> B\n@enduml\n")
    command = fake_plantuml()
    monkeypatch.setattr(subprocess, "run", command)
    figures.render(None, source, tmp_path)
    assert command.call_args.args[0][:3] == ["plantuml", "-pipe", "-tsvg"]
    assert command.call_args.kwargs["input"] == source.read_bytes()
    assert (directory / "model.svg").is_file()


def test_missing_renderer_returns_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    directory = tmp_path / "figures"
    directory.mkdir()
    source = directory / "flow.mmd"
    source.write_text("%% output: flow.svg\nflowchart LR\nA --> B\n")
    command = Mock(side_effect=FileNotFoundError("mmdc"))
    monkeypatch.setattr(subprocess, "run", command)
    with pytest.raises(click.ClickException) as error:
        figures.render(None, source, tmp_path)
    assert error.value.message == (
        "mmdc not found. Install Mermaid CLI (see docs/operations/figures.md)."
    )


@pytest.mark.parametrize(
    ("stdout", "base"), [("32.7.4\n", 1), ("27.0.2\n", 1), ("27.0.1\n", 0), ("24.7.5\n", 0)]
)
def test_drawio_page_base(monkeypatch: pytest.MonkeyPatch, stdout: str, base: int) -> None:
    monkeypatch.setattr(subprocess, "run", Mock(return_value=Mock(returncode=0, stdout=stdout)))
    assert figures.drawio_page_base() == base


def test_drawio_page_base_unreadable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", Mock(return_value=Mock(returncode=0, stdout="")))
    with pytest.raises(click.ClickException):
        figures.drawio_page_base()


def test_png_output_uses_high_resolution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    directory = tmp_path / "figures"
    directory.mkdir()
    source = directory / "model.puml"
    source.write_text("' output: model.png\n@startuml\nA -> B\n@enduml\n")
    command = fake_plantuml()
    monkeypatch.setattr(subprocess, "run", command)
    figures.render(None, source, tmp_path)
    assert "-Sdpi=300" in command.call_args.args[0]


def test_drawio_page_base_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=FileNotFoundError("drawio")))
    with pytest.raises(click.ClickException, match="drawio not found"):
        figures.drawio_page_base()


def test_accepts_paths_with_different_unicode_normalization(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nfc = tmp_path / "図" / "ぱ"
    directory = nfc / "figures"
    directory.mkdir(parents=True)
    source = directory / "model.puml"
    source.write_text("' output: model.svg\n@startuml\nA -> B\n@enduml\n")
    root_nfd = Path(unicodedata.normalize("NFD", str(nfc)))
    command = fake_plantuml()
    monkeypatch.setattr(subprocess, "run", command)
    figures.render(None, source, root_nfd)
    assert command.call_args.args[0][0] == "plantuml"


def plantuml_source(tmp_path: Path, output: str = "model.svg") -> tuple[Path, Path]:
    directory = tmp_path / "figures"
    directory.mkdir(exist_ok=True)
    source = directory / "model.puml"
    source.write_text(f"' output: {output}\n@startuml\nA -> B\n@enduml\n")
    return source, directory / output


def install_fake_plantuml(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    """Put a real executable named plantuml on PATH (no subprocess mock)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    tool = bin_dir / "plantuml"
    tool.write_text(f"#!/bin/sh\n{body}\n")
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}/usr/bin:/bin")


def test_plantuml_failure_keeps_existing_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, output = plantuml_source(tmp_path)
    output.write_bytes(b"GOOD")
    install_fake_plantuml(tmp_path, monkeypatch, 'cat >/dev/null; echo "Syntax Error"; exit 200')
    with pytest.raises(click.exceptions.Exit) as exit_info:
        figures.render(None, source, tmp_path)
    assert exit_info.value.exit_code == 200
    assert output.read_bytes() == b"GOOD"
    assert sorted(path.name for path in output.parent.iterdir()) == ["model.puml", "model.svg"]


def test_plantuml_empty_output_keeps_existing_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, output = plantuml_source(tmp_path)
    output.write_bytes(b"GOOD")
    install_fake_plantuml(tmp_path, monkeypatch, "cat >/dev/null; exit 0")
    with pytest.raises(click.ClickException, match="produced no output"):
        figures.render(None, source, tmp_path)
    assert output.read_bytes() == b"GOOD"
    assert sorted(path.name for path in output.parent.iterdir()) == ["model.puml", "model.svg"]


def test_plantuml_success_replaces_output_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, output = plantuml_source(tmp_path)
    output.write_bytes(b"OLD")
    install_fake_plantuml(tmp_path, monkeypatch, "cat >/dev/null; printf NEW")
    figures.render(None, source, tmp_path)
    assert output.read_bytes() == b"NEW"
    assert sorted(path.name for path in output.parent.iterdir()) == ["model.puml", "model.svg"]


def test_plantuml_not_installed_keeps_existing_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, output = plantuml_source(tmp_path)
    output.write_bytes(b"GOOD")
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    with pytest.raises(click.ClickException) as error:
        figures.render(None, source, tmp_path)
    assert error.value.message == (
        "plantuml not found. Install PlantUML (see docs/operations/figures.md)."
    )
    assert output.read_bytes() == b"GOOD"
    assert sorted(path.name for path in output.parent.iterdir()) == ["model.puml", "model.svg"]


def make_puml(directory: Path, output: str = "model.svg") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    source = directory / "model.puml"
    source.write_text(f"' output: {output}\n@startuml\nA -> B\n@enduml\n")
    return source


def test_figures_dir_outside_repo_is_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "repo"
    external = tmp_path / "別の 場所" / "図"
    source = make_puml(external / "概念")
    monkeypatch.setenv("FIGURES_DIR", str(external))
    monkeypatch.setattr(subprocess, "run", fake_plantuml(b"<svg>x</svg>"))
    figures.render(None, source, root)
    assert (external / "概念" / "model.svg").read_bytes() == b"<svg>x</svg>"
    assert not (root / "figures").exists()


def test_figures_dir_unset_defaults_to_repo_figures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_puml(tmp_path / "figures" / "a")
    monkeypatch.setattr(subprocess, "run", fake_plantuml())
    figures.render(None, source, tmp_path)
    assert (tmp_path / "figures" / "a" / "model.svg").is_file()


def test_repo_figures_rejected_when_figures_dir_is_set(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = make_puml(tmp_path / "figures" / "a")
    external = tmp_path / "ext"
    external.mkdir()
    monkeypatch.setenv("FIGURES_DIR", str(external))
    with pytest.raises(click.ClickException, match="under"):
        figures.render(None, source, tmp_path)


def test_relative_figures_dir_is_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = make_puml(tmp_path / "figures")
    monkeypatch.setenv("FIGURES_DIR", "figures")
    with pytest.raises(click.ClickException, match="absolute"):
        figures.render(None, source, tmp_path)


def test_output_escaping_figures_dir_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    external = tmp_path / "ext"
    source = make_puml(external / "a", "../../outside.svg")
    monkeypatch.setenv("FIGURES_DIR", str(external))
    monkeypatch.setattr(subprocess, "run", fake_plantuml())
    with pytest.raises(click.ClickException, match="under"):
        figures.render(None, source, tmp_path)
    assert not (tmp_path / "outside.svg").exists()


def test_symlink_out_of_figures_dir_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    external = tmp_path / "ext"
    outside = tmp_path / "outside"
    outside.mkdir()
    source = make_puml(external / "a")
    (external / "a" / "link").symlink_to(outside, target_is_directory=True)
    source.write_text("' output: link/escape.svg\n@startuml\nA -> B\n@enduml\n")
    monkeypatch.setenv("FIGURES_DIR", str(external))
    monkeypatch.setattr(subprocess, "run", fake_plantuml())
    with pytest.raises(click.ClickException, match="under"):
        figures.render(None, source, tmp_path)
    assert not (outside / "escape.svg").exists()


def tiny_png(width: int, height: int) -> bytes:
    """A valid PNG (white, 8-bit grey) of the given pixel size without pHYs."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            len(body).to_bytes(4, "big") + kind + body + zlib.crc32(kind + body).to_bytes(4, "big")
        )

    ihdr = width.to_bytes(4, "big") + height.to_bytes(4, "big") + bytes([8, 0, 0, 0, 0])
    raw = b"".join(b"\x00" + b"\xff" * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


def drawio_png(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, width: int, height: int
) -> tuple[Path, Path]:
    directory = tmp_path / "figures"
    directory.mkdir(exist_ok=True)
    source = directory / "plot.drawio"
    source.write_text(
        '<mxfile><diagram><mxGraphModel><root><mxCell id="0" output="plot.png"/>'
        "</root></mxGraphModel></diagram></mxfile>"
    )
    output = directory / "plot.png"

    def run(command: list[str], **_kwargs: object) -> Mock:
        Path(command[command.index("--output") + 1]).write_bytes(tiny_png(width, height))
        return Mock(returncode=0)

    command = Mock(side_effect=run)
    monkeypatch.setattr(subprocess, "run", command)
    monkeypatch.setattr(figures, "drawio_page_base", lambda: 1)
    return source, output


def test_drawio_png_prints_one_unit_as_one_point(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source, output = drawio_png(tmp_path, monkeypatch, 300, 150)
    figures.render(None, source, tmp_path)
    chunks = dict(figures.png_chunks(output.read_bytes()))
    per_metre_x, per_metre_y, unit = (
        int.from_bytes(chunks[b"pHYs"][:4], "big"),
        int.from_bytes(chunks[b"pHYs"][4:8], "big"),
        chunks[b"pHYs"][8],
    )
    assert unit == 1 and per_metre_x == per_metre_y == round(216 / 0.0254)
    assert int.from_bytes(chunks[b"IHDR"][:4], "big") == 300
    assert "Warning" not in capsys.readouterr().err


def test_drawio_png_warns_when_larger_than_text_area(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source, output = drawio_png(tmp_path, monkeypatch, 1500, 300)  # 500 x 100 pt
    figures.render(None, source, tmp_path)
    err = capsys.readouterr().err
    assert "plot.png is 500 x 100 pt" in err and "438 x 600 pt" in err
    assert output.exists()


def test_drawio_png_size_limit_from_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FIGURE_MAX_WIDTH", "520")
    monkeypatch.setenv("FIGURE_MAX_HEIGHT", "90")
    source, _ = drawio_png(tmp_path, monkeypatch, 1500, 300)  # 500 x 100 pt
    figures.render(None, source, tmp_path)
    assert "larger than 520 x 90 pt" in capsys.readouterr().err


def test_drawio_png_size_limit_must_be_a_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FIGURE_MAX_WIDTH", "wide")
    source, _ = drawio_png(tmp_path, monkeypatch, 30, 30)
    with pytest.raises(click.ClickException, match="FIGURE_MAX_WIDTH"):
        figures.render(None, source, tmp_path)
