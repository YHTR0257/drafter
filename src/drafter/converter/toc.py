"""Table of contents options for the DOCX conversion.

Pandoc ignores ``\\tableofcontents``. When the source has one, the conversion passes
``--toc`` so that the DOCX gets a Word TOC field, at the depth the PDF uses.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from drafter.converter.thesis_paper import mask_code, mask_comments, read_group

#: Default ``tocdepth`` of each document class (from the texlive .cls files).
_DEFAULT_TOCDEPTH = {
    "jlreq": 3,
    "article": 3,
    "book": 2,
    "report": 2,
    "jsarticle": 2,
    "jsbook": 1,
    "jsreport": 1,
    "ltjsarticle": 2,
    "ltjsbook": 1,
    "ltjsreport": 1,
    "bxjsarticle": 2,
    "bxjsbook": 1,
    "ujarticle": 3,
    "ujbook": 2,
}
#: Prefixes of Japanese document classes, whose contents title is 目次.
_JAPANESE_CLASSES = (
    "jlreq",
    "js",
    "ltjs",
    "bxjs",
    "uj",
    "ut",
    "jarticle",
    "jbook",
    "jreport",
    "tarticle",
    "tbook",
    "treport",
)
_TOC = re.compile(r"\\tableofcontents(?![A-Za-z])")
_CLASS = re.compile(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}")
_TOCDEPTH = re.compile(r"\\setcounter\s*\{tocdepth\}\s*\{\s*(-?\d+)\s*\}")
_CONTENTSNAME = re.compile(r"\\renewcommand\*?\s*(?:\{\s*\\contentsname\s*\}|\\contentsname)\s*")
_CHAPTER = re.compile(r"\\chapter(?![A-Za-z])")
_PART = re.compile(r"\\part(?![A-Za-z])")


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

    The body is the text after ``\\begin{document}``, or the whole text when there is none.
    Comments, verbatim and macro definitions are ignored when looking for
    ``\\tableofcontents``, ``\\chapter`` and ``\\part``.

    LaTeX ``tocdepth`` counts ``\\section`` as 1. Pandoc makes ``\\section`` heading 2
    when the body has ``\\chapter`` and heading 3 when it has ``\\part``, so the depth
    is shifted by the same amount.

    Returns:
        The options, or ``None`` when the body has no ``\\tableofcontents`` or the
        depth lists no heading.
    """
    comments = mask_comments(tex)
    code = mask_code(comments)
    begin = code.find("\\begin{document}")
    body = max(begin, 0)
    toc = _TOC.search(code, body)
    if toc is None:
        return None
    before = comments[: toc.start()]
    found = _CLASS.search(comments[:body])
    cls = found.group(1).strip() if found else ""

    settings = _TOCDEPTH.findall(before)
    if settings:
        latex_depth = int(settings[-1])
    elif cls in _DEFAULT_TOCDEPTH:
        latex_depth = _DEFAULT_TOCDEPTH[cls]
    else:
        latex_depth = 2 if _CHAPTER.search(code, body) else 3

    if _PART.search(code, body):
        offset = 2
    elif _CHAPTER.search(code, body):
        offset = 1
    else:
        offset = 0
    depth = latex_depth + offset
    if depth < 1:
        return None

    title: str | None = None
    for match in _CONTENTSNAME.finditer(before):
        group = read_group(before, match.end())
        if group is not None:
            # Pandoc takes the metadata as plain text, so drop LaTeX commands and braces.
            title = re.sub(r"\\[A-Za-z]+\*?\s*|[{}]", "", group[0]).strip() or None
    if title is None and cls.startswith(_JAPANESE_CLASSES):
        title = "目次"
    return TableOfContents(depth=depth, title=title)
