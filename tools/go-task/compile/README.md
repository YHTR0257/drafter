# compile

定義元: [compile.yml](compile.yml)、[Python CLI](../../../src/drafter/cli.py)。

ホストCLIがComposeへ渡し、コンテナCLIがlint後にlatexmkまたはconverterを実行する。

| 入口 | 呼び出し | 処理本体 |
|---|---|---|
| `compile:pdf／compile:docx` | `uv run drafter compile --paper ... --to ...` | `cli.compile_paper` |

[フロー図の編集元](diagrams/flow.drawio)

![compileの実行フロー](diagrams/flow.svg)

## 入力

- paper: 論文名（必須）
- to: pdf／docx（task compileのみ、既定pdf）
- format: article／short／review／thesis-paper（既定article）。thesis-paperは本文DOCXと図表PPTXを同時に出力
- citation_style: nature／ieee（DOCX専用）。article の既定は nature、他の体裁は未指定
- main_tex: 入力名（既定main.tex）
- word_template／word_template_dir: Wordテンプレート
- skip_lint: 0／1（既定0）

`compile:templates`は`uv run drafter templates`をコンテナ内で実行する。
`word_template_dir`を指定すると`--output-dir`へ渡す。
同じ実行で、図表用PPTXテンプレート`templates/pptx/thesis-paper-template.pptx`と`.potx`も生成する。

論文設定はCLI > 環境変数／`.env` > `paper.yml` > 既定値の順。
lint失敗・外部ツール失敗は終了コードで呼び出し元へ返す。

[Task一覧へ戻る](../README.md)
