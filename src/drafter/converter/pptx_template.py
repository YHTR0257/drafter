"""図表用 PPTX テンプレートの生成。

A4 縦・余白大・装飾なしの空白スライド 1 枚（レイアウト「図表」）だけを持つテンプレートを、
python-pptx 同梱の既定テンプレートから組み立てる。外部の proprietary なファイルには依存しない。
配色は研究室の発表用テンプレート（koizumilab-presen）のテーマ配色の値を定数として持つ。
"""

from __future__ import annotations

import io
import sys
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import click
from pptx import Presentation
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.presentation import Presentation as PresentationType
from pptx.slide import SlideLayout
from pptx.util import Emu

DEFAULT_OUTPUT_DIR = Path("templates/pptx")
TEMPLATE_FILENAME = "thesis-paper-template.pptx"
POTX_FILENAME = "thesis-paper-template.potx"
LAYOUT_NAME = "図表"
TEMPLATE_LABEL = "A4縦・余白30mm・図表1レイアウト"

# PowerPoint の「A4」プリセット（type="A4"）。実 A4 210x297mm と比率がわずかに異なる。
SLIDE_WIDTH_EMU = 6858000
SLIDE_HEIGHT_EMU = 9906000
SLIDE_TYPE = "A4"

EMU_PER_MM = 36000
MARGIN_MM = 30
MARGIN_EMU = MARGIN_MM * EMU_PER_MM

LATIN_FONT = "Times New Roman"
EAST_ASIAN_FONT = "MS P ゴシック"

COLOR_SCHEME_NAME = "小泉研"
# koizumilab-presen のテーマ配色。順序は DrawingML の clrScheme の要素順に従う。
THEME_COLORS: tuple[tuple[str, str], ...] = (
    ("dk1", "000000"),
    ("lt1", "FFFFFF"),
    ("dk2", "CC2314"),
    ("lt2", "007F80"),
    ("accent1", "237D80"),
    ("accent2", "5B9CE6"),
    ("accent3", "B31C12"),
    ("accent4", "CCC23B"),
    ("accent5", "CC7020"),
    ("accent6", "286666"),
    ("hlink", "235A59"),
    ("folHlink", "3C57CC"),
)

_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"


@dataclass(frozen=True)
class Area:
    """スライド上の矩形領域（単位は EMU）。"""

    left: int
    top: int
    width: int
    height: int


def figure_area() -> Area:
    """余白を除いた、図表を配置できる領域を返す。"""
    return Area(
        left=MARGIN_EMU,
        top=MARGIN_EMU,
        width=SLIDE_WIDTH_EMU - 2 * MARGIN_EMU,
        height=SLIDE_HEIGHT_EMU - 2 * MARGIN_EMU,
    )


def fit_centered(
    image_width: float,
    image_height: float,
    area: Area | None = None,
    *,
    caption_height: int = 0,
    allow_upscale: bool = True,
    emu_per_unit: float = 1.0,
) -> Area:
    """画像を領域内に、縦横比を維持して水平・垂直とも中央に置く位置とサイズ（EMU）を返す。

    Args:
        image_width: 画像の幅。単位は ``emu_per_unit`` EMU（既定は EMU そのもの）。
        image_height: 画像の高さ。単位は幅と同じ。
        area: 配置領域。省略時は :func:`figure_area`。
        caption_height: 領域の下端から確保するキャプション領域の高さ（EMU）。
            画像はこれを除いた領域の中央に置く。
        allow_upscale: True なら領域に収まる最大サイズまで拡大する。False なら拡大しない
            （縮小のみ。領域より小さい画像は原寸のまま中央に置く）。
        emu_per_unit: 画像サイズ 1 単位あたりの EMU。px の場合は ``914400 / dpi``。

    Raises:
        ValueError: 画像・領域の寸法が 0 以下、キャプション高さが負または領域の高さ以上、
            ``emu_per_unit`` が 0 以下の場合。
    """
    box = area or figure_area()
    if image_width <= 0 or image_height <= 0:
        raise ValueError("image size must be positive.")
    if box.width <= 0 or box.height <= 0:
        raise ValueError("area size must be positive.")
    if emu_per_unit <= 0:
        raise ValueError("emu_per_unit must be positive.")
    if caption_height < 0 or caption_height >= box.height:
        raise ValueError("caption_height must be >= 0 and smaller than the area height.")

    available_height = box.height - caption_height
    natural_width = image_width * emu_per_unit
    natural_height = image_height * emu_per_unit
    scale = min(box.width / natural_width, available_height / natural_height)
    if not allow_upscale:
        scale = min(scale, 1.0)
    width = min(box.width, max(1, round(natural_width * scale)))
    height = min(available_height, max(1, round(natural_height * scale)))
    # 余白（左右・上下）が1 EMU の端数なく等しくなるよう、差が奇数なら1 EMU 縮める。
    if (box.width - width) % 2:
        width -= 1
    if (available_height - height) % 2:
        height -= 1
    return Area(
        left=box.left + (box.width - width) // 2,
        top=box.top + (available_height - height) // 2,
        width=width,
        height=height,
    )


def _a(tag: str) -> str:
    return f"{{{_A_NS}}}{tag}"


def _apply_theme(blob: bytes) -> bytes:
    for _, namespace in ET.iterparse(io.BytesIO(blob), events=("start-ns",)):
        prefix, uri = cast(tuple[str, str], namespace)  # typeshed types every event as Element
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(blob)
    root.set("name", "drafter-figure")
    elements = root.find(_a("themeElements"))
    assert elements is not None
    scheme = elements.find(_a("clrScheme"))
    assert scheme is not None
    scheme.set("name", COLOR_SCHEME_NAME)
    for child in list(scheme):
        scheme.remove(child)
    for name, value in THEME_COLORS:
        slot = ET.SubElement(scheme, _a(name))
        ET.SubElement(slot, _a("srgbClr")).set("val", value)

    fonts = elements.find(_a("fontScheme"))
    assert fonts is not None
    fonts.set("name", "drafter-figure")
    for kind in ("majorFont", "minorFont"):
        font = fonts.find(_a(kind))
        assert font is not None
        latin = font.find(_a("latin"))
        east_asian = font.find(_a("ea"))
        assert latin is not None and east_asian is not None
        latin.set("typeface", LATIN_FONT)
        east_asian.set("typeface", EAST_ASIAN_FONT)
        for script in font.findall(_a("font")):
            if script.get("script") == "Jpan":
                script.set("typeface", EAST_ASIAN_FONT)
    return cast(bytes, ET.tostring(root, encoding="UTF-8", xml_declaration=True))


def _clear_shapes(shapes_parent: Any) -> None:
    for shape in list(shapes_parent):
        if shape.tag in {qn("p:sp"), qn("p:pic"), qn("p:grpSp"), qn("p:graphicFrame")}:
            shapes_parent.remove(shape)


def _keep_only_blank_layout(prs: PresentationType) -> SlideLayout:
    blank = next(layout for layout in prs.slide_layouts if layout.name == "Blank")
    for layout in list(prs.slide_layouts):
        if layout != blank:
            prs.slide_layouts.remove(layout)
    return blank


def _drop_default_leftovers(prs: PresentationType) -> None:
    """既定テンプレート由来の 4:3 のサムネイルとプリンタ設定を取り除く。"""
    package = cast(Any, prs.part.package)
    for rid, rel in list(package._rels.items()):
        if rel.reltype.endswith("/thumbnail"):
            package._rels.pop(rid)
    part = cast(Any, prs.part)
    for rid, rel in list(part.rels.items()):
        if rel.reltype.endswith("/printerSettings"):
            part.rels.pop(rid)


def build_template() -> bytes:
    """図表用テンプレート（.pptx）のバイト列を返す。"""
    prs = Presentation()
    prs.slide_width = Emu(SLIDE_WIDTH_EMU)
    prs.slide_height = Emu(SLIDE_HEIGHT_EMU)
    size = prs.part._element.find(qn("p:sldSz"))
    assert size is not None
    size.set("type", SLIDE_TYPE)

    layout = _keep_only_blank_layout(prs)
    layout._element.cSld.set("name", LAYOUT_NAME)
    _clear_shapes(layout.shapes._spTree)
    _clear_shapes(prs.slide_master.shapes._spTree)

    theme_part = prs.slide_master.part.part_related_by(RT.THEME)
    theme_part._blob = _apply_theme(theme_part.blob)

    _drop_default_leftovers(prs)

    properties = prs.core_properties
    properties.title = "drafter figure template"
    properties.author = "drafter"
    properties.last_modified_by = "drafter"

    buffer = io.BytesIO()
    prs.save(buffer)
    return buffer.getvalue()


_PPTX_MAIN = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
_POTX_MAIN = "application/vnd.openxmlformats-officedocument.presentationml.template.main+xml"


def to_potx(pptx: bytes) -> bytes:
    """.pptx のバイト列を PowerPoint テンプレート（.potx）に変換する。

    テンプレートはメイン部品のコンテンツタイプが違うだけで、中身は同じ。
    PowerPoint はテンプレートを開くと、新しい無題のプレゼンテーションを作る。
    """
    source = zipfile.ZipFile(io.BytesIO(pptx))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == "[Content_Types].xml":
                text = data.decode("utf-8")
                if _PPTX_MAIN not in text:
                    raise ValueError("presentation main content type not found")
                data = text.replace(_PPTX_MAIN, _POTX_MAIN, 1).encode("utf-8")
            target.writestr(item, data)
    return buffer.getvalue()


def run(output_dir: Path) -> int:
    output_dir.mkdir(parents=True, exist_ok=True)
    blob = build_template()
    output = output_dir / TEMPLATE_FILENAME
    output.write_bytes(blob)
    click.echo(f"output: {output} ({TEMPLATE_LABEL})")
    potx = output_dir / POTX_FILENAME
    potx.write_bytes(to_potx(blob))
    click.echo(
        f"output: {potx} (PowerPointテンプレート。Officeのテンプレートフォルダへ置くと選べる)"
    )
    return 0


@click.command()
@click.option(
    "--output-dir",
    "output_dir",
    default=DEFAULT_OUTPUT_DIR,
    show_default=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="Directory to write the generated PowerPoint template into.",
)
def main(output_dir: Path) -> None:
    sys.exit(run(output_dir))


if __name__ == "__main__":
    main()
