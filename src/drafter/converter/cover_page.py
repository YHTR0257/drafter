"""変換後の DOCX で、表紙（最初の章見出しより前）を上下中央に揃える。

目次（Pandoc の `--toc` による `w:sdt`）が章見出しより前にあれば、表紙は目次より前とする。

`w:vAlign` はセクション単位の設定なので、表紙と本文の間にセクション区切りを挿入し、
表紙側のセクションだけ `center` にする。本文側（末尾の `w:sectPr`）は変えない。
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

_DOCUMENT = "word/document.xml"
_FINAL_SECT_PR = re.compile(r"<w:sectPr\b(?:(?!<w:sectPr\b).)*?</w:sectPr>\s*</w:body>", re.DOTALL)
_FIRST_HEADING = re.compile(r'<w:pStyle w:val="Heading1"\s*/>')
_TOC_BLOCK = re.compile(
    r'<w:sdt>(?:(?!</w:sdt>).)*?<w:docPartGallery w:val="Table of Contents"', re.DOTALL
)


def center_cover_page_xml(xml: str) -> str:
    """表紙があれば、その直後にセクション区切りを挿入した XML を返す。なければそのまま返す。"""
    sect = _FINAL_SECT_PR.search(xml)
    heading = _FIRST_HEADING.search(xml)
    if not sect or not heading:
        return xml
    start = max(xml.rfind("<w:p>", 0, heading.start()), xml.rfind("<w:p ", 0, heading.start()))
    toc = _TOC_BLOCK.search(xml, 0, heading.start())
    if toc is not None:
        start = toc.start()
    body = xml.find("<w:body>")
    if start < 0 or body < 0 or not xml[body + len("<w:body>") : start].strip():
        return xml
    sect_pr = sect.group(0).removesuffix("</w:body>").rstrip()
    cover = re.sub(r"<w:type\b[^>]*/>", "", sect_pr)
    cover = re.sub(r"(<w:sectPr\b[^>]*>)", r'\1<w:type w:val="nextPage"/>', cover, count=1)
    cover = re.sub(r"<w:vAlign\b[^>]*/>", "", cover)
    cover = re.sub(r"(<w:cols\b[^>]*/>|</w:cols>)", r'\1<w:vAlign w:val="center"/>', cover, count=1)
    return xml[:start] + f"<w:p><w:pPr>{cover}</w:pPr></w:p>" + xml[start:]


def center_cover_page(docx: Path) -> None:
    """DOCX を書き換えて表紙を上下中央にする。"""
    with zipfile.ZipFile(docx) as src:
        items = [(info, src.read(info.filename)) for info in src.infolist()]
    out = docx.with_name(docx.name + ".cover")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info, data in items:
            if info.filename == _DOCUMENT:
                data = center_cover_page_xml(data.decode("utf-8")).encode("utf-8")
            dst.writestr(info, data)
    out.replace(docx)
