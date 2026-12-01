# トラブルシューティング

メッセージは実機（macOS）で再現した文言。設定は[設定](configuration.md)、
手順は[使い方](usage.md)を参照する。

## Phase 1: タスクの入力

### 論文の指定

- `Task "compile:run" cancelled because it is missing required variables: paper`
  - 原因: `paper=`が未指定。`task compile:pdf paper=<論文名>`で実行する。
- `Error: Paper directory does not exist: /workspace/papers/<paper>`
  - 原因: `PAPERS_DIR`直下に論文がない。論文名と`PAPERS_DIR`を確認する。
- `Error: Input file does not exist: <file>`
  - 原因: `main_tex`のファイルがない。`main_tex`と`paper.yml`を確認する。
- `Error: Invalid value: Use a single directory name (Japanese and spaces are supported).`
  - 原因: 論文名に`/`や`..`を含む。階層のない名前にする。
- `Error: Paper parent directory does not exist: <path>`
  - 原因: `task create:paper`で、`PAPERS_DIR`のディレクトリが存在しない。`.env`の`PAPERS_DIR`を確認する。
- `Error: [Errno 17] File exists: <path>`
  - 原因: 同名の論文が既にある。別名にする（既存は上書きされない）。

### 値の指定

- `Error: Invalid value for '--format': 'foo' is not one of 'article', 'short', 'review',
  'thesis-paper'.`
  - 原因: 体裁名の誤り。4つのいずれかを指定する。
- `Error: Invalid value for '--skip-lint': '2' is not one of '0', '1'.`
  - 原因: `skip_lint`の値の誤り。`0`か`1`にする。
- `Error: skip_lint must be '0' or '1'.`／
  `Error: format must be article, short, review or thesis-paper.`
  - 原因: `paper.yml`の値の誤り。CLIで直接指定した場合の文言（上の2件）とは異なる。
- `Error: paper.yml must be a mapping with string values.`
  - 原因: 値が数値・真偽値。`skip_lint: "1"`のように文字列にする。

### thesis-paper（図表PPTX）

エラーは全件を列挙し、`error: N problem(s) in figures and tables; no output was written.`で
終了する（DOCX・PPTXとも出力しない）。

- `error: Fig. 1: PNG not found for <指定>`
  - 原因: 画像が見つからない。PNGを探索先（論文ディレクトリ、`FIGURES_DIR`、`\graphicspath`）に置く。
    pdf・svgを指定している場合は、同名のPNGが必要。
- `error: Fig. 1: 2 \includegraphics in one figure (1 figure = 1 PNG): a, b`
  - 原因: 1つの`figure`に画像が複数ある（`minipage`で(a)〜(d)のように並べた図など）。
    並べた状態を1枚のPNGに書き出して1つの`\includegraphics`にするか、`figure`を分ける。
- `error: Fig. 1: no \includegraphics found`／`error: Table 1: no tabular found`
  - 原因: 図に画像がない、または表に`tabular`がない。
- `error: Table 1: table does not fit the slide even at 7 pt (N rows)`
  - 原因: 表が1スライド（130.5×215.2mm）に収まらない。表を分割する。
- `error: unclosed \begin{figure} at offset N`
  - 原因: `\end{figure}`がない。
- `warning: Fig. 1: no \caption (it is numbered anyway; the PDF number may differ)`
  - 原因: `\caption`のない図表。PPTXとDOCXには`Fig. N`だけが出る。captionを付ける。
- `warning: undefined label: fig:x`
  - 原因: どこにも`\label`がないラベルへの参照。原文のまま残る。
- `warning: Table 1: \multicolumn was merged`／`\multirow was flattened to its text`
  - 原因: 結合セルを含む表。PPTX上で結合の見た目を確認する。
- `warning: \thefigure could not be interpreted; using the default figure numbering`
  - 原因: `\renewcommand{\thefigure}`に`\Roman`・`\alph`などがある。通し番号になるので、PDFの番号と
    異なる。使える記法は[使い方](usage.md)を参照。
- `warning: \appendix numbering is not supported; numbers continue the main counters`
  - 原因: 付録の番号方式（`A.1`など）は未対応。

## Phase 2: .env とマウント

### setupが完了していない

タスクの先頭の検証が、不足を列挙して終了する（終了コード1）。

```text
Setup is incomplete:
  - <不足の内容>
Run: task setup
```

| 不足の内容 | 原因と対処 |
|---|---|
| `.env not found: <path>` | `.env`がない。`task setup`で作る |
| `<KEY> is not set` | `PAPERS_DIR`・`BIB_DIR`・`FONTS_DIR`が未設定。`task setup`で設定する |
| `<KEY> must be an absolute path: <値>` | 相対パス。絶対パスにする |
| `<KEY> does not exist: <path>` | ディレクトリがない。作成するか、`task setup`で指定し直す |
| `FONTS_DIR lacks <ファイル>: <path>` | 必須フォント（`times.ttf`・`msmincho.ttc`・`msgothic.ttc`）がない |

`task`未導入のときは、`Run: uv run --script …/setup.py`と表示される。
`task check`で検証だけを実行できる。環境変数は`.env`より優先される。

### Composeの変数

- `required variable FONTS_DIR is missing a value: Set FONTS_DIR in .env`
  - 原因: `.env`に未設定。`task setup`か`.env`の編集で設定する。
  - `PAPERS_DIR`・`BIB_DIR`・`HOST_UID`も同じ形式のメッセージになる。
- `invalid mount config for type "bind": bind source path does not exist: <path>`
  - 原因: パスが実在しない。絶対パスと存在を確認する。

## Phase 3: LaTeXのビルド

### フォントが見つからない

```text
! Package fontspec Error:
(fontspec)                The font "times" cannot be found; ...
```

終了コードは201。次のいずれかが原因。
- `FONTS_DIR`に`times.ttf`・`msmincho.ttc`・`msgothic.ttc`がない（空のディレクトリで再現）。
- `main.tex`の`Path=`が旧パス（`/workspace/…/fonts/`）のまま（再現済み）。

対処: `FONTS_DIR`にフォントを置き、`main.tex`の`Path=`を
`/usr/share/fonts/ms-fonts/`にする。`task setup`は不足ファイル名を警告する。

### lintで原稿が変わった

`lint`と`compile`（`skip_lint=1`以外）は入力を書き換える。再現した差分:

```text
\section{Intro}   →  \section{Intro}        （行末の空白を除去）
空行3行           →  空行1行                （連続空行を正規化）
テスト、です。    →  テスト, です.          （和文約物を正規化）
```

対処: 事前にバージョン管理かバックアップを用意する。整形を避けるには`skip_lint=1`。

## Phase 4: 図の生成

- `Error: Set the draw.io page's global data property 'output'.`
  - 原因: ページに`output`がない。Edit Dataで`output`を追加する。
- `Error: Set exactly one '' output: filename.svg' comment.`
  - 原因: PlantUMLの出力指定が0個か複数。単一行コメントを1つだけ書く。
- `Error: output must be an SVG, PNG or PDF path under <図のルート>.`
  - 原因: 出力が図のルート（`FIGURES_DIR`、省略時は`<リポジトリ>/figures`）の外か、拡張子が違う。
    ルート配下のSVG／PNG／PDFにする。
- `Error: Specify an existing source file under <図のルート>.`
  - 原因: 入力が図のルートの外か、存在しない。ルート配下のファイルを渡す。
- `Error: FIGURES_DIR must be an absolute path.`
  - 原因: `.env`の`FIGURES_DIR`が相対パス。絶対パスにする。
- `Error: plantuml not found. Install PlantUML (see docs/operations/figures.md).`
  - 原因: `plantuml`が未導入。[セットアップ](setup.md)の導入表に従う。
- `Error: mmdc not found. Install Mermaid CLI (see docs/operations/figures.md).`
  - 原因: `mmdc`が未導入。[セットアップ](setup.md)の導入表に従う。
- `Error: drawio not found. Install draw.io Desktop (see docs/operations/figures.md).`
  - 原因: `drawio`が未導入。導入し、`drawio --version`で確認する。
- ``Error: Cannot read the version from `drawio --version`.``
  - 原因: `drawio`は起動したが、バージョンを読めない。`drawio --version`を直接実行して確認する。

- `Error: Each draw.io page must have a distinct output path.`
  - 原因: 複数ページに同じ`output`を指定している。ページごとに別名にする。

PlantUMLの生成に失敗しても、既存の出力ファイルは壊れない（一時ファイルへ書き、成功時だけ置き換える）。
draw.io Desktopは27.0.2以降でページ番号が1始まり。drafterは自動で切り替える。
