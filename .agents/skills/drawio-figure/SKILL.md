---
name: drawio-figure
description: `.drawio` の図を作り始めるときに使う(寸法・出力の規約は compose-figure・draw-diagram に従う)。保存したテンプレート(条件の比較の格子・写真パネルと(a)(b)・概念図の白紙)とフォント設定(style.json)から `.drawio` を作り、`figures/<名前>/` に置く。「図にして」「並べて比較して」「スケールバーを付けて図にして」「draw.ioで書いて」と頼まれたときに使う。
---

# /drawio-figure — テンプレートから図を作る

## 1. テンプレートを選ぶ

| 図の内容 | 指定 | テンプレート |
|---|---|---|
| 条件(行×列)ごとの画像を比べる。色の目盛り・共通のスケールバー | `grid` | `templates/condition-grid.drawio` |
| 写真を並べて (a)(b)… とスケールバーを付ける | `photo` | `templates/photo-panel.drawio` |
| 概念図を手で描く | `blank` | `templates/concept.drawio` |

格子と写真パネルの書式は、研究室の修論の図(条件を並べた断面図・BSE 像)を手本にした。

## 2. 作る

指定の JSON は、作り直せるように `figures/<名前>/spec.json` に残す。画像のパスは JSON からの相対か絶対。

```json
{"name": "meltpool_compare", "col_title": "Ring index", "row_title": "Alloy",
 "cols": ["0", "6"], "rows": ["IN718", "IN738"],
 "images": [["a.png", "b.png"], ["c.png", "d.png"]],
 "colorbar": {"title": "Temperature [K]", "image": "bar.png", "ticks": [["273", 0], ["2273", 1]]},
 "scalebar": {"label": "100 µm", "fraction": 0.25}}
```

```json
{"name": "bead_photos", "columns": 1,
 "panels": [{"image": "a.png", "scalebar": {"label": "1 mm", "px": 1783}}]}
```

```bash
uv run --script .agents/skills/drawio-figure/scripts/make_figure.py grid spec.json
uv run --script .agents/skills/drawio-figure/scripts/make_figure.py photo spec.json
uv run --script .agents/skills/drawio-figure/scripts/make_figure.py blank <図の名前>
```

- 画像の切り出し・回転はスクリプトに任せ、値を指定に残す(手で切った画像を渡さない)。
  `grid` の画像は `{"file": "a.png", "crop": [x, y, 幅, 高さ], "rotate": 90, "px_per_mm": 1783, "note": "..."}`、
  `photo` はパネルに同じキーを足す。`crop` は回転前の元画像の画素、`rotate` は反時計回り。文字列だけの指定もそのまま使える。
- `grid`・`photo` は、図と同じ場所に `metadata.json`(元画像とハッシュ・切り出し範囲・回転・画素/mm・
  スケールバー・書式)を毎回書き出す。`--force` で上書きするので、残したいメモは指定の `note` に書く。
- 写真パネルのスケールバーは右下。対象にかかるときは `"position"` に `"bottom-left"` か、画像の下に置く `"below"` を指定する。
- 格子の画像は、同じ範囲・同じ縮尺に切りそろえてから渡す(枠に合わせて拡大・縮小するだけ)。
- 格子の行見出しは幅 40 pt。条件名が長いときは指定に `"row_header_width": 80` のように足す。
- 日本語が1字でもあるセルは、英数字も日本語フォントになる。
- `colorbar.image` は横向き(左が小さい値)の帯の画像。縦の帯は90度回してから渡す。
- スケールの長さは、元データで確かめた値だけを書く。推測しない。
- 同じ名前があれば止まる。作り直すときだけ `--force`。

### 単一トラックの表面写真を比べる図の既定(2026-12-23 の指示)

- 溶融池の長さ方向の中央部だけを切り出す(始端・終端を入れない)。元画像に焼き込んだスケールバーは入れない。
- 切り出しは正方形。溶融池の中心を画像の左右の中央に合わせる(元画像で溶融池の両端を読み、中点を `crop` の中心にする)。
- 8枚など比べる画像は、すべて同じ実寸(mm)で切る。元画像の余白が足りない画像があれば、全部の切り出しを小さくする。
- 走査方向は縦(下から上)。横向きの元画像は `"rotate": 90`。向きが推定なら `note` に書く。
- リングの index ごとに図を分ける。横軸は走査速度(左が小)、縦軸は出力(下が小)。
- スケールバーは黒。長さは指定に従う(この比較では 250 µm)。
- 切り出しの位置と根拠は `spec.json` の `note` に残す。

## 3. 書式を変える

- フォント・文字サイズ・線の太さ・幅・色は `style.json` で決める。
- 作ったあと手で直した図には、`make_figure.py restyle <図.drawio>` で書式を当て直す。
  `--force` で作り直すと、手直しは消える。
- 塗り・背景は、テンプレートを draw.io で開き、見本のセル(id が `p-` で始まる)の
  書式を直す。セルを消して描き直すと id が変わり、使えなくなる。非圧縮で保存する。
- 図の題は画像に入れない(本文側のキャプションで付ける)。

## 4. 出力と確認

```bash
task generate:fig path=figures/<名前>/<名前>.drawio
```

- PNG を開き、指定のフォントで表示され、文字の重なり・切れがないことを見る。
- draw.io がなくて開けないときは、表示は未確認と報告する。
- 寸法・文字の規約は compose-figure・draw-diagram と同じ(幅434 pt)。文字は 12 pt にそろえる(compose-figure・draw-diagram の 10 pt・8 pt より、この指定を優先する)。
  日本語のフォントだけは、Windows 用に `style.json` の指定を使う。
