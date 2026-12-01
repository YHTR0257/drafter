# go-task

[ルートTaskfile](../../Taskfile.yml)が機能別の定義を読み込む。
論文処理（compile・lint・review・templates）は`uv run drafter <subcommand>`に集約し、Taskは引数と実行順を管理する。
ホスト側の`setup`・`create`・`generate`は、`drafter`を経由せず各グループの
[setup.py](setup/setup.py)・[create.py](create/create.py)・[generate.py](generate/generate.py)を
`uv run --script`で直接実行する。

- [setup](setup/README.md)
- [create](create/README.md)
- [compile](compile/README.md)
- [lint](lint/README.md)
- [review](review/README.md)
- [generate](generate/README.md)
- [docker](docker/README.md)

## 事前検証（preflight）

`task setup`を実行していない環境で、論文処理やコンテナ操作が分かりにくい理由で失敗しないよう、
各タスクは最初に`task check`（`setup.py check --need <項目>`）を実行する。
不足があれば、列挙して`Run: task setup`を案内し、終了コード1で止める。読み取り専用で、
導入・作成・書き込みはしない。値は環境変数、`.env`の順に解決する（Docker Composeと同じ）。

| タスク | 要求する項目 |
|---|---|
| `compile:*`・`lint`・`review`・`compile:templates`・`docker:*` | papers・bib・fonts・figures |
| `create:paper` | papers |
| `generate:*` | figures |
| `setup`・`help`・`--list` | 検証しない |

項目と環境変数: papers=`PAPERS_DIR`、bib=`BIB_DIR`、fonts=`FONTS_DIR`（必須フォントを含む）、
figures=`FIGURES_DIR`（未設定は`<リポジトリ>/figures`）。単独実行は`task check [need=papers,bib]`。

[構成](../../docs/architecture/overview.md)・[セットアップ](../../docs/operations/setup.md)
