---
name: compose-figure
description: 解析リポジトリ（aniso-design・comsol-runner）が出した作図PNGをdraw.ioで論文の結果図に組み、`task generate:fig`で100%で貼れるPNGを出力する。パネル配置・軸ラベル・凡例・寸法・置き場の規約。結果の図を新規作成・更新するときに使う。概念図はdraw-diagramを使う。
---

# /compose-figure — 結果図の組み立て規約

drafterはプロットを描き直さない。解析リポジトリの出力PNGをそのまま使い、
draw.ioでパネルの配置・ラベル・凡例だけを組む。出力の手順は `docs/operations/figures.md`。

## 1. 責務を分ける

- プロットの中身（点・軸範囲・目盛り・色）は解析リポジトリの責務。drafterで作図し直さない。
- 目盛りの重なり・色分けの誤り・凡例の誤りは、解析リポジトリへ依頼する。依頼するまでの間は、
  誤りを図の `metadata.md` に書き、論文には使わない。
- 失敗を示す図（例: 剛体球の長波長法）は、見た目が悪くてもそのまま使う。

## 2. 置き場

- `FIGURES_DIR/<トピック>/[<サブトピック>/]` に1トピック1フォルダで置く。
  例: `stress-strain_vs_long-wave/rigid-connector/`、`stress-strain_vs_long-wave/elastic-sphere/`、
  `comsol-mesh-convergence/`。
- `src/<ana_id>/` に使ったPNGとlogを複製し、draw.ioには画像を埋め込む（単体で出力できる）。
- `metadata.md` に、元の解析ID・何を示す図か・所見（数値の要約）・既知の不具合を書く。
- 図のフォルダに生成用スクリプトを置かない。
- `FIGURES_DIR` は複数の論文で共有している。移動・改名の前に、全論文の `\includegraphics` を検索する。

## 3. 寸法と文字

| 項目 | 規約 |
|---|---|
| 縮尺 | draw.ioの1単位 = 1pt。論文には100%で貼る（PNGは216dpiで出力される） |
| ページ | `FIGURE_MAX_WIDTH` × `FIGURE_MAX_HEIGHT`（既定438 × 600pt）以内。縁の分、幅は434以内で組む |
| ラベル・パネル記号・凡例 | 10pt、Times New Roman（日本語はHiragino Sans） |
| 目盛りの数字 | 8pt。プロットPNGの中の文字なので、最終寸法のプロットを解析リポジトリに依頼する |

## 4. レイアウト

- 弾性定数 C11・C12・C44 は1×3、Young率 E・せん断弾性率 G・Zener比 A_Z・Poisson比 ν は2×2に並べる。
- パネル記号 (a)(b)… を各パネルの左上に太字で置く。
- 縦軸ラベルは-90°回転する。パネルの高さを超える場合は単位 `[GPa]` の前で改行する。
- topologyなど条件ごとの図は、1条件1ページにする（1ファイルの別ページ）。
  出力名は `<図名>_<種類>_<条件>.png`。

## 5. ラベル

- 記号はLaTeX（`\(C_{11}\)`）で書き、ページの数式表示（Extras > Mathematical Typesetting、`math="1"`）を有効にする。HTMLの `<sub>` は使わない。
- 書式は `\(C_{11}\) (long-wave) [GPa]`、`\(C_{11}\) (stress–strain) [GPa]`。「method」は付けない。
- 体積基準が異なる版を比べる図は、括弧に基準を入れる。例: `(stress–strain, \(V_{\mathrm{cell}}\))`、
  `(long-wave, \(V_{\mathrm{dom+sph}}\))`。基準によらない無次元量（A_Z・ν）には付けない。
- 記号は論文本文と揃える（Zener比は `A_{Z}`、力定数は `\Phi`）。

## 6. 凡例

- いずれかのパネルの軸枠の中で、点と重ならない隅に置く。(a) を優先する。
- 白塗り・細い灰色の枠にし、記号と色はプロットと一致させる（色はプロット設定または画像から取る）。
- 系列名は意味で書く。例: `Coarse (mesh 6)`・`Normal (mesh 5)`（COMSOLの既定メッシュは数字が大きいほど粗い）。
- 解析リポジトリの `_legend.png` は使わない。

## 7. 出力と確認

```bash
task generate:fig path=figures/<トピック>/<図>.drawio
```

- 寸法の警告が出ていない。
- 全ページを開き、文字の重なり・記号の表示（LaTeXとして描画）・凡例が点を隠していないことを見る。
- PNGの解像度が216dpi（`sips -g dpiWidth` またはPillowの `info["dpi"]`）。

## 8. 完了前の確認

- [ ] プロットを作図し直していない。不具合は `metadata.md` と解析リポジトリへの依頼に回した
- [ ] `src/<ana_id>/` と `metadata.md` がある
- [ ] ページが上限以内で、寸法の警告がない。PNGが216dpi
- [ ] ラベル・パネル記号・凡例が10pt、目盛りの数字が8pt
- [ ] 記号がLaTeXで描画され、本文の記号と一致している
- [ ] 凡例が軸枠の中にあり、点を隠していない
- [ ] 全ページを開いて、文字が重なっていないことを見た
- [ ] 実行したコマンドと確認結果を報告に書いた
