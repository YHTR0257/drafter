---
name: draw-diagram
description: 論文用の概念図をdraw.ioまたはPlantUMLで作成し、`task generate:fig`でSVG／PNG／PDFへ出力して確認する。形式の選択、出力名の指定、日本語・解像度の確認までを行う。論文の図を新規作成・更新するときに使う。
---

# /draw-diagram — 概念図の作成規約

ソースは `FIGURES_DIR`（`.env`。省略時は `figures/`）の `<図名>/` に置く（既定の `figures/` は `.gitignore` 対象で、コミットされない）。
出力名はソース内に書き、Taskには入力パスだけを渡す。
詳細は `docs/operations/figures.md`。
解析リポジトリのプロットから組む結果図はcompose-figureに従う。Pythonで描く図はplot-figureに従う。

## 1. 形式を選ぶ

| 図の内容 | 形式 | 理由 |
|---|---|---|
| 配置・色・自由な構図が要る概念図 | draw.io（`.drawio`） | 位置を手で決められる |
| シーケンス・クラス・状態・アクティビティなど構造が決まった図 | PlantUML（`.puml`） | テキストで差分管理できる |
| 掲載先がPPTX／100%で貼る論文図 | PNG出力 | draw.ioは3倍・216dpi（1単位 = 1pt）、PlantUMLは300dpiで書き出す |
| 掲載先がLaTeX／DOCX | SVGまたはPDF | ベクターで拡大に強い |

## 2. 事前確認

- `drawio --version`、`plantuml -version`が実行できる。なければ `task setup os=<macos|wsl>` の案内に従う。
- 既存の `figures/` の図と配色・フォント・用語を揃える。

## 3. 作成する

- 出力名の指定は1ファイルにつき固定の書式で行う。出力先は `FIGURES_DIR` 配下のSVG／PNG／PDFのみ。
  - PlantUML: 先頭付近に単一行 `' output: 図名.svg`。
  - draw.io: ページの空白をクリックし、Edit Dataで `output` を追加する。複数ページは各ページに別名を指定する。
- 日本語を含む図は、フォントを指定する（PlantUMLは `skinparam defaultFontName "Hiragino Sans"` など、環境にあるフォント）。
- 1図1メッセージにする。要素は、本文で参照するものに絞る。
- 解析の全体像は、手順のflowchartではなく四角で囲んだ区画で示す。比べる系をスイムレーン状に並べ、
  共通の手順と評価指標へ合流させる。個々の計算手順はflowchartにする。
- 100%で貼る図は、draw.ioの1単位 = 1ptで設計する。ページを本文領域（既定438 × 600）以内に収め、
  ラベル・凡例は文字サイズ10にする。超えると`task generate:fig`が警告する。

## 4. 生成して確認する

```bash
task generate:fig path=figures/<図名>/<ソース>
```

- 出力ファイルが指定の場所にあること。
- 日本語が欠落・文字化けしていない（SVGは `grep` で文字列を確認し、PNGは開いて目視する）。
- 掲載先に必要な解像度（PNGは `file` で幅×高さを確認する）。100%で貼る図は、寸法の警告が出ていない。
- 本文のラベル・用語と図の用語が一致している。

## 5. 完了前の確認

- [ ] ソースと出力が `FIGURES_DIR`（既定は `figures/`）配下にある
- [ ] 出力名がソース内に1つだけ指定されている
- [ ] 日本語が正しく出力されている
- [ ] 掲載先に合う形式・解像度である
- [ ] 実行したコマンドと確認結果を報告に書いた（未確認の項目は理由を書く）
