# 設定

定義元: [環境変数例](../../.env.example)、[CLI](../../src/drafter/cli.py)、
[LLM設定](../../src/drafter/common/config.py)。

## Phase 1: .env（ホストのパス）

### STEP 1: .envを用意する

`.env.example`を`.env`へコピーするか、`task setup`で作成する。値は絶対パスで書く。
`.env`はコミットしない。

| キー | 意味 | 例 |
|---|---|---|
| `PAPERS_DIR` | 論文ディレクトリ群の親。`/workspace/papers`へマウント | `/Users/me/papers` |
| `BIB_DIR` | 共有`*.bib`。`/workspace/papers/bib`へ読み取り専用でマウント | `/Users/me/papers/bib` |
| `FONTS_DIR` | フォント。`/usr/share/fonts/ms-fonts`へ読み取り専用でマウント | `/Users/me/fonts` |
| `FIGURES_DIR` | 図の置き場。`/workspace/figures`へ書き込み可でマウント。省略時は`./figures` | `/Users/me/figures` |
| `FIGURE_MAX_WIDTH`／`FIGURE_MAX_HEIGHT` | draw.ioのPNGを100%で貼ったときの上限（pt）。省略時は438／600 | `438`／`600` |
| `HOST_UID`／`HOST_GID` | 出力ファイルの所有者。`task`は自動検出する | `501`／`20` |

`main.tex`は`Path=/usr/share/fonts/ms-fonts/`でフォントを参照する。
図は`\graphicspath`や`\includegraphics`から`/workspace/figures`として参照できる。
`FIGURES_DIR`はsymlinkでなくフォルダで指定する（コンテナ内ではホストの絶対パスが存在せず、リンクが切れるため）。
WSLのパス指定は[セットアップ](setup.md)を参照。

| フォント | 使う場所 |
|---|---|
| `times.ttf`（と`timesbd`・`timesi`・`timesbi`） | 欧文。雛形と既存の論文の両方 |
| `msmincho.ttc` | 和文（MS明朝）。`task create:paper`が生成する雛形 |
| `msgothic.ttc` | 和文（MS Pゴシック）。既存の論文（`wccm-paper`・`master-thesis_修士論文`） |

`task setup`は雛形と既存の論文の両方に備え、`times.ttf`・`msmincho.ttc`・`msgothic.ttc`の
3つを検証する。使わないフォントの警告は、論文の指定に合わせて無視してよい。
`docker compose`を直接使う場合は`HOST_UID`・`HOST_GID`を`id -u`／`id -g`の値にする。
確認事項: 3つのパスが実在し、未設定だとComposeが`Set <キー> in .env`で停止すること。

## Phase 2: paper.yml（論文ごとの既定値）

### STEP 1: 項目を書く

`<PAPERS_DIR>/<paper>/paper.yml`は任意。値はすべて文字列で、キーは小文字。
`task create:paper`は`main_tex`と`format`を書く。

| キー | 意味 | 既定値 |
|---|---|---|
| `main_tex` | 入力TeX | `main.tex` |
| `format` | DOCX体裁（`article`／`short`／`review`） | `article` |
| `citation_style` | DOCX引用形式（`nature`／`ieee`） | article は `nature`、その他は未指定 |
| `skip_lint` | `1`で`compile`のlintを省略（`0`／`1`） | `0` |
| `word_template` | Wordテンプレートのファイル名 | `template-<format>.docx` |
| `word_template_dir` | テンプレートの置き場 | `templates/msword` |

```yaml
main_tex: main.tex
format: short
citation_style: ieee
skip_lint: "0"
```

確認事項: 数値や真偽値でなく文字列にすること（`skip_lint: 1`はエラー）。
`lint`と`review`で効くのは`main_tex`のみ。
`citation_style`は DOCX 専用。表示例と切替コマンドは[使い方](usage.md#step-3-docx-の引用形式を切り替える)を参照。

### STEP 2: 優先順位を確認する

CLI（`task ... format=review`） > 環境変数 > `paper.yml` > 既定値の順に採用する。

```bash
task compile:docx paper=my-paper                 # paper.ymlのformat
task compile:docx paper=my-paper format=review   # CLIが優先
```

## Phase 3: review用LLM

### STEP 1: 接続先を設定する

`config/drafter.yaml`（`config/drafter.yaml.example`を複製）を環境変数が上書きする。

| 環境変数 | 意味 | 既定値 |
|---|---|---|
| `DRAFTER_API_KEY` | APIキー | なし |
| `DRAFTER_LLM_ENDPOINT` | OpenAI互換APIのURL | `https://api.openai.com/v1` |
| `DRAFTER_LLM_MODEL` | モデル名 | `gpt-4o` |
| `DRAFTER_LLM_MAX_CONTEXT_TOKENS` | コンテキスト長の上限 | `128000` |

`.env`に書いた値はコンテナへ引き継がれる。確認事項: 実際の接続は本書で検証していない。

## Phase 4: VS Code

### STEP 1: 拡張機能と設定

`.vscode/`は追跡対象。推奨拡張は`James-Yu.latex-workshop`。
ビルドはコンテナで行うため、ホストでは保存時ビルド・自動クリーンを無効にしている
（`latex-workshop.latex.autoBuild.run`・`autoClean.run`が`never`）。

入力中の警告は`chktex`で出す。`chktex`は拡張機能に含まれず、ホストのTeX環境が必要。

| OS | 導入 |
|---|---|
| macOS | MacTeX／BasicTeXに同梱（`/Library/TeX/texbin/chktex`）。`brew install chktex`は使えない |
| WSL・Linux | `sudo apt install chktex`（未検証） |

未導入でも編集はでき、lintの警告だけが出ない。
`latex-workshop.message.latexlog.exclude`は設定しない。LaTeXのログ（ホストでビルドしたとき）の
エラー・警告をProblemsパネルから除くため、本物の問題まで隠れる。
確認事項: VS Code上の表示は本書で検証していない。
