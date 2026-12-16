"""tests/drafter/converter/test_toc.py

converter/toc.py のミラーテスト。
"""

from pathlib import Path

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


class TestTableOfContents:
    def test_none_without_tableofcontents(self) -> None:
        assert table_of_contents(r"\begin{document}\section{A}\end{document}") is None

    def test_commented_out_is_ignored(self) -> None:
        tex = "\\begin{document}\n% \\tableofcontents\n\\section{A}\n\\end{document}\n"
        assert table_of_contents(tex) is None

    def test_book_tocdepth_adds_chapter_level(self) -> None:
        assert table_of_contents(BOOK) == TableOfContents(depth=2, title="目次")

    def test_article_default_depth(self) -> None:
        tex = "\\documentclass{article}\n\\begin{document}\n\\tableofcontents\n\\end{document}\n"
        assert table_of_contents(tex) == TableOfContents(depth=3, title=None)

    def test_book_default_depth(self) -> None:
        tex = BOOK.replace("\\setcounter{tocdepth}{1}\n", "")
        assert table_of_contents(tex) == TableOfContents(depth=3, title="目次")

    def test_tocdepth_after_toc_is_ignored(self) -> None:
        tex = BOOK.replace("\\chapter{緒言}", "\\setcounter{tocdepth}{3}\n\\chapter{緒言}")
        assert table_of_contents(tex) == TableOfContents(depth=2, title="目次")

    def test_contentsname_overrides_title(self) -> None:
        tex = BOOK.replace(
            "\\begin{document}", "\\renewcommand{\\contentsname}{Contents}\n\\begin{document}"
        )
        toc = table_of_contents(tex)
        assert toc is not None
        assert toc.title == "Contents"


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
