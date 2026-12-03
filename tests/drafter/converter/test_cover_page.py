from drafter.converter.cover_page import center_cover_page_xml

SECT = '<w:sectPr><w:pgSz w:w="1" w:h="2"/><w:cols w:space="425"/><w:docGrid/></w:sectPr>'


def _doc(cover: str) -> str:
    return f'<w:body>{cover}<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr></w:p>{SECT}</w:body>'


def test_inserts_centered_section_break_before_first_chapter() -> None:
    out = center_cover_page_xml(_doc("<w:p><w:r>T</w:r></w:p>"))
    assert out.count("<w:sectPr>") == 2
    assert out.index('<w:vAlign w:val="center"/>') < out.index('<w:pStyle w:val="Heading1"/>')
    assert out.endswith(SECT + "</w:body>")


def test_no_cover_content_is_unchanged() -> None:
    xml = _doc("")
    assert center_cover_page_xml(xml) == xml
