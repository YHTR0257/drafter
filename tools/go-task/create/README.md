# create

定義元: [create.yml](create.yml)、[create.py](create.py)。

`create.py`は`drafter`パッケージに依存しない単独スクリプト（PEP 723のインライン依存）で、
`uv run --script`が`click`と`python-dotenv`を取得して実行する。
ホストのPAPERS_DIR直下にmain.tex・5章・paper.yml・.latexmkrcを生成する。既存パスは上書きしない。

| 入口 | 呼び出し | 処理本体 |
|---|---|---|
| `create:paper paper=...` | `uv run --script create.py --paper ...` | [`create.py`](create.py) |

[フロー図の編集元](diagrams/flow.drawio)

![createの実行フロー](diagrams/flow.svg)

## 入力

- paper: 論文ディレクトリ名（必須、日本語・空白可）

[Task一覧へ戻る](../README.md)
