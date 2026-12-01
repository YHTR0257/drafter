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

[構成](../../docs/architecture/overview.md)・[セットアップ](../../docs/operations/setup.md)
