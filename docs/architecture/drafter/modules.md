# Pythonモジュール

定義元: [CLI](../../../src/drafter/cli.py)、[パッケージ設定](../../../pyproject.toml)。

[モジュール図の編集元](diagrams/modules.drawio)

![モジュールの依存](diagrams/modules.svg)

`src/drafter/`（コンテナ内の論文処理）:

| モジュール | 責務 | 主な依存 |
|---|---|---|
| `cli.py` | 公開コマンド（compile・lint・review・templates）、Compose転送、論文別設定の解決 | 各pipeline |
| `linter/` | TeX整形とPandoc互換検査 | formatter・common |
| `formatter/` | 空白・空行・和文約物の正規化、長い行の折り返し | なし |
| `converter/` | 入力展開・DOCX変換・Wordテンプレート生成・図表PPTX（thesis-paper） | common・Pandoc |
| `reviewer/` | 分割・ルール適用・LLM校閲・レポート生成 | common・OpenAI互換API |
| `common/` | TeX解析とLLM設定。`common/pipeline.py`は`common: no pipeline to run`を出すだけ | YAML・環境変数 |

`tools/go-task/<グループ>/`（ホスト側の単独スクリプト。`src/drafter/`の外）:

| スクリプト | 責務 | 主な依存 |
|---|---|---|
| `create/create.py` | 論文ひな型生成 | Click・dotenv |
| `generate/generate.py` | 拡張子でモードを判別し、ソースの出力指定で図生成ツールを起動 | Click・drawio・plantuml・mmdc・uv |
| `setup/setup.py` | OS判定、ツール導入、フォント検証、`.env`設定 | Click・dotenv |

スクリプト: [create](../../../tools/go-task/create/create.py)、
[generate](../../../tools/go-task/generate/generate.py)、
[setup](../../../tools/go-task/setup/setup.py)。
CLIを経由せず各Taskが`uv run --script`で直接実行する（`drafter`パッケージに依存しない）。
`src/drafter/`にはコンテナ内の論文処理だけを置く。
依存方向は呼び出し元から呼び出し先。PDF生成のlatexmk呼び出しはCLIが担当する。
既存の`python -m drafter.<module>.pipeline`も直接起動できる。

## ファイル別の責務

| ファイル | 責務 |
|---|---|
| `common/tex_parser.py` | `\input{}` 展開・セクション階層抽出・環境認識・トークン推定。linter/reviewer 共通基盤 |
| `common/config.py` | `config/drafter.yaml` + 環境変数でLLM設定を管理（オプションC方式） |
| `converter/pipeline.py` | LaTeX → DOCX。`\input{}` 展開 → 中間 .tex → Pandoc の2段変換 |
| `converter/config.py` | Pandoc コマンドの組み立てと中間ファイルのパス導出 |
| `converter/word_template_pipeline.py` | `drafter templates` の実行制御。3体裁のWordテンプレートを出力 |
| `converter/word_template.py` | Pandoc `--reference-doc` 用 Word テンプレートの組み立て |
| `converter/thesis_paper.py` | thesis-paper: 図表の抽出・採番（原稿のカウンター定義に従う）・参照置換・環境除去 |
| `converter/pptx_figures.py` | thesis-paper: 図表を1スライド1件で並べた PPTX の組み立て |
| `converter/pptx_template.py` | 図表用PPTXテンプレート（A4縦・余白30mm）の組み立てと配置領域の算出 |
| `linter/pipeline.py` | LaTeX 構文・Pandoc互換チェック。`linter/rules/pandoc_compat.py` にルール実装 |
| `formatter/pipeline.py` | 行末スペース除去・連続空行正規化・和文約物の正規化・100文字を超える行の折り返し（自動修正） |
| `reviewer/splitter.py` | Document をコンテキスト長以内のチャンクに段階分割 |
| `reviewer/prompt_builder.py` | チャンク + `templates/rules/*.yaml` + 出力指示からプロンプト構築 |
| `reviewer/client.py` | OpenAI互換APIクライアント（llama.cpp も対応、APIキー不要で動作） |
| `reviewer/pipeline.py` | review 全体の実行制御 → `dist/review-report.md` 出力 |

実装の補足・テスト方針・制約は[SPEC](../../SPEC.md)を参照。
