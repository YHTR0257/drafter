"""tests/drafter/converter/test_toc.py

converter/toc.py のミラーテスト。
"""

import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from drafter.converter import pipeline
from drafter.converter.config import build_pandoc_command
from drafter.converter.toc import TableOfContents, table_of_contents

BOOK = r"""\documentclass[book]{jlreq}
\begin{document}
\setcounter{tocdepth}{1}
\tableofcontents
\chapter{緒言}
\section{背景}
\end{document}
"""


def _doc(cls: str, body: str, preamble: str = "") -> str:
    return f"\\documentclass{{{cls}}}\n{preamble}\\begin{{document}}\n{body}\n\\end{{document}}\n"


class TestDetection:
    def test_none_without_tableofcontents(self) -> None:
        assert table_of_contents(_doc("article", r"\section{A}")) is None

    def test_commented_out_is_ignored(self) -> None:
        assert table_of_contents(_doc("article", "% \\tableofcontents\n\\section{A}")) is None

    def test_verbatim_is_ignored(self) -> None:
        body = "\\begin{verbatim}\n\\tableofcontents\n\\end{verbatim}"
        assert table_of_contents(_doc("article", body)) is None

    def test_preamble_is_ignored(self) -> None:
        assert table_of_contents(_doc("article", "", preamble="\\tableofcontents\n")) is None

    def test_without_begin_document(self) -> None:
        assert table_of_contents("\\tableofcontents\n\\section{A}\n") == TableOfContents(3, None)

    def test_negative_depth_lists_nothing(self) -> None:
        assert (
            table_of_contents(_doc("article", "\\setcounter{tocdepth}{-1}\n\\tableofcontents"))
            is None
        )


class TestDepth:
    def test_book_tocdepth_adds_chapter_level(self) -> None:
        assert table_of_contents(BOOK) == TableOfContents(depth=2, title="目次")

    @pytest.mark.parametrize(
        ("cls", "body", "depth"),
        [
            ("article", "", 3),
            ("jlreq", "\\chapter{C}", 4),
            ("book", "\\chapter{C}", 3),
            ("report", "", 2),
            ("jsbook", "\\chapter{C}", 2),
            ("jsarticle", "", 2),
            ("unknown", "\\chapter{C}", 3),
            ("unknown", "", 3),
        ],
    )
    def test_class_default(self, cls: str, body: str, depth: int) -> None:
        toc = table_of_contents(_doc(cls, "\\tableofcontents\n" + body))
        assert toc is not None
        assert toc.depth == depth

    def test_part_shifts_two_levels(self) -> None:
        toc = table_of_contents(BOOK.replace("\\chapter{緒言}", "\\part{P}\n\\chapter{緒言}"))
        assert toc == TableOfContents(depth=3, title="目次")

    def test_part_in_article(self) -> None:
        body = "\\setcounter{tocdepth}{1}\n\\tableofcontents\n\\part{P}\n\\section{S}"
        assert table_of_contents(_doc("article", body)) == TableOfContents(3, None)

    def test_chapter_in_macro_definition_is_ignored(self) -> None:
        preamble = "\\newcommand{\\mychap}[1]{\\chapter{#1}}\n"
        body = "\\setcounter{tocdepth}{1}\n\\tableofcontents\n\\section{S}"
        assert table_of_contents(_doc("article", body, preamble)) == TableOfContents(1, None)

    def test_tocdepth_after_toc_is_ignored(self) -> None:
        tex = BOOK.replace("\\chapter{緒言}", "\\setcounter{tocdepth}{3}\n\\chapter{緒言}")
        assert table_of_contents(tex) == TableOfContents(depth=2, title="目次")


class TestTitle:
    @pytest.mark.parametrize(
        "definition",
        [
            "\\renewcommand{\\contentsname}{Contents}",
            "\\renewcommand*{\\contentsname}{Contents}",
            "\\renewcommand\\contentsname{Contents}",
            "\\renewcommand{\\contentsname}{\\textbf{Contents}}",
        ],
    )
    def test_contentsname(self, definition: str) -> None:
        toc = table_of_contents(_doc("article", "\\tableofcontents", preamble=definition + "\n"))
        assert toc is not None
        assert toc.title == "Contents"

    def test_contentsname_in_body_before_toc(self) -> None:
        body = "\\renewcommand{\\contentsname}{Inhalt}\n\\tableofcontents"
        toc = table_of_contents(_doc("article", body))
        assert toc is not None
        assert toc.title == "Inhalt"

    @pytest.mark.parametrize("cls", ["jlreq", "jsbook", "ltjsarticle", "bxjsarticle", "ujarticle"])
    def test_japanese_class(self, cls: str) -> None:
        toc = table_of_contents(_doc(cls, "\\tableofcontents"))
        assert toc is not None
        assert toc.title == "目次"


class TestPandocToc:
    def test_toc_options(self, tmp_path: Path) -> None:
        cmd = build_pandoc_command(
            tmp_path / "main.tex",
            tmp_path / "out.docx",
            [],
            None,
            None,
            toc=TableOfContents(depth=2, title="目次"),
        )
        assert "--toc" in cmd
        assert "--toc-depth=2" in cmd
        assert cmd[cmd.index("--metadata") + 1] == "toc-title=目次"

    def test_no_toc_options_by_default(self, tmp_path: Path) -> None:
        cmd = build_pandoc_command(tmp_path / "main.tex", tmp_path / "out.docx", [], None, None)
        assert "--toc" not in cmd

    @pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc is not installed")
    def test_docx_has_toc_field(self, tmp_path: Path) -> None:
        source = tmp_path / "main.tex"
        source.write_text(BOOK, encoding="utf-8")
        output = tmp_path / "main.docx"
        cmd = build_pandoc_command(source, output, [], None, None, toc=table_of_contents(BOOK))
        subprocess.run(cmd, check=True)
        with zipfile.ZipFile(output) as docx:
            xml = docx.read("word/document.xml").decode("utf-8")
        assert "TOC \\o &quot;1-2&quot;" in xml
        assert ">目次<" in xml


def test_pipeline_passes_toc_from_the_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "main.tex"
    source.write_text(BOOK, encoding="utf-8")
    commands: list[list[str]] = []

    def run(cmd: list[str], check: bool = False) -> object:
        commands.append(cmd)
        Path(cmd[cmd.index("-o") + 1]).write_bytes(b"docx")
        return type("Result", (), {"returncode": 0})()

    monkeypatch.setattr(subprocess, "run", run)
    assert pipeline.run(source, (), None, None, tmp_path / "dist" / "main.docx") == 0
    assert "--toc-depth=2" in commands[0]
    assert "toc-title=目次" in commands[0]
