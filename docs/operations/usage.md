# 使い方

定義元: [Taskの配線](../../tools/go-task/README.md)、[CLI](../../src/drafter/cli.py)。
初回準備は[セットアップ](setup.md)、設定値は[設定](configuration.md)、
失敗時は[トラブルシューティング](troubleshooting.md)を参照する。

論文名`<paper>`は`PAPERS_DIR`直下のディレクトリ名。日本語・空白を含められる。
コマンドはリポジトリルートで実行する。

## Phase 1: 論文を作る

### STEP 1: 雛形を作成する

```bash
task create:paper paper='日本語の 論文名'
```

出力: `<PAPERS_DIR>/<paper>/`に`main.tex`、`sections/`（5章）、`paper.yml`、`.latexmkrc`。
既存ディレクトリは上書きせず、エラーで終了する。
確認事項: `main.tex`のフォント指定が`Path=/usr/share/fonts/ms-fonts/`であること。

## Phase 2: 書いて整える

### STEP 1: 章を書く

`sections/*.tex`を編集する。共有文献は`BIB_DIR`の`*.bib`を参照する。
図は[図の生成](figures.md)で`FIGURES_DIR`（既定は`figures/`）へ出力し、`\includegraphics`で参照する。
概念図（draw.io／PlantUML）の作成手順はskill `draw-diagram`にある。

### STEP 2: lintを実行する

```bash
task lint paper='日本語の 論文名'
```

入力: `main.tex`と`\input`で読む章。TeXを整形し、Pandoc互換を検査する。
**入力ファイルを書き換える**（行末の空白除去、連続空行の正規化、和文約物の正規化）。
実行前にバージョン管理かバックアップを用意する。
確認事項: `format: ...`と`lint: OK`が表示されること。`compile`は常にlintを先に実行する
（`skip_lint=1`で省略）。

## Phase 3: 出力する

### STEP 1: PDFを生成する

```bash
task compile:pdf paper='日本語の 論文名'
```

出力: `<paper>/dist/main.pdf`（`main_tex`の名前に従う）。LuaLaTeX／latexmkで生成する。
確認事項: `Latexmk: ... up-to-date`または成功で終了し、PDFにフォントと参考文献が反映されること。

### STEP 2: DOCXを生成する

```bash
task compile:docx paper='日本語の 論文名'                  # 既定: article
task compile:docx paper='日本語の 論文名' format=short     # article | short | review
```

出力: `<paper>/dist/main.docx`。体裁ごとのWordテンプレートを`--reference-doc`に使う。

| format | 体裁 |
|---|---|
| `article` | 1段組、章節項の4階層、章ごとに改ページ |
| `short` | 2段組、10.5pt、章節の2階層、改ページなし |
| `review` | 1段組、行間2行、章見出しのみ、行番号あり |

体裁を変えても出力名は同じ`main.docx`で、上書きされる。並列実行しない。
テンプレートがなければ自動生成する。再生成は`task compile:templates`（図表用PPTXテンプレートも同時に生成する）。
確認事項: `output: dist/main.docx`が表示されること。

図表用PPTXテンプレート（`thesis-paper-template.pptx`）の仕様:

- サイズ: A4縦（PowerPointのA4プリセット190.5×275.2mm。実A4と比率が僅かに異なる）。
- 余白: 各辺30mm。図表の配置領域は130.5×215.2mm。
- レイアウト: 空白の「図表」1つのみ。タイトル・フッター・ロゴ・装飾なし。
- フォント: Times New Roman、日本語はMS P ゴシック。
- 配色: 研究室の発表用テンプレート（koizumilab-presen）のテーマ配色。値は`pptx_template.py`の定数。
- 配置: 図は配置領域の水平・垂直とも中央に置き、1図につきPNGは1枚。縦横比を保って領域内で最大にする
  （`fit_centered`。キャプション領域は下端から差し引く）。

## Phase 4: 校閲する

### STEP 1: LLMを設定する

`config/drafter.yaml.example`を`config/drafter.yaml`へコピーして編集し、
APIキーは環境変数`DRAFTER_API_KEY`（`.env`）に置く。詳細は[設定](configuration.md)。

### STEP 2: reviewを実行する

```bash
task review paper='日本語の 論文名'
```

出力: `<paper>/dist/review-report.md`。章ごとの規則は`templates/rules/*.yaml`。
確認事項: レポートが生成されること。外部のLLM APIが必要で、本書では実行を検証していない。

## 実行の流れ

| 目的 | タスク | 出力 |
|---|---|---|
| 雛形の作成 | `create:paper` | `<PAPERS_DIR>/<paper>/` |
| 整形・検査 | `lint` | 入力ファイルを更新 |
| PDF | `compile:pdf` | `dist/main.pdf` |
| DOCX | `compile:docx` | `dist/main.docx` |
| 校閲 | `review` | `dist/review-report.md` |
| 図 | `generate:fig` | `FIGURES_DIR`配下の指定先 |
| Wordテンプレート | `compile:templates` | `templates/msword/` |
| 図表用PPTXテンプレート | `compile:templates` | `templates/pptx/thesis-paper-template.pptx` |

一覧は`task --list`、変数は`task help`で確認できる。
各タスクは、実行前に`task setup`の完了を検証する（不足があれば列挙して止まる）。
[Task配線](../../tools/go-task/README.md)の事前検証を参照。
