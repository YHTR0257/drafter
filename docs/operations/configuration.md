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
| `HOST_UID`／`HOST_GID` | 出力ファイルの所有者。`task`は自動検出する | `501`／`20` |

`FONTS_DIR`に`times.ttf`・`msmincho.ttc`・`msgothic.ttc`が必要。`main.tex`は
`Path=/usr/share/fonts/ms-fonts/`で参照する。WSLのパス指定は[セットアップ](setup.md)を参照。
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
| `skip_lint` | `1`で`compile`のlintを省略（`0`／`1`） | `0` |
| `word_template` | Wordテンプレートのファイル名 | `template-<format>.docx` |
| `word_template_dir` | テンプレートの置き場 | `templates/msword` |

```yaml
main_tex: main.tex
format: short
skip_lint: "0"
```

確認事項: 数値や真偽値でなく文字列にすること（`skip_lint: 1`はエラー）。
`lint`と`review`で効くのは`main_tex`のみ。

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
