"""Figure script (tools/go-task/generate/generate.py): output names come from the sources."""

import base64
import importlib.util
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
    with pytest.raises(click.ClickException, match="under figures"):
        figures.render(None, source, tmp_path)


def test_plantuml_detects_type_and_uses_source_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = tmp_path / "figures"
    directory.mkdir()
    source = directory / "model.puml"
    source.write_text("' output: model.svg\n@startuml\nA -> B\n@enduml\n")
    command = Mock(return_value=Mock(returncode=0))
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
    with pytest.raises(click.ClickException, match="mmdc"):
        figures.render(None, source, tmp_path)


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
    command = Mock(return_value=Mock(returncode=0))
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
    command = Mock(return_value=Mock(returncode=0))
    monkeypatch.setattr(subprocess, "run", command)
    figures.render(None, source, root_nfd)
    assert command.call_args.args[0][0] == "plantuml"
