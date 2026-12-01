"""thesis-paper を通した変換: エラーの全件列挙、PPTX の件数、Pandoc を通した DOCX の内容。"""

import re
import shutil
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


def test_build_writes_the_pptx_and_rewrites_the_expanded_tex(paper: Path) -> None:
    expanded = _expanded(paper)
    output = paper / "dist" / "main.docx"
    target = pipeline.build_thesis_paper(expanded, output, (), paper)
    assert target == paper / "dist" / "main-figures.pptx"
    prs = Presentation(str(target))
    captions = [
        next(s for s in slide.shapes if s.has_text_frame).text_frame.text for slide in prs.slides
    ]
    assert captions == ["Fig. 1 First figure", "Table 1 Only table", "Fig. 2 Second figure"]
    body = expanded.read_text(encoding="utf-8")
    # a number after 図/表 keeps only the number; \cref and bare \ref get the full name
    assert "図~1 と表~1、Fig. 2 を参照します" in body
    assert "\\includegraphics" not in body and "\\begin{table}" not in body
    assert "結びの段落です。" in body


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
    target = pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper)
    err = capsys.readouterr().err
    assert target is not None
    assert "warning: undefined label: fig:nope" in err
    assert "warning: Table 1: \\multicolumn was merged" in err
    assert "\\ref{fig:nope}" in expanded.read_text(encoding="utf-8")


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
    target = pipeline.build_thesis_paper(expanded, paper / "dist" / "main.docx", (), paper)
    assert target is not None
    prs = Presentation(str(target))
    captions = [
        next(s for s in slide.shapes if s.has_text_frame).text_frame.text for slide in prs.slides
    ]
    assert captions == ["Fig. 1.1.1-1 First", "Table 1.1.1-1 Tab", "Fig. 1.1.2-1 Second"]
    body = expanded.read_text(encoding="utf-8")
    assert "Fig. 1.1.1-1 と Table 1.1.1-1、さらに Fig. 1.1.2-1" in body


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
    assert "warning: Fig. 1.1.1-1: no \\caption" in capsys.readouterr().err
