"""Table of contents options for the DOCX conversion.

Pandoc ignores ``\\tableofcontents``. When the source has one, the conversion passes
``--toc`` so that the DOCX gets a Word TOC field, at the depth the PDF uses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from drafter.converter.thesis_paper import mask_comments

#: Japanese document classes, whose default contents title is 目次.
_JAPANESE_CLASSES = ("jlreq", "ltjs", "ltjt", "bxjs", "jarticle", "jbook", "jreport", "jsarticle")
_TOC = re.compile(r"\\tableofcontents\b")
_CLASS = re.compile(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
_TOCDEPTH = re.compile(r"\\setcounter\s*\{tocdepth\}\s*\{\s*(-?\d+)\s*\}")
_CONTENTSNAME = re.compile(r"\\renewcommand\s*\{?\\contentsname\}?\s*\{([^}]*)\}")
_CHAPTER = re.compile(r"\\chapter\*?\s*[\[{]")


@dataclass(frozen=True)
class TableOfContents:
    """Pandoc options for the table of contents.

    Attributes:
        depth: Pandoc ``--toc-depth``: the number of heading levels listed.
        title: The title, or ``None`` for Pandoc's default.
    """

    depth: int
    title: str | None


def table_of_contents(tex: str) -> TableOfContents | None:
    """Read the TOC settings from an expanded LaTeX source.

    LaTeX ``tocdepth`` counts sections from 1 (chapters are 0), and Pandoc counts
    heading levels from 1, so a document with chapters lists one more level.

    Returns:
        The options, or ``None`` when the source has no ``\\tableofcontents``.
    """
    code = mask_comments(tex)
    body = code.find("\\begin{document}")
    toc = _TOC.search(code, max(body, 0))
    if toc is None:
        return None
    preamble = code if body < 0 else code[:body]
    has_chapters = _CHAPTER.search(code) is not None
    # \setcounter{tocdepth} after \tableofcontents does not change it.
    settings = list(_TOCDEPTH.finditer(code, 0, toc.start()))
    if settings:
        latex_depth = int(settings[-1].group(1))
    else:
        latex_depth = 2 if has_chapters else 3
    depth = latex_depth + 1 if has_chapters else latex_depth
    names = _CONTENTSNAME.findall(preamble)
    if names:
        title: str | None = names[-1].strip()
    else:
        found = _CLASS.search(preamble)
        cls = found.group(1).strip() if found else ""
        title = "目次" if cls.startswith(_JAPANESE_CLASSES) else None
    return TableOfContents(depth=max(depth, 1), title=title)
