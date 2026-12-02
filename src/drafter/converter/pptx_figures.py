"""図表 PPTX の組み立て（1スライド1件、領域の中央に配置）。

テンプレートは :func:`drafter.converter.pptx_template.build_template` をメモリ上で使う。
図は PNG を :func:`~drafter.converter.pptx_template.fit_centered` で配置し、表はネイティブ表として
領域の中央に置く。キャプションは図では下、表では上に置く。
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

from PIL import Image
from pptx import Presentation
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Emu, Pt

from drafter.converter.pptx_template import Area, build_template, figure_area, fit_centered
from drafter.converter.thesis_paper import Float

CAPTION_PT = 12.0
TABLE_START_PT = 11.0
TABLE_MIN_PT = 7.0
_LINE_SPACING = 1.25
_PX_EMU = 914400 / 96
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def text_lines(text: str, width_emu: float, size_pt: float) -> int:
    """``text`` を ``width_emu`` の幅に折り返したときの行数の見積もり。

    全角（CJK）は 1 em、それ以外は 0.5 em として数える。
    """
    em = sum(1.0 if ord(ch) >= 0x2E80 else 0.5 for ch in text)
    per_line = max(1.0, width_emu / 12700 / size_pt)
    return max(1, math.ceil(em / per_line))


def caption_height(text: str, width_emu: float, size_pt: float = CAPTION_PT) -> int:
    """キャプション領域の高さ（EMU）。"""
    return round(text_lines(text, width_emu, size_pt) * size_pt * _LINE_SPACING * 12700)


def _theme_font(run: Any) -> None:
    """ラン（``a:r``）のフォントをテーマ（英数字・日本語）に従わせる。"""
    properties = run._r.get_or_add_rPr()
    for tag, face in (("latin", "+mn-lt"), ("ea", "+mn-ea")):
        for old in properties.findall(f"{{{_A}}}{tag}"):
            properties.remove(old)
        element = OxmlElement(f"a:{tag}")
        element.set("typeface", face)
        properties.append(element)


def _add_caption(slide: Any, item: Float, box: Area) -> None:
    shape = slide.shapes.add_textbox(Emu(box.left), Emu(box.top), Emu(box.width), Emu(box.height))
    frame = shape.text_frame
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    paragraph = frame.paragraphs[0]
    if item.tag:
        label = paragraph.add_run()
        label.text = item.tag
        label.font.bold = True
        label.font.size = Pt(CAPTION_PT)
        _theme_font(label)
    if item.caption:
        body = paragraph.add_run()
        body.text = (" " if item.tag else "") + item.caption
        body.font.size = Pt(CAPTION_PT)
        _theme_font(body)


def _split_area(item: Float, area: Area, text_height: int) -> tuple[Area, Area]:
    """(キャプション領域, 図表領域)。図は下に、表は上にキャプションを置く。"""
    if item.kind == "figure":
        caption = Area(area.left, area.top + area.height - text_height, area.width, text_height)
        body = Area(area.left, area.top, area.width, area.height - text_height)
    else:
        caption = Area(area.left, area.top, area.width, text_height)
        body = Area(area.left, area.top + text_height, area.width, area.height - text_height)
    return caption, body


def _add_figure(slide: Any, image: Path, body: Area) -> None:
    with Image.open(image) as opened:
        width, height = opened.size
    box = fit_centered(width, height, body, emu_per_unit=_PX_EMU)
    slide.shapes.add_picture(
        str(image), Emu(box.left), Emu(box.top), Emu(box.width), Emu(box.height)
    )


def _row_heights(rows: list[list[str]], width_emu: int, size_pt: float) -> list[int]:
    columns = max(1, len(rows[0]))
    cell_width = width_emu / columns - 2 * 91440
    padding = round(0.1 * 914400)
    heights: list[int] = []
    for row in rows:
        lines = max(text_lines(cell, cell_width, size_pt) for cell in row)
        heights.append(round(lines * size_pt * _LINE_SPACING * 12700) + padding)
    return heights


def _add_table(slide: Any, item: Float, body: Area) -> str | None:
    """表を置く。領域に収まらなければ理由を返す。"""
    rows = item.rows
    size = TABLE_START_PT
    heights = _row_heights(rows, body.width, size)
    while sum(heights) > body.height and size > TABLE_MIN_PT:
        size -= 1.0
        heights = _row_heights(rows, body.width, size)
    if sum(heights) > body.height:
        return f"table does not fit the slide even at {TABLE_MIN_PT:g} pt ({len(rows)} rows)"
    top = body.top + (body.height - sum(heights)) // 2
    frame = slide.shapes.add_table(
        len(rows), len(rows[0]), Emu(body.left), Emu(top), Emu(body.width), Emu(sum(heights))
    )
    table = frame.table
    for index, height in enumerate(heights):
        table.rows[index].height = Emu(height)
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            cell.text_frame.text = value
            for paragraph in cell.text_frame.paragraphs:
                for run in paragraph.runs:
                    run.font.size = Pt(size)
                    _theme_font(run)
    for r, c, span in item.merges:
        table.cell(r, c).merge(table.cell(r, c + span - 1))
    return None


def build_deck(floats: list[Float], images: dict[int, Path]) -> tuple[bytes, list[str]]:
    """図表を原稿順に1スライド1件で並べた PPTX を返す。(バイト列, 収まらない表・長すぎる caption などの問題) を返す。

    Args:
        floats: 採番済みの図表（原稿順）。
        images: ``floats`` の添字から、解決済みの PNG パスへの対応（図のみ）。
    """
    prs = Presentation(io.BytesIO(build_template()))
    layout = prs.slide_layouts[0]
    area = figure_area()
    problems: list[str] = []
    for index, item in enumerate(floats):
        text = f"{item.tag} {item.caption}".strip()
        height = caption_height(text, area.width) if text else 0
        if height >= area.height:
            problems.append(f"{item.name}: caption too long to fit")
            continue
        slide = prs.slides.add_slide(layout)
        caption_box, body = _split_area(item, area, height)
        if text:
            _add_caption(slide, item, caption_box)
        if item.kind == "figure":
            try:
                _add_figure(slide, images[index], body)
            except ValueError as exc:
                problems.append(f"{item.name}: {exc}")
        else:
            reason = _add_table(slide, item, body)
            if reason:
                problems.append(f"{item.name}: {reason}")
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue(), problems
