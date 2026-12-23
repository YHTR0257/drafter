# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10"]
# ///
"""テンプレート(.drawio)の見本セルの書式を使って、図の .drawio を作る。"""

import argparse
import base64
import copy
import hashlib
import io
import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from typing import Any

from PIL import Image

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[2]
STYLE = json.loads((SKILL / "style.json").read_text(encoding="utf-8"))
JAPANESE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef]")
TEMPLATES = {"grid": "condition-grid", "photo": "photo-panel", "blank": "concept"}


def figures_dir() -> Path:
    value = os.environ.get("FIGURES_DIR", "")
    env = REPO / ".env"
    if not value and env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("FIGURES_DIR="):
                value = line.split("=", 1)[1].strip().strip("'\"")
    return Path(value) if value else REPO / "figures"


def styled(style: str, value: str) -> str:
    """フォントと色を style.json の値にそろえる。文字サイズは小・標準の2種類。"""
    pairs = dict(p.split("=", 1) if "=" in p else (p, "") for p in style.split(";") if p)
    if "strokeWidth" in pairs:
        pairs["strokeWidth"] = str(STYLE["line_width"])
    if value and "fontSize" not in pairs:
        pairs["fontSize"] = str(STYLE["size_label"])
    if "fontSize" in pairs:
        small = float(pairs["fontSize"]) < STYLE["size_label"]
        pairs["fontSize"] = str(STYLE["size_small" if small else "size_label"])
        key = "font_japanese" if JAPANESE.search(value) else "font_latin"
        pairs["fontFamily"] = STYLE[key]
        pairs["fontColor"] = STYLE["color"]
    return "".join(f"{k}={v};" if v else f"{k};" for k, v in pairs.items())


def load(entry: str | dict[str, Any], base: Path, key: str) -> tuple[Image.Image, dict[str, Any]]:
    """画像を開き、crop(元画像の画素)→ rotate(反時計回り)の順で処理して記録を返す。"""
    item: dict[str, Any] = {key: entry} if isinstance(entry, str) else entry
    path = base / item[key]
    image: Image.Image = Image.open(path)
    record: dict[str, Any] = {
        "source": str(path.resolve()),
        "source_size_px": list(image.size),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }
    if "crop" in item:
        x, y, w, h = item["crop"]
        if min(x, y) < 0 or min(w, h) <= 0 or x + w > image.width or y + h > image.height:
            raise SystemExit(f"{path}: crop {item['crop']} が画像の外に出ています。")
        image = image.crop((x, y, x + w, y + h))
        record["crop_xywh_px"] = [x, y, w, h]
        if "px_per_mm" in item:
            scale = item["px_per_mm"]
            record["crop_size_mm"] = [round(w / scale, 4), round(h / scale, 4)]
    if item.get("rotate"):
        image = image.rotate(item["rotate"], expand=True)
        record["rotate_ccw_deg"] = item["rotate"]
    record.update({k: item[k] for k in ("px_per_mm", "note") if k in item})
    return image, record


class Figure:
    def __init__(self, kind: str, name: str) -> None:
        path = SKILL / "templates" / f"{TEMPLATES[kind]}.drawio"
        self.tree = ET.parse(path)
        root = self.tree.find(".//root")
        if root is None:
            raise SystemExit(f"{path}: 非圧縮の draw.io XML で保存してください。")
        self.root = root
        self.protos = {c.get("id", "")[2:]: c for c in root if c.get("id", "").startswith("p-")}
        self.name = name
        self.count = 0
        self.records: list[dict[str, Any]] = []
        page = root.find("object[@id='0']")
        if page is None:
            raise SystemExit(f"{path}: ページのデータ output がありません。")
        page.set("output", f"{name}.png")

    def clear(self) -> None:
        """見本を消す。書式は self.protos に残る。"""
        for cell in list(self.root):
            if cell.get("id") not in ("0", "1"):
                self.root.remove(cell)

    def add(
        self, proto: str, x: float, y: float, w: float, h: float, value: str = "", extra: str = ""
    ) -> None:
        if proto not in self.protos:
            raise SystemExit(f"テンプレートに見本セル p-{proto} がありません。")
        cell = copy.deepcopy(self.protos[proto])
        self.count += 1
        cell.set("id", f"c{self.count}")
        cell.set("value", value)
        cell.set("style", styled(cell.get("style", "") + extra, value))
        geometry = cell.find("mxGeometry")
        if geometry is None:
            raise SystemExit(f"見本セル p-{proto} に位置がありません。")
        for key, number in zip(("x", "y", "width", "height"), (x, y, w, h), strict=True):
            geometry.set(key, f"{number:.2f}")
        self.root.append(cell)

    def image(self, image: Image.Image, x: float, y: float, w: float, h: float) -> None:
        width = min(image.width, round(w * STYLE["image_scale"]))
        small = image.convert("RGB").resize(
            (width, round(width * image.height / image.width)), Image.Resampling.LANCZOS
        )
        buffer = io.BytesIO()
        small.save(buffer, "PNG")
        data = base64.b64encode(buffer.getvalue()).decode()
        # style の区切りが ; なので、data URI に ;base64 は付けない
        self.add("image", x, y, w, h, extra=f"image=data:image/png,{data};")

    def scalebar(self, right: float, bottom: float, length: float, label: str) -> None:
        width = max(length, STYLE["size_small"] * 4.0)
        text = STYLE["size_small"] + 2
        left = right - width - 4
        self.add("scale-bg", left, bottom - text - 6, width + 4, text + 6)
        self.add("scale-bar", left + 2 + (width - length) / 2, bottom - 4, length, 2)
        self.add("scale-text", left + 2, bottom - text - 5, width, text, label)

    def save(self, height: float, force: bool) -> Path:
        if height > STYLE["page_max_height"]:
            raise SystemExit(f"高さ {height:.0f} pt が上限を超えます。行や列を分けてください。")
        out = figures_dir() / self.name / f"{self.name}.drawio"
        if out.exists() and not force:
            raise SystemExit(f"{out} はすでにあります。上書きは --force。")
        out.parent.mkdir(parents=True, exist_ok=True)
        self.tree.write(out, encoding="utf-8")
        return out

    def write_metadata(self, out: Path, kind: str, spec: dict[str, Any]) -> None:
        """切り出しなどの記録を、図と同じ場所の metadata.json に書く。"""
        data = {
            "figure": out.name,
            "kind": kind,
            "created": date.today().isoformat(),
            "note": spec.get("note", ""),
            "scalebar": spec.get("scalebar"),
            "style": STYLE,
            "images": self.records,
        }
        text = json.dumps(data, ensure_ascii=False, indent=2)
        (out.parent / "metadata.json").write_text(text + "\n", encoding="utf-8")


def grid(figure: Figure, spec: dict[str, Any], base: Path) -> float:
    cols, rows = spec["cols"], spec["rows"]
    loaded = [[load(entry, base, "file") for entry in row] for row in spec["images"]]
    images = [[image for image, _ in row] for row in loaded]
    if len(images) != len(rows) or any(len(row) != len(cols) for row in images):
        raise SystemExit("images は rows × cols の数にしてください。")
    ratio = images[0][0].height / images[0][0].width
    if any(abs(i.height / i.width / ratio - 1) > 0.01 for row in images for i in row):
        raise SystemExit("格子の画像は、同じ範囲・同じ縦横比に切りそろえてください。")
    left_title = 14 if spec.get("row_title") else 0
    left = left_title + spec.get("row_header_width", 40)
    top_title = 14 if spec.get("col_title") else 0
    top = top_title + 16
    w = (STYLE["page_width"] - left) / len(cols)
    h = w * images[0][0].height / images[0][0].width
    figure.clear()
    if top_title:
        figure.add("header", left, 0, w * len(cols), top_title, spec["col_title"])
    if left_title:
        figure.add("vheader", 0, top, left_title, h * len(rows), spec["row_title"])
    for j, label in enumerate(cols):
        figure.add("header", left + j * w, top_title, w, 16, label)
    for i, label in enumerate(rows):
        y = top + i * h
        figure.add("header", left_title, y, left - left_title, h, label)
        for j, image in enumerate(images[i]):
            x = left + j * w
            fit = min(w / image.width, h / image.height)
            iw, ih = image.width * fit, image.height * fit
            figure.image(image, x + (w - iw) / 2, y + (h - ih) / 2, iw, ih)
            figure.records.append({"row": label, "col": cols[j], **loaded[i][j][1]})
            figure.add("frame", x, y, w, h)
    bottom = top + h * len(rows)
    bar = spec.get("colorbar")
    if bar:
        figure.add("tick", 0, bottom + 4, 150, 11, bar["title"])
        figure.image(Image.open(base / bar["image"]), 12, bottom + 17, 150, 8)
        for label, position in bar["ticks"]:  # position: 0 が左端、1 が右端
            figure.add("tick", 12 + 150 * position - 18, bottom + 26, 36, 10, label)
    scale = spec.get("scalebar")
    if scale:  # fraction: バーの長さ ÷ 画像1枚の横幅
        figure.scalebar(STYLE["page_width"], bottom + 24, w * scale["fraction"], scale["label"])
    return float(bottom + (38 if bar else 26 if scale else 0))


def photo(figure: Figure, spec: dict[str, Any], base: Path) -> float:
    panels, columns, gap = spec["panels"], spec.get("columns", 1), 3
    w = (STYLE["page_width"] - gap * (columns - 1)) / columns
    figure.clear()
    y = 0.0
    for start in range(0, len(panels), columns):
        row_height = 0.0
        for j, panel in enumerate(panels[start : start + columns]):
            image, record = load(panel, base, "image")
            x, h = j * (w + gap), w * image.height / image.width
            figure.image(image, x, y, w, h)
            label = panel.get("label", f"({chr(ord('a') + start + j)})")
            figure.add("panel-label", x + 2, y + 2, max(18, 6 * len(label)), 13, label)
            figure.records.append({"panel": label, **record, "scalebar": panel.get("scalebar")})
            scale = panel.get("scalebar")
            if scale:  # px: 元の画像でのバーの長さ(画素)
                length = scale["px"] * w / image.width
                position = scale.get("position", "bottom-right")
                right, bottom = x + w - 2, y + h - 2
                if position == "bottom-left":
                    right = x + max(length, 40.0) + 6
                elif position == "below":
                    bottom, h = y + h + 18, h + 18
                figure.scalebar(right, bottom, length, scale["label"])
            row_height = max(row_height, h)
        y += row_height + gap
    return float(y - gap)


def restyle(path: Path) -> None:
    """手で直した図に、位置と中身を変えずに style.json の書式を当てる。"""
    tree = ET.parse(path)
    cells = list(tree.iter("mxCell"))
    if not cells:
        raise SystemExit(f"{path}: 非圧縮の draw.io XML で保存してください。")
    values = {o.find("mxCell"): o.get("label", "") for o in tree.iter("object")}
    for cell in cells:
        value = cell.get("value") or values.get(cell, "")
        if cell.get("style"):
            cell.set("style", styled(cell.get("style", ""), value))
        if "<font" in value or "font-" in value:
            print(f"文字の中の書式は手で直してください: {value}")
    tree.write(path, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=sorted([*TEMPLATES, "restyle"]))
    parser.add_argument(
        "source", help="grid・photo は指定の JSON、blank は図の名前、restyle は .drawio"
    )
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.kind == "restyle":
        restyle(Path(args.source))
        return
    if args.kind == "blank":
        figure, height = Figure("blank", args.source), 0.0
        for cell in figure.root.iter("mxCell"):
            if cell.get("style"):
                cell.set("style", styled(cell.get("style", ""), cell.get("value", "")))
    else:
        path = Path(args.source)
        spec = json.loads(path.read_text(encoding="utf-8"))
        figure = Figure(args.kind, spec["name"])
        height = (grid if args.kind == "grid" else photo)(figure, spec, path.parent)
    out = figure.save(height, args.force)
    if args.kind != "blank":
        figure.write_metadata(out, args.kind, spec)
    print(out)


if __name__ == "__main__":
    main()
