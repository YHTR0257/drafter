"""thesis-paper を通した変換: エラーの全件列挙、PPTX の件数、Pandoc を通した DOCX の内容。"""

import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from click.testing import CliRunner
from PIL import Image
from pptx import Presentation

from drafter import cli
from drafter.converter import pipeline

MAIN = r"""
\documentclass{article}
\begin{document}
\section{Intro}
本文の最初の段落です。図~\ref{fig:a} と表~\ref{tab:t}、\cref{fig:b} を参照します。

\begin{figure}[htbp]
  \centering
  \includegraphics[width=\linewidth]{a}
  \caption{First figure \label{fig:a}}
\end{figure}

\begin{table}[htbp]
  \caption{Only table}\label{tab:t}
  \begin{tabular}{lc}\hline A & B \\ x & 1 \\ \hline\end{tabular}
\end{table}

\begin{figure}[htbp]
  \includegraphics{sub/b.png}
  \caption{Second figure \label{fig:b}}
\end{figure}

結びの段落です。
\end{document}
"""


def _png(path: Path, size: tuple[int, int] = (80, 40)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "teal").save(path)


@pytest.fixture
def paper(tmp_path: Path) -> Path:
    directory = tmp_path / "論文 1"
    directory.mkdir()
    (directory / "main.tex").write_text(MAIN, encoding="utf-8")
    _png(directory / "a.png")
    _png(directory / "sub" / "b.png", (40, 80))
    return directory


def _expanded(paper: Path) -> Path:
    expanded = paper / "dist" / "main.expanded.tex"
    expanded.parent.mkdir(exist_ok=True)
    expanded.write_text(MAIN, encoding="utf-8")
    return expanded


def test_build_returns_the_deck_and_writes_nothing_by_itself(paper: Path) -> None:
    expanded = _expanded(paper)
    output = paper / "dist" / "main.docx"
    built = pipeline.build_thesis_paper(expanded, output, (), paper)
    assert built is not None
    assert built.target == paper / "dist" / "main-figures.pptx"
    assert not built.target.exists()  # written only after Pandoc succeeds
    assert expanded.read_text(encoding="utf-8") == MAIN
    built.write_pptx()
    prs = Presentation(str(built.target))
    captions = [
        next(s for s in slide.shapes if s.has_text_frame).text_frame.text for slide in prs.slides
    ]
    assert captions == ["Fig. 1 First figure", "Table 1 Only table", "Fig. 2 Second figure"]
    # a number after 図/表 keeps only the number; \cref and bare \ref get the full name
    assert "図~1 と表~1、Fig. 2 を参照します" in built.tex
    assert "\\includegraphics" not in built.tex and "\\begin{table}" not in built.tex
    assert "結びの段落です。" in built.tex


def test_all_missing_images_are_listed_and_nothing_is_written(
    paper: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (paper / "a.png").unlink()
    (paper / "sub" / "b.png").unlink()
    expanded = _expanded(paper)
    output = paper / "dist" / "main.docx"
    assert pipeline.build_thesis_paper(expanded, output, (), paper) is None
    err = capsys.readouterr().err
    assert "Fig. 1: PNG not found for a" in err
    assert "Fig. 2: PNG not found for sub/b.png" in err
    assert "2 problem(s)" in err
    assert "existing outputs are not updated" in err
    assert not (paper / "dist" / "main-figures.pptx").exists()
    assert "\\includegraphics" in expanded.read_text(encoding="utf-8")  # left untouched


def test_subfigure_and_pdf_only_images_are_reported(
    paper: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (paper / "sub" / "b.png").unlink()
    (paper / "sub" / "b.pdf").write_bytes(b"%PDF")
    tex = MAIN.replace(
        "\\includegraphics[width=\\linewidth]{a}",
        "\\includegraphics{a}\\includegraphics{a}",
    )
    expanded = _expanded(paper)
    expanded.write_text(tex, encoding="utf-8")
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is None
    err = capsys.readouterr().err
    assert "Fig. 1: 2 \\includegraphics in one figure" in err
    assert "Fig. 2: PNG not found for sub/b.png" in err


def test_undefined_label_and_multicolumn_only_warn(
    paper: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tex = MAIN.replace("\\cref{fig:b}", "\\ref{fig:nope}").replace(
        "A & B \\\\", "\\multicolumn{2}{c}{AB} \\\\"
    )
    expanded = _expanded(paper)
    expanded.write_text(tex, encoding="utf-8")
    built = pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper)
    err = capsys.readouterr().err
    assert built is not None
    assert "warning: undefined label: fig:nope" in err
    assert "warning: Table 1: \\multicolumn was merged" in err
    assert "\\ref{fig:nope}" in built.tex


def test_table_that_does_not_fit_is_an_error(
    paper: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = " \\\\ ".join("r & 1" for _ in range(300))
    tex = MAIN.replace("x & 1 \\\\", rows + " \\\\")
    expanded = _expanded(paper)
    expanded.write_text(tex, encoding="utf-8")
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is None
    assert "Table 1: table does not fit" in capsys.readouterr().err


def test_figures_output_path() -> None:
    assert pipeline.figures_output_path(Path("dist/main.docx")) == Path("dist/main-figures.pptx")


def test_format_choice_includes_thesis_paper() -> None:
    result = CliRunner().invoke(cli.main, ["compile", "--help"])
    assert "article|short|review|thesis-paper" in result.output


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc is not installed")
def test_end_to_end_docx_and_pptx(paper: Path) -> None:
    output = paper / "dist" / "main.docx"
    code = pipeline.run(paper / "main.tex", (), None, None, output, (paper,), thesis_paper=True)
    assert code == 0
    with zipfile.ZipFile(output) as archive:
        document = archive.read("word/document.xml").decode("utf-8")
        media = [n for n in archive.namelist() if n.startswith("word/media/")]
    text = re.sub(r"<[^>]+>", "", document)
    assert "本文の最初の段落です。" in text and "結びの段落です。" in text
    assert "図\xa01 と表\xa01、Fig. 2 を参照します" in text
    assert media == []
    assert "<w:tbl>" not in document  # the table itself is gone ...
    assert "Fig. 1 First figure" in text  # ... but its caption stays, as its own paragraph
    assert "Table 1 Only table" in text and "Fig. 2 Second figure" in text
    order = [
        text.index(k)
        for k in ("最初の段落", "Fig. 1 First", "Table 1 Only", "Fig. 2 Second", "結び")
    ]
    assert order == sorted(order)  # each caption sits where its figure or table was
    paragraphs = re.findall(r"<w:p>.*?</w:p>|<w:p [^>]*>.*?</w:p>", document, re.DOTALL)
    own = [re.sub(r"<[^>]+>", "", p) for p in paragraphs]
    assert "Fig. 1 First figure" in [t.strip() for t in own]
    assert "A" not in [t.strip() for t in own] and "x" not in [t.strip() for t in own]
    assert len(Presentation(str(paper / "dist" / "main-figures.pptx")).slides) == 3


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc is not installed")
def test_failed_figures_stop_before_pandoc(paper: Path) -> None:
    (paper / "a.png").unlink()
    output = paper / "dist" / "main.docx"
    code = pipeline.run(paper / "main.tex", (), None, None, output, (paper,), thesis_paper=True)
    assert code == 1
    assert not output.exists()


MASTER_MAIN = r"""
\documentclass{report}
\counterwithin{figure}{subsection}
\counterwithin{table}{subsection}
\renewcommand{\thefigure}{\thechapter.\arabic{section}.\arabic{subsection}-\arabic{figure}}
\renewcommand{\thetable}{\thechapter.\arabic{section}.\arabic{subsection}-\arabic{table}}
\begin{document}
\chapter{序論}\section{背景}\subsection{目的}
結果は \ref{fig:a} と \ref{tab:t}、さらに \ref{fig:b} に示す。
\begin{figure}\includegraphics{a}\caption{First}\label{fig:a}\end{figure}
\begin{table}\caption{Tab}\label{tab:t}
\begin{tabular}{lc}A & B \\ x & 1 \\ \end{tabular}\end{table}
\subsection{別の項}
\begin{figure}\includegraphics{sub/b}\caption{Second}\label{fig:b}\end{figure}
\end{document}
"""


def test_captions_and_references_use_the_manuscript_counters(paper: Path) -> None:
    expanded = _expanded(paper)
    expanded.write_text(MASTER_MAIN, encoding="utf-8")
    built = pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper)
    assert built is not None
    built.write_pptx()
    prs = Presentation(str(built.target))
    captions = [
        next(s for s in slide.shapes if s.has_text_frame).text_frame.text for slide in prs.slides
    ]
    assert captions == ["Fig. 1.1.1-1 First", "Table 1.1.1-1 Tab", "Fig. 1.1.2-1 Second"]
    assert "Fig. 1.1.1-1 と Table 1.1.1-1、さらに Fig. 1.1.2-1" in built.tex


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc is not installed")
def test_docx_references_match_the_pptx_captions(paper: Path) -> None:
    (paper / "main.tex").write_text(MASTER_MAIN, encoding="utf-8")
    output = paper / "dist" / "main.docx"
    assert (
        pipeline.run(paper / "main.tex", (), None, None, output, (paper,), thesis_paper=True) == 0
    )
    with zipfile.ZipFile(output) as archive:
        text = re.sub(r"<[^>]+>", "", archive.read("word/document.xml").decode("utf-8"))
    assert "Fig. 1.1.1-1 と Table 1.1.1-1、さらに Fig. 1.1.2-1" in text
    prs = Presentation(str(paper / "dist" / "main-figures.pptx"))
    first = next(s for s in prs.slides[0].shapes if s.has_text_frame).text_frame.text
    assert first.startswith("Fig. 1.1.1-1 ")


def test_unclosed_environment_is_an_error_not_a_traceback(
    paper: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expanded = _expanded(paper)
    expanded.write_text("\\begin{figure}\\includegraphics{a}", encoding="utf-8")
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is None
    assert "error: unclosed \\begin{figure} at offset 0" in capsys.readouterr().err


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc is not installed")
def test_caption_math_survives_pandoc_and_matches_the_pptx_number(paper: Path) -> None:
    tex = MASTER_MAIN.replace(
        "\\caption{First}",
        "\\caption{Stress $\\sigma_{y}$ and \\textbf{bold}}",
    )
    (paper / "main.tex").write_text(tex, encoding="utf-8")
    output = paper / "dist" / "main.docx"
    assert (
        pipeline.run(paper / "main.tex", (), None, None, output, (paper,), thesis_paper=True) == 0
    )
    with zipfile.ZipFile(output) as archive:
        document = archive.read("word/document.xml").decode("utf-8")
    assert "Fig. 1.1.1-1 Stress" in re.sub(r"<[^>]+>", "", document)
    assert "<m:oMath>" in document  # the formula was converted, not left as `$...$`
    assert "$" not in re.sub(r"<[^>]+>", "", document)
    prs = Presentation(str(paper / "dist" / "main-figures.pptx"))
    first = next(s for s in prs.slides[0].shapes if s.has_text_frame).text_frame.text
    assert first.startswith("Fig. 1.1.1-1 Stress")


def test_caption_less_figure_is_reported_as_a_warning(
    paper: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expanded = _expanded(paper)
    expanded.write_text(MASTER_MAIN.replace("\\caption{First}", ""), encoding="utf-8")
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper)
    assert "no \\caption (not numbered, as in LaTeX)" in capsys.readouterr().err


# --- the outputs are written together, after Pandoc succeeds -------------------------------------


def _fake_pandoc(monkeypatch: pytest.MonkeyPatch, code: int) -> list[Path]:
    """Pandoc の代わり。出力先（-o）にファイルを書き、その一覧を返す。"""
    written: list[Path] = []

    def run(cmd: list[str], check: bool = False) -> object:
        target = Path(cmd[cmd.index("-o") + 1])
        if code == 0:
            target.write_bytes(b"new docx")
        written.append(target)
        return type("Result", (), {"returncode": code})()

    monkeypatch.setattr(subprocess, "run", run)
    return written


def _previous_outputs(paper: Path) -> tuple[Path, Path]:
    dist = paper / "dist"
    dist.mkdir(exist_ok=True)
    docx, pptx = dist / "main.docx", dist / "main-figures.pptx"
    docx.write_bytes(b"old docx")
    pptx.write_bytes(b"old pptx")
    return docx, pptx


def test_pandoc_failure_keeps_the_previous_outputs(
    paper: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    docx, pptx = _previous_outputs(paper)
    written = _fake_pandoc(monkeypatch, 3)
    assert pipeline.run(paper / "main.tex", (), None, None, docx, (paper,), thesis_paper=True) == 3
    assert docx.read_bytes() == b"old docx" and pptx.read_bytes() == b"old pptx"
    assert [p.name for p in written] == [
        "main.thesis-tmp.docx"
    ]  # never written under the real name
    assert not (paper / "dist" / "main.thesis-tmp.docx").exists()
    err = capsys.readouterr().err
    assert "pandoc failed with exit code 3" in err and "existing outputs are not updated" in err


def test_problems_in_figures_keep_the_previous_outputs_and_skip_pandoc(
    paper: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    docx, pptx = _previous_outputs(paper)
    (paper / "a.png").unlink()
    written = _fake_pandoc(monkeypatch, 0)
    assert pipeline.run(paper / "main.tex", (), None, None, docx, (paper,), thesis_paper=True) == 1
    assert written == []
    assert docx.read_bytes() == b"old docx" and pptx.read_bytes() == b"old pptx"
    assert "existing outputs are not updated" in capsys.readouterr().err


def test_success_replaces_both_outputs_together(
    paper: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docx, pptx = _previous_outputs(paper)
    _fake_pandoc(monkeypatch, 0)
    assert pipeline.run(paper / "main.tex", (), None, None, docx, (paper,), thesis_paper=True) == 0
    assert docx.read_bytes() == b"new docx"
    assert pptx.read_bytes() != b"old pptx" and len(Presentation(str(pptx)).slides) == 3
    assert not (paper / "dist" / "main.thesis-tmp.docx").exists()


def test_other_formats_still_write_the_docx_directly(
    paper: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    written = _fake_pandoc(monkeypatch, 0)
    output = paper / "dist" / "main.docx"
    assert pipeline.run(paper / "main.tex", (), None, None, output, (paper,)) == 0
    assert written == [output]
    assert not (paper / "dist" / "main-figures.pptx").exists()


def test_unresolved_input_is_an_error_for_thesis_paper(
    paper: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (paper / "main.tex").write_text(
        MAIN.replace("結びの段落です。", "\\input{sections/missing}"), encoding="utf-8"
    )
    written = _fake_pandoc(monkeypatch, 0)
    output = paper / "dist" / "main.docx"
    assert (
        pipeline.run(paper / "main.tex", (), None, None, output, (paper,), thesis_paper=True) == 1
    )
    assert written == []
    err = capsys.readouterr().err
    assert "1 \\input{} target(s) could not be resolved" in err
    assert "existing outputs are not updated" in err


def test_unresolved_input_is_only_a_warning_for_other_formats(
    paper: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (paper / "main.tex").write_text(
        MAIN.replace("結びの段落です。", "\\input{sections/missing}"), encoding="utf-8"
    )
    _fake_pandoc(monkeypatch, 0)
    output = paper / "dist" / "main.docx"
    assert pipeline.run(paper / "main.tex", (), None, None, output, (paper,)) == 0


# --- image problems are listed, never a traceback ------------------------------------------------


def test_image_outside_the_allowed_directories_is_listed(
    paper: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    secret = tmp_path / "secret.png"
    _png(secret)
    tex = MAIN.replace("{a}\n", f"{{{secret}}}\n", 1).replace("{sub/b.png}", "{../secret.png}")
    expanded = _expanded(paper)
    expanded.write_text(tex, encoding="utf-8")
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is None
    err = capsys.readouterr().err
    assert err.count("image outside the allowed directories") == 2
    assert "existing outputs are not updated" in err


def test_a_symlink_to_the_outside_is_rejected(
    paper: Path, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    outside = tmp_path / "outside.png"
    _png(outside)
    (paper / "a.png").unlink()
    (paper / "a.png").symlink_to(outside)
    expanded = _expanded(paper)
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is None
    assert "Fig. 1: image outside the allowed directories: a" in capsys.readouterr().err


def test_not_a_png_is_an_invalid_image_error(
    paper: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (paper / "a.png").write_text("this is not a png", encoding="utf-8")
    Image.new("RGB", (10, 10)).save(paper / "sub" / "b.png", "JPEG")  # a JPEG named .png
    expanded = _expanded(paper)
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is None
    err = capsys.readouterr().err
    assert f"Fig. 1: invalid image {(paper / 'a.png').resolve()}" in err
    assert f"Fig. 2: invalid image {(paper / 'sub' / 'b.png').resolve()}" in err
    assert "Traceback" not in err


def test_a_decompression_bomb_is_an_invalid_image_error(
    paper: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 100)  # the 80x40 PNG is now "too large"
    expanded = _expanded(paper)
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is None
    err = capsys.readouterr().err
    assert "invalid image" in err and "Traceback" not in err


def test_an_overlong_caption_is_a_problem_not_a_value_error(
    paper: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tex = MAIN.replace("First figure", "long caption " * 4000)
    expanded = _expanded(paper)
    expanded.write_text(tex, encoding="utf-8")
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is None
    assert "Fig. 1: caption too long to fit" in capsys.readouterr().err


def test_nested_caption_and_two_tabulars_are_listed_with_the_others(
    paper: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tex = MAIN.replace(
        "\\begin{tabular}{lc}\\hline A & B \\\\ x & 1 \\\\ \\hline\\end{tabular}",
        "\\begin{tabular}{l}a\\end{tabular}\\begin{tabular}{l}b\\end{tabular}",
    ).replace(
        "\\includegraphics{sub/b.png}",
        "\\begin{subfigure}{.5\\linewidth}\\includegraphics{sub/b.png}\\caption{x}\\end{subfigure}",
    )
    expanded = _expanded(paper)
    expanded.write_text(tex, encoding="utf-8")
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is None
    err = capsys.readouterr().err
    assert "Table 1: has 2 tabular environments; only one is supported" in err
    assert "nested caption (subfigure) is not supported; combine them into one PNG" in err


def test_floats_after_appendix_are_an_error_and_no_warning_otherwise(
    paper: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    expanded = _expanded(paper)
    built = pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper)
    assert built is not None and "appendix" not in capsys.readouterr().err
    expanded.write_text(
        MAIN.replace("結びの段落です。", "\\appendix\n結びの段落です。"), encoding="utf-8"
    )
    assert (
        pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is not None
    )
    late = MAIN.replace("\\begin{table}", "\\appendix\n\\begin{table}")
    expanded.write_text(late, encoding="utf-8")
    assert pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper) is None
    assert "floats after \\appendix are not supported" in capsys.readouterr().err


def test_unnumbered_figure_has_a_caption_only_slide_and_paragraph(paper: Path) -> None:
    tex = MAIN.replace("\\caption{First figure \\label{fig:a}}", "\\caption*{Just text}")
    expanded = _expanded(paper)
    expanded.write_text(tex, encoding="utf-8")
    built = pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper)
    assert built is not None
    built.write_pptx()
    slides = Presentation(str(built.target)).slides
    first = next(s for s in slides[0].shapes if s.has_text_frame).text_frame.text
    assert first == "Just text"  # no "Fig." and no number
    assert "Just text" in built.tex and "Fig. 1 Just text" not in built.tex
    second = next(s for s in slides[2].shapes if s.has_text_frame).text_frame.text
    assert second == "Fig. 1 Second figure"  # the unnumbered figure did not take a number


# --- cli ----------------------------------------------------------------------------------------


def _cli_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "REPO_ROOT", tmp_path)
    for name in ["PAPERS_DIR", "main_tex", "format", "skip_lint"]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DRAFTER_IN_CONTAINER", "1")
    directory = tmp_path / "papers" / "p"
    directory.mkdir(parents=True)
    (directory / "main.tex").write_text("\\documentclass{article}\n", encoding="utf-8")


def test_pdf_with_thesis_paper_is_an_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _cli_repo(tmp_path, monkeypatch)
    result = CliRunner().invoke(
        cli.main, ["compile", "--paper", "p", "--to", "pdf", "--format", "thesis-paper"]
    )
    assert result.exit_code != 0
    assert "format thesis-paper requires --to docx." in result.output


def test_pdf_with_thesis_paper_from_paper_yml_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _cli_repo(tmp_path, monkeypatch)
    (tmp_path / "papers" / "p" / "paper.yml").write_text("format: thesis-paper\n", encoding="utf-8")
    result = CliRunner().invoke(cli.main, ["compile", "--paper", "p", "--to", "pdf"])
    assert result.exit_code != 0
    assert "format thesis-paper requires --to docx." in result.output
