# drafter

LaTeX論文執筆環境とPythonユーティリティ。ホストで編集し、DockerでPDF・DOCX生成とAI校閲を実行する。

## 初めて使う

事前にDocker Compose v2・Git・uvを用意する。WindowsはWSLで実行する（ネイティブは対象外）。

1. [セットアップ](docs/operations/setup.md)（macOS／WSL／Linux）で`task setup`を実行する。
   `task`が未導入なら、先に`uv run --script tools/go-task/setup/setup.py`で導入する（`task`も導入される）。
2. セットアップが済んでいない環境では、各タスクが不足を列挙して止まる（`task check`で単独確認）。
3. [設定](docs/operations/configuration.md)で`.env`のパス（論文・bib・フォント・図）を確認する。
4. [使い方](docs/operations/usage.md)に沿って論文を作り、PDFを出力する。

```bash
task setup
task create:paper paper='日本語の 論文名'
task compile:pdf paper='日本語の 論文名'
```

## 日常の操作

| 目的 | コマンド |
|---|---|
| 整形・検査（入力を書き換える） | `task lint paper=<論文名>` |
| PDF | `task compile:pdf paper=<論文名>` |
| DOCX | `task compile:docx paper=<論文名> format=article\|short\|review` |
| 本文DOCXと図表PPTX | `task compile:docx paper=<論文名> format=thesis-paper` |
| DOCXの引用形式 | `task compile:docx paper=<論文名> citation_style=nature\|ieee` |
| Word・PPTXテンプレートの再生成 | `task compile:templates` |
| 校閲（外部LLM） | `task review paper=<論文名>` |
| 図（draw.io／PlantUML／Mermaid／Python） | `task generate:fig path=figures/<図>/<ソース>` |

出力先は`<論文名>/dist/`。`thesis-paper`は本文の`main.docx`と図表の`main-figures.pptx`を出す。
`compile`も先にlintを実行して原稿を書き換える（`skip_lint=1`で省略）。

一覧は`task --list`、変数は`task help`。詳細は[使い方](docs/operations/usage.md)と
[図の生成](docs/operations/figures.md)。`uv run drafter --help`からCLIを直接使える。

## 困ったとき

- [トラブルシューティング](docs/operations/troubleshooting.md)（エラー文言から探す）
- [設定](docs/operations/configuration.md)（`.env`・`paper.yml`・LLM）

## 原稿を検査する

- [論文執筆のガードレール](docs/operations/paper-guardrails.md)（論点・数式・引用・結果・再現性・投稿前の確認）

## 仕様・構成

- [リポジトリ構成](docs/architecture/overview.md)
- [Taskの配線・変数](tools/go-task/README.md)
- [詳細仕様](docs/SPEC.md)

`.tex`・`.pdf`・`.png`、論文・フォント・生成物はコミット対象外。
