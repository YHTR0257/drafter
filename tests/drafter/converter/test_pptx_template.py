"""図表用 PPTX テンプレート: サイズ・余白・レイアウト・フォント・配色。"""

import io
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest
from click.testing import CliRunner
from pptx import Presentation

from drafter import cli
from drafter.converter import pptx_template
from drafter.converter.pptx_template import (
    EAST_ASIAN_FONT,
    LATIN_FONT,
    LAYOUT_NAME,
    MARGIN_EMU,
    MARGIN_MM,
    SLIDE_HEIGHT_EMU,
    SLIDE_WIDTH_EMU,
    TEMPLATE_FILENAME,
    THEME_COLORS,
    Area,
    build_template,
    figure_area,
    fit_centered,
)

A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


@pytest.fixture(scope="module")
def blob() -> bytes:
    return build_template()


def _read(blob: bytes, name: str) -> str:
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        return archive.read(name).decode("utf-8")


def test_slide_is_a4_portrait(blob: bytes) -> None:
    presentation = Presentation(io.BytesIO(blob))
    assert (presentation.slide_width, presentation.slide_height) == (6858000, 9906000)
    assert presentation.slide_width < presentation.slide_height
    assert re.search(
        r'<p:sldSz cx="6858000" cy="9906000" type="A4"/>', _read(blob, "ppt/presentation.xml")
    )


def test_single_blank_layout_without_placeholders(blob: bytes) -> None:
    presentation = Presentation(io.BytesIO(blob))
    layouts = list(presentation.slide_layouts)
    assert [layout.name for layout in layouts] == [LAYOUT_NAME]
    assert len(layouts[0].placeholders) == 0
    assert len(layouts[0].shapes) == 0
    assert len(presentation.slide_master.shapes) == 0
    assert len(presentation.slide_master.placeholders) == 0
    assert len(presentation.slides) == 0


def test_default_template_leftovers_are_removed(blob: bytes) -> None:
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        names = archive.namelist()
    assert not any("thumbnail" in name or "printerSettings" in name for name in names)
    assert sum(name.startswith("ppt/slideLayouts/slideLayout") for name in names) == 1


def test_theme_fonts_are_times_and_ms_pgothic(blob: bytes) -> None:
    root = ET.fromstring(_read(blob, "ppt/theme/theme1.xml").encode("utf-8"))
    fonts = root.find(f"{A_NS}themeElements/{A_NS}fontScheme")
    assert fonts is not None
    for kind in ("majorFont", "minorFont"):
        font = fonts.find(f"{A_NS}{kind}")
        assert font is not None
        latin = font.find(f"{A_NS}latin")
        east_asian = font.find(f"{A_NS}ea")
        assert latin is not None and east_asian is not None
        assert latin.get("typeface") == LATIN_FONT
        assert east_asian.get("typeface") == EAST_ASIAN_FONT
        jpan = [f for f in font.findall(f"{A_NS}font") if f.get("script") == "Jpan"]
        assert [f.get("typeface") for f in jpan] == [EAST_ASIAN_FONT]


def test_theme_colors_match_drafter_scheme(blob: bytes) -> None:
    root = ET.fromstring(_read(blob, "ppt/theme/theme1.xml").encode("utf-8"))
    scheme = root.find(f"{A_NS}themeElements/{A_NS}clrScheme")
    assert scheme is not None
    assert scheme.get("name") == "Drafter"
    colors = [(child.tag.removeprefix(A_NS), child[0].get("val")) for child in scheme]
    assert colors == list(THEME_COLORS)
    assert len(colors) == 12
    assert dict(colors)["accent1"] == "237D80"


def test_figure_area_is_inside_margins() -> None:
    area = figure_area()
    assert MARGIN_MM == 30
    assert MARGIN_EMU == 30 * 36000
    assert (area.left, area.top) == (MARGIN_EMU, MARGIN_EMU)
    assert area.width == SLIDE_WIDTH_EMU - 2 * MARGIN_EMU
    assert area.height == SLIDE_HEIGHT_EMU - 2 * MARGIN_EMU
    assert area.left + area.width == SLIDE_WIDTH_EMU - MARGIN_EMU
    assert area.top + area.height == SLIDE_HEIGHT_EMU - MARGIN_EMU


def test_run_writes_the_template(tmp_path: Path) -> None:
    assert pptx_template.run(tmp_path / "pptx") == 0
    output = tmp_path / "pptx" / TEMPLATE_FILENAME
    assert output.is_file()
    assert Presentation(str(output)).slide_width == SLIDE_WIDTH_EMU


def test_templates_command_writes_word_and_pptx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DRAFTER_IN_CONTAINER", "1")
    monkeypatch.setattr(cli, "generate_templates", lambda output_dir: 0)
    result = CliRunner().invoke(
        cli.main,
        [
            "templates",
            "--output-dir",
            str(tmp_path / "word"),
            "--pptx-output-dir",
            str(tmp_path / "p"),
        ],
    )
    assert result.exit_code == 0, result.output
    assert f"output: {tmp_path / 'p' / TEMPLATE_FILENAME}" in result.output
    assert (tmp_path / "p" / TEMPLATE_FILENAME).is_file()


AREA = Area(left=1_000_000, top=2_000_000, width=4_000_000, height=6_000_000)


def _margins(placed: Area, area: Area, caption_height: int = 0) -> tuple[int, int, int, int]:
    return (
        placed.left - area.left,
        area.left + area.width - (placed.left + placed.width),
        placed.top - area.top,
        area.top + area.height - caption_height - (placed.top + placed.height),
    )


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        ((2000, 1000), (4_000_000, 2_000_000)),  # 横長: 幅いっぱい
        ((1000, 2000), (3_000_000, 6_000_000)),  # 縦長: 高さいっぱい
        ((1500, 1500), (4_000_000, 4_000_000)),  # 正方形: 幅で制約
    ],
)
def test_fit_centered_maximizes_and_centers(
    size: tuple[int, int], expected: tuple[int, int]
) -> None:
    placed = fit_centered(*size, AREA)
    assert (placed.width, placed.height) == expected
    left, right, top, bottom = _margins(placed, AREA)
    assert left == right >= 0
    assert top == bottom >= 0
    assert (left == 0) or (top == 0)  # 少なくとも1方向は領域いっぱい


def test_fit_centered_keeps_aspect_ratio() -> None:
    placed = fit_centered(1920, 1080, AREA)
    assert placed.width / placed.height == pytest.approx(1920 / 1080, rel=1e-5)
    assert placed.width <= AREA.width and placed.height <= AREA.height


def test_fit_centered_upscales_small_images_by_default() -> None:
    placed = fit_centered(100, 50, AREA)
    assert placed.width == AREA.width


def test_fit_centered_without_upscale_keeps_small_images_and_centers() -> None:
    placed = fit_centered(1_000_000, 500_000, AREA, allow_upscale=False)
    assert (placed.width, placed.height) == (1_000_000, 500_000)
    left, right, top, bottom = _margins(placed, AREA)
    assert left == right and top == bottom


def test_fit_centered_without_upscale_still_shrinks_large_images() -> None:
    placed = fit_centered(8_000_000, 4_000_000, AREA, allow_upscale=False)
    assert (placed.width, placed.height) == (4_000_000, 2_000_000)


def test_fit_centered_converts_pixels_with_emu_per_unit() -> None:
    # 300dpi の 600x300px は 2x1 インチ = 1828800x914400 EMU（拡大しない）
    placed = fit_centered(600, 300, AREA, allow_upscale=False, emu_per_unit=914400 / 300)
    assert (placed.width, placed.height) == (1_828_800, 914_400)


def test_fit_centered_reserves_caption_area() -> None:
    caption = 800_000
    placed = fit_centered(1000, 2000, AREA, caption_height=caption)
    assert placed.height == AREA.height - caption
    assert placed.top + placed.height <= AREA.top + AREA.height - caption
    left, right, top, bottom = _margins(placed, AREA, caption)
    assert left == right and top == bottom == 0


def test_fit_centered_centers_inside_the_area_below_the_caption_strip() -> None:
    caption = 1_000_000
    placed = fit_centered(2000, 1000, AREA, caption_height=caption)
    left, right, top, bottom = _margins(placed, AREA, caption)
    assert left == right and top == bottom > 0


def test_fit_centered_equal_margins_even_with_odd_differences() -> None:
    placed = fit_centered(3, 7, Area(0, 0, 1001, 2003))
    left, right, top, bottom = _margins(placed, Area(0, 0, 1001, 2003))
    assert left == right and top == bottom


def test_fit_centered_defaults_to_the_figure_area() -> None:
    area = figure_area()
    placed = fit_centered(1, 1)
    assert placed.width == placed.height == area.width
    assert placed.left == area.left


@pytest.mark.parametrize(
    "kwargs",
    [
        {"image_width": 0, "image_height": 10},
        {"image_width": 10, "image_height": -1},
        {"image_width": 10, "image_height": 10, "area": Area(0, 0, 0, 100)},
        {"image_width": 10, "image_height": 10, "area": Area(0, 0, 100, -5)},
        {"image_width": 10, "image_height": 10, "emu_per_unit": 0},
        {"image_width": 10, "image_height": 10, "caption_height": -1},
        {"image_width": 10, "image_height": 10, "area": AREA, "caption_height": AREA.height},
    ],
)
def test_fit_centered_rejects_invalid_sizes(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        fit_centered(**kwargs)  # type: ignore[arg-type]


def test_to_potx_changes_only_the_main_content_type() -> None:
    source = pptx_template.build_template()
    potx = pptx_template.to_potx(source)
    a, b = zipfile.ZipFile(io.BytesIO(source)), zipfile.ZipFile(io.BytesIO(potx))
    assert a.namelist() == b.namelist()
    types = b.read("[Content_Types].xml").decode()
    assert "presentationml.template.main+xml" in types
    assert "presentationml.presentation.main+xml" not in types
    changed = [n for n in a.namelist() if a.read(n) != b.read(n)]
    assert changed == ["[Content_Types].xml"]


def test_run_writes_pptx_and_potx(tmp_path: Path) -> None:
    assert pptx_template.run(tmp_path) == 0
    assert (tmp_path / pptx_template.TEMPLATE_FILENAME).is_file()
    assert (tmp_path / pptx_template.POTX_FILENAME).is_file()
