"""PPTX／POTX のパッケージ整合: PowerPoint が開けない原因になる欠陥を検出する。"""

import io
import posixpath
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from PIL import Image

from drafter.converter.pptx_figures import build_deck
from drafter.converter.pptx_template import build_template, to_potx
from drafter.converter.thesis_paper import Float, number_floats

CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def _deck(tmp_path: Path) -> bytes:
    image = tmp_path / "f.png"
    Image.new("RGB", (60, 30), "teal").save(image)
    figure = Float("figure", 0, None, "caption", 0, 0, image="f")
    table = Float("table", 0, None, "table caption", 1, 1, rows=[["a", "b"], ["c", "d"]])
    floats = [figure, table]
    number_floats(floats)
    blob, problems = build_deck(floats, {0: image})
    assert problems == []
    return blob


def _problems(blob: bytes) -> list[str]:
    """パッケージの欠陥を文字列で返す（空なら問題なし）。"""
    found: list[str] = []
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        names = archive.namelist()
        if names[0] != "[Content_Types].xml":
            found.append(f"first entry is {names[0]}, not [Content_Types].xml")
        if len(names) != len(set(names)):
            found.append("duplicate zip entries")
        types = ET.fromstring(archive.read("[Content_Types].xml"))
        defaults = {d.get("Extension", "").lower() for d in types.findall(f"{CT}Default")}
        overrides = {o.get("PartName", "") for o in types.findall(f"{CT}Override")}
        found.extend(
            f"override for a missing part {name}"
            for name in sorted(overrides)
            if name.lstrip("/") not in names
        )
        referenced: set[str] = set()
        for name in names:
            if name.endswith((".xml", ".rels")):
                ET.fromstring(archive.read(name))  # well-formed
            has_type = f"/{name}" in overrides or name.rsplit(".", 1)[-1].lower() in defaults
            if name != "[Content_Types].xml" and not has_type:
                found.append(f"no content type for {name}")
            if not name.endswith(".rels"):
                continue
            base = posixpath.dirname(posixpath.dirname(name))
            for rel in ET.fromstring(archive.read(name)):
                if rel.get("TargetMode") == "External":
                    continue
                target = rel.get("Target", "")
                path = (
                    target.lstrip("/")
                    if target.startswith("/")
                    else posixpath.normpath(posixpath.join(base, target))
                )
                referenced.add(path)
                if path not in names:
                    found.append(f"{name} points to a missing part {target}")
        found.extend(
            f"orphan part {name}"
            for name in names
            if not name.endswith(".rels")
            and name != "[Content_Types].xml"
            and name not in referenced
        )
    return found


def test_template_pptx_is_a_consistent_package() -> None:
    assert _problems(build_template()) == []


def test_template_potx_is_a_consistent_package() -> None:
    assert _problems(to_potx(build_template())) == []


def test_figure_deck_is_a_consistent_package(tmp_path: Path) -> None:
    assert _problems(_deck(tmp_path)) == []


def test_the_checker_detects_a_dangling_reference_and_an_orphan() -> None:
    source = zipfile.ZipFile(io.BytesIO(build_template()))
    broken = io.BytesIO()
    with zipfile.ZipFile(broken, "w") as out:
        for name in source.namelist():
            if name == "ppt/theme/theme1.xml":
                continue  # drop a part that is still referenced
            out.writestr(name, source.read(name))
        out.writestr("ppt/orphan.xml", "<x/>")
    found = _problems(broken.getvalue())
    assert any("missing part" in item for item in found)
    assert any("orphan part ppt/orphan.xml" in item for item in found)
