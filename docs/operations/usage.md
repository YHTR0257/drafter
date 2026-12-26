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
解析リポジトリのプロットから組む結果図の規約はskill `compose-figure`にある。
Pythonで描く図（Blackman図など）の規約はskill `plot-figure`にある。

### STEP 2: lintを実行する

```bash
task lint paper='日本語の 論文名'
```

入力: `main.tex`と`\input`で読む章。TeXを整形し、Pandoc互換を検査する。
100文字を超える行は、PDFとDOCXの出力が変わらない空白で折り返す。
折り返せない行は`warning: ... [line_length]`で示す（終了コードは変わらない）。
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
task compile:docx paper='日本語の 論文名' format=short     # article | short | review | thesis-paper
```

出力: `<paper>/dist/main.docx`。体裁ごとのWordテンプレートを`--reference-doc`に使う。

| format | 体裁 |
|---|---|
| `article` | 1段組、章節項の4階層、章ごとに改ページ |
| `short` | 2段組、10.5pt、章節の2階層、改ページなし |
| `review` | 1段組、行間2行、章見出しのみ、行番号あり |
| `thesis-paper` | `article`の体裁の本文DOCX（図表は除き、captionは本文に残す）と、図表PPTX |

体裁を変えても出力名は同じ`main.docx`で、上書きされる。並列実行しない。
Wordテンプレートは、なければ自動生成する（再生成は`task compile:templates`）。
図表用PPTXテンプレートは`task compile:templates`でのみ生成する（`compile:docx`は生成しない）。
確認事項: `output: dist/main.docx`が表示されること。

図表用PPTXテンプレート（`thesis-paper-template.pptx`）の仕様:

- サイズ: A4縦（PowerPointのA4プリセット190.5×275.2mm。実A4と比率が僅かに異なる）。
- 余白: 各辺30mm。図表の配置領域は130.5×215.2mm。
- レイアウト: 空白の「図表」1つのみ。タイトル・フッター・ロゴ・装飾なし。
- フォント: Times New Roman、日本語はMS P ゴシック。
- 配色: テーマ名「Drafter」。値は`pptx_template.py`の定数。
- 配置: 図は配置領域の水平・垂直とも中央に置き、1図につきPNGは1枚。縦横比を保って領域内で最大にする
  （`fit_centered`）。図は下端にcaptionを置き、その上の領域に中央配置する。表はcaptionを上に置く。
- 形式: 図表PPTX（`main-figures.pptx`）は同じ体裁でメモリ上で組み立てる。`thesis-paper-template.pptx`は
  編集・参照用で、PowerPointのテンプレート形式`thesis-paper-template.potx`と同時に出力する。
  `.potx`をOfficeのテンプレートフォルダに置くと、PowerPointの「新規」から選べる。
  macOS: `~/Library/Group Containers/UBF8T346G9.Office/User Content.localized/Templates.localized/`。

### STEP 3: DOCX の引用形式を切り替える

`citation_style`で本文中の引用と参考文献一覧を指定する。Word のページ設定や PDF の引用形式は変わらない。

```bash
task compile:docx paper='日本語の 論文名' citation_style=nature
task compile:docx paper='日本語の 論文名' citation_style=ieee
```

| 値 | 本文中の引用 | 参考文献一覧 |
|---|---|---|
| `nature` | 上付き番号 | Nature 形式、引用順 |
| `ieee` | `[1]`形式 | IEEE 形式、引用順 |

article は省略時に Nature を使う。他の体裁は明示時に適用し、省略時は従来の引用形式を使う。
論文ごとの既定値と優先順位は[paper.yml の設定](configuration.md#phase-2-paperyml論文ごとの既定値)を参照。

### STEP 4: 本文DOCXと図表PPTXを分けて出力する（thesis-paper）

```bash
task compile:docx paper='日本語の 論文名' format=thesis-paper
```

出力: `<paper>/dist/main.docx`（`article`の体裁。`figure`・`table`の画像と表は除き、captionは元の位置に残す）と
`<paper>/dist/main-figures.pptx`（図表を原稿順に1スライド1件で並べる）。
実行ログに`figures: N figure(s), M table(s) -> dist/main-figures.pptx`が出る。

前提:

- 図は1つの`figure`に`\includegraphics`を1つだけ置く（1図1PNG）。
  1つの図に画像を並べる場合（(a)〜(d)など）は、PowerPoint等で並べて1枚のPNGに書き出し、
  `minipage`ごと1つの`\includegraphics`に置き換える。
- 画像はPNG。拡張子を省くと`.png`を補い、`.pdf`等を指定した場合は同名の`.png`を探す。
  探索先は、論文ディレクトリ、`/workspace/figures`（`FIGURES_DIR`）、`\graphicspath`の各ディレクトリ。
- 表は`tabular`をPowerPointの表にする。`\multicolumn`は結合し、`\multirow`は文字だけを残す。
  セル内のLaTeXは平文にする（`\textbf`・上付き・下付き・ギリシャ文字など）。
- 画像はこれらのディレクトリの配下だけを許す。絶対パス、`..`で外へ出る指定、外を指すシンボリックリンクは
  エラー。壊れたPNG・PNGでないファイル・極端に大きい画像もエラー。
- 1つの`table`に`tabular`は1つだけ。`subfigure`・`subtable`・`minipage`内の`\caption`など、captionが
  入れ子の図表は使えない（1枚のPNG・1つの表にまとめる）。
- `\appendix`以降に`figure`・`table`があるとエラー（付録の番号方式は未対応。図表がなければ問題ない）。
- 未解決の`\input`があるとエラー（図が黙って欠落するのを防ぐ）。
- `format=thesis-paper`は`to=docx`でのみ使える（`to=pdf`ではエラー。`paper.yml`の`format`も同じ）。
- 問題があるとDOCX・PPTXとも出力せず、前回の`dist/main.docx`・`dist/main-figures.pptx`はそのまま残る
  （Pandocが失敗した場合も同じ）。成功したときだけ、DOCXとPPTXを一緒に更新する。
- 各スライドの下（表は上）に`Fig. N <caption>`／`Table N <caption>`を置く。
- DOCXには、図表があった位置に同じ`Fig. N <caption>`／`Table N <caption>`を独立した段落として残す。
  captionはLaTeXのままPandocに渡すので、数式や`\textbf`は変換される。PPTXでは平文にする。
  `\caption`のない図表と`\caption*`は、LaTeXと同じく番号を付けず（カウンターも進めない）、警告を出す。
  スライドとDOCXには、番号なしのcaption本文だけが出る（`\caption`がなければ何も出ない）。

番号は原稿のカウンター定義に従い、PDFに出る番号と一致する。DOCX内の`\ref`・`\autoref`・
`\cref`・`\Cref`も同じ番号に置き換える（`Fig. N`／`Table N`）。ただし`図~\ref{}`・`Fig.~\ref{}`のように
直前に「図」「表」「Fig.」「Table」がある`\ref`は、接頭辞が二重にならないよう番号だけにする。
図と表は別のカウンターで数える。

| 原稿の定義 | 番号の例 |
|---|---|
| なし（`\chapter`もなし） | `1`, `2`, `3`（通し番号） |
| なし（`\chapter`あり。book・report系） | `1.1`, `1.2`, `2.1`（章.n。章でリセット） |
| `\counterwithin{figure}{section}` | `2.1`（節.n）。章がある文書は`1.2.1`（章.節.n） |
| `\counterwithin{figure}{subsection}` | `1.2.3`（節.項.n）。章がある文書は`1.2.3.4` |
| `\counterwithin{figure}{subsection}`と`\thefigure`の再定義（下の例） | `3.2.1-4`（章.節.項-n） |
| `\renewcommand{\thefigure}{\arabic{figure}}`だけ（`\chapter`あり） | `1`, `2`, `1`（表示は変えず、リセットは章ごと） |

```latex
\renewcommand{\thefigure}{%
  \thechapter.\arabic{section}.\arabic{subsection}-\arabic{figure}}
```

- `\chapter`・`\section`・`\subsection`を数える。`*`付きは数えない。上位の見出しが変わるとリセットする。
- `\renewcommand{\thefigure}`で使えるのは、`\thechapter`・`\thesection`・`\thesubsection`、
  `\arabic{chapter|section|subsection|figure|table}`、`.`や`-`などの文字。
  `\Roman`・`\alph`は解釈できないので、警告して通し番号にする。
- `\counterwithin*`・`\setcounter`・`\addtocounter`・`\captionof`・`longtable`内の`\caption`は、番号がPDFと
  ずれうるので警告する。
- `verbatim`・`lstlisting`・`\newcommand`の本体にある`\begin{figure}`・見出しは数えない。
- `figure`内にコメント（`%`）で書いた環境は無視する。

確認事項: `main-figures.pptx`のcaptionの番号が、PDFの図表番号と本文DOCXの参照と同じであること。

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
| 図表用PPTXテンプレート | `compile:templates` | `templates/pptx/thesis-paper-template.{pptx,potx}` |

一覧は`task --list`、変数は`task help`で確認できる。
各タスクは、実行前に`task setup`の完了を検証する（不足があれば列挙して止まる）。
[Task配線](../../tools/go-task/README.md)の事前検証を参照。
