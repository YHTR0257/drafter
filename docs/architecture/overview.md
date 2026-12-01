# リポジトリ構成

定義元: [Taskfile](../../Taskfile.yml)、[Compose](../../docker-compose.yml)、
[CLI](../../src/drafter/cli.py)。

[構成図の編集元](diagrams/overview.drawio)

![実行構成](diagrams/overview.svg)

| 配置 | 責務 |
|---|---|
| `Taskfile.yml` | タスクの入口、共通のCompose／uv呼び出し |
| `tools/go-task/<機能>/<機能>.yml` | 機能別の引数・CLI呼び出し。配線は[専用README](../../tools/go-task/README.md) |
| `src/drafter/` | コンテナ内の論文処理とCLI。[モジュール構成](drafter/modules.md) |
| `tools/go-task/<機能>/*.py` | ホスト側の単独スクリプト（setup・create・generate） |
| `templates/rules/` | AI校閲用の章構成ルール |
| `templates/pandoc/` | Pandocの変換設定 |
| `templates/msword/` | 生成するWordテンプレート（追跡対象外） |
| `papers/` | コンテナ内の論文・共有bib。ホスト実体は`.env`で指定 |
| `figures/` | 図ソースと出力の既定の置き場（追跡対象外）。`FIGURES_DIR`で外部へ変更できる |
| `config/` | LLM設定例。実設定は追跡対象外 |
| `tests/` | Python処理・CLI・Task配線のテスト |
| `scripts/` | 論文生成の結合検証 |
| `docs/` | 構成・運用手順と文書用の図 |

## 実行境界

論文処理のTaskは`uv run drafter <subcommand>`を呼ぶ。
`task setup`・`create:paper`・`generate:fig*`は`uv run drafter`を経由せず、`tools/go-task/<グループ>/`の
`setup.py`・`create.py`・`generate.py`を`uv run --script`でホストから直接実行する。
compile・lint・review・templatesは、ホストCLIがComposeへ引き渡し、コンテナCLIが処理する。
`DRAFTER_IN_CONTAINER=1`で再転送を防ぐ。この値はコンテナイメージで設定する。

Composeは論文を`/workspace/papers`、共有bibを`/workspace/papers/bib`、
図を`/workspace/figures`、フォントを`/usr/share/fonts/ms-fonts`へマウントする。
bibとフォントは読み取り専用。図は書き込み可で、`FIGURES_DIR`未設定なら`./figures`を使う。
ホストのuv環境とコンテナの`/opt/drafter-venv`は分離する。

依存とCLIエントリポイントはイメージに導入し、実行時のソースはバインドマウントから読む。
`.dockerignore`は依存メタデータと`src/`だけを許可する。
結合検証は`scripts/verify-compose.sh`（[SPEC](../SPEC.md)）。

## CI

`.github/workflows/ci.yml`がPR・mainへのpushで実行する。`test`ジョブが`ruff`・`mypy`・`pytest`を、
`hooks`ジョブが`prek`のeditorconfigと末尾空白などを検査する（`ruff`・`mypy`は`test`と重複するため除外）。
`ruff`は`prek.toml`と同じ`0.15.0`に固定する。論文は追跡しないため、対象は`src/`・`tools/`・`tests/`・`docs/`。
Compose設定は`docker compose config`で検査し、Dockerが無い環境ではskipする。
