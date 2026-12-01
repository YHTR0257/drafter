"""図表 PPTX: 1スライド1件、中央配置、キャプション、表、収まらない場合の報告。"""

import io
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pptx import Presentation
from pptx.presentation import Presentation as PresentationType

from drafter.converter.pptx_figures import build_deck, caption_height, text_lines
from drafter.converter.pptx_template import SLIDE_HEIGHT_EMU, SLIDE_WIDTH_EMU, figure_area
from drafter.converter.thesis_paper import Float, number_floats


def _png(path: Path, size: tuple[int, int]) -> Path:
    Image.new("RGB", size, "teal").save(path)
    return path


def _figure(caption: str = "A figure") -> Float:
    return Float("figure", 0, None, caption, 0, 0, image="x")


def _table(rows: list[list[str]], caption: str = "A table") -> Float:
    return Float("table", 0, None, caption, 0, 0, rows=rows)


def _open(blob: bytes) -> PresentationType:
    return Presentation(io.BytesIO(blob))


def _texts(slide: Any) -> list[str]:
    shapes = list(slide.shapes)
    return [s.text_frame.text for s in shapes if s.has_text_frame]


def test_one_slide_per_item_in_manuscript_order(tmp_path: Path) -> None:
    floats = [_figure("first"), _table([["a", "b"]], "second"), _figure("third")]
    number_floats(floats)
    images = {0: _png(tmp_path / "1.png", (400, 200)), 2: _png(tmp_path / "2.png", (200, 400))}
    blob, problems = build_deck(floats, images)
    prs = _open(blob)
    assert problems == []
    assert len(prs.slides) == 3
    captions = [_texts(slide)[0] for slide in prs.slides]
    assert captions == ["Fig. 1 first", "Table 1 second", "Fig. 2 third"]
    assert (prs.slide_width, prs.slide_height) == (SLIDE_WIDTH_EMU, SLIDE_HEIGHT_EMU)


@pytest.mark.parametrize("size", [(800, 400), (400, 800), (500, 500), (30, 20)])
def test_figure_is_centered_in_its_area_and_keeps_aspect(
    tmp_path: Path, size: tuple[int, int]
) -> None:
    floats = [_figure("cap")]
    number_floats(floats)
    blob, _ = build_deck(floats, {0: _png(tmp_path / "f.png", size)})
    slide = _open(blob).slides[0]
    (picture,) = [s for s in slide.shapes if s.shape_type == 13]
    caption = next(s for s in slide.shapes if s.has_text_frame)
    area = figure_area()
    body_height = caption.top - area.top
    assert picture.left >= area.left and picture.left + picture.width <= area.left + area.width
    assert picture.top >= area.top and picture.top + picture.height <= caption.top
    assert picture.left - area.left == area.left + area.width - (picture.left + picture.width)
    assert picture.top - area.top == body_height - (picture.top - area.top + picture.height)
    assert picture.width / picture.height == pytest.approx(size[0] / size[1], rel=1e-3)


def test_caption_sits_inside_the_area_below_the_figure(tmp_path: Path) -> None:
    floats = [_figure("long " * 80)]
    number_floats(floats)
    blob, _ = build_deck(floats, {0: _png(tmp_path / "f.png", (300, 300))})
    slide = _open(blob).slides[0]
    caption = next(s for s in slide.shapes if s.has_text_frame)
    area = figure_area()
    assert caption.left == area.left and caption.width == area.width
    assert caption.top + caption.height == area.top + area.height
    assert caption.top > area.top


def test_table_is_native_centered_and_inside_the_area() -> None:
    rows = [["Name", "A", "B"], ["x", "1", "2"], ["y", "3", "4"]]
    floats = [_table(rows)]
    number_floats(floats)
    blob, problems = build_deck(floats, {})
    slide = _open(blob).slides[0]
    (frame,) = [s for s in slide.shapes if s.has_table]
    area = figure_area()
    caption = next(s for s in slide.shapes if s.has_text_frame and not s.has_table)
    assert problems == []
    assert caption.top == area.top  # table captions go above the table
    assert frame.left == area.left and frame.width == area.width
    assert frame.top >= caption.top + caption.height
    assert frame.top + frame.height <= area.top + area.height
    cells = [[c.text for c in row.cells] for row in frame.table.rows]
    assert cells == rows


def test_table_multicolumn_cells_are_merged() -> None:
    item = _table([["Head", "", "H3"], ["a", "b", "c"]])
    item.merges = [(0, 0, 2)]
    number_floats([item])
    blob, _ = build_deck([item], {})
    (frame,) = [s for s in _open(blob).slides[0].shapes if s.has_table]
    assert frame.table.cell(0, 0).is_merge_origin
    assert frame.table.cell(0, 0).span_width == 2


def test_table_too_tall_is_reported_with_its_name() -> None:
    item = _table([["row"]] * 200, "huge")
    number_floats([item])
    _, problems = build_deck([item], {})
    assert len(problems) == 1 and problems[0].startswith("Table 1: table does not fit")


def test_long_table_shrinks_the_font_to_fit() -> None:
    item = _table([["row", "value"]] * 32)
    number_floats([item])
    blob, problems = build_deck([item], {})
    (frame,) = [s for s in _open(blob).slides[0].shapes if s.has_table]
    size = frame.table.cell(0, 0).text_frame.paragraphs[0].runs[0].font.size
    assert problems == [] and size is not None and size.pt < 11


def test_theme_fonts_are_referenced_for_latin_and_japanese(tmp_path: Path) -> None:
    item = _figure("日本語 caption")
    number_floats([item])
    blob, _ = build_deck([item], {0: _png(tmp_path / "f.png", (10, 10))})
    xml = next(s for s in _open(blob).slides[0].shapes if s.has_text_frame)._element.xml
    assert 'typeface="+mn-lt"' in xml and 'typeface="+mn-ea"' in xml


def test_text_lines_counts_cjk_as_full_width() -> None:
    width = 130 * 36000
    assert text_lines("a" * 10, width, 12) == 1
    assert text_lines("あ" * 100, width, 12) > text_lines("a" * 100, width, 12)
    assert caption_height("a", width) > 0


def test_a_caption_too_long_for_the_slide_is_a_problem_not_a_value_error(tmp_path: Path) -> None:
    floats = [_figure("long caption " * 5000)]
    number_floats(floats)
    blob, problems = build_deck(floats, {0: _png(tmp_path / "f.png", (50, 50))})
    assert problems == ["Fig. 1: caption too long to fit"]
    assert len(_open(blob).slides) == 0


def test_a_figure_without_any_text_gets_no_caption_box(tmp_path: Path) -> None:
    item = _figure("")
    item.numbered = False
    blob, problems = build_deck([item], {0: _png(tmp_path / "f.png", (400, 200))})
    slide = _open(blob).slides[0]
    assert problems == []
    assert [s for s in slide.shapes if s.has_text_frame] == []
    (picture,) = list(slide.shapes)
    area = figure_area()
    assert picture.top - area.top == area.top + area.height - (picture.top + picture.height)
