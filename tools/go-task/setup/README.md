# setup

定義元: [setup.yml](setup.yml)、[setup.py](setup.py)。

Docker・Git・uvを前提に、go-task／prekの導入、パス設定、hook・ビルドを対話確認する。
`setup.py`は`drafter`パッケージに依存しない単独スクリプト（PEP 723のインライン依存）で、
`uv run --script`が`click`と`python-dotenv`を取得して実行する。
対象OS（macOS・WSL・Linux）は実行環境から自動判定し、`os=`で上書きできる。

| 入口 | 呼び出し | 処理本体 |
|---|---|---|
| `setup [os=macos\|wsl\|linux]` | `uv run --script setup.py [--os ...]` | [`setup.py`](setup.py) |
| `check [need=…]` | `uv run --script setup.py check [--need …]` | [`setup.py`](setup.py)の`check` |

[フロー図の編集元](diagrams/flow.drawio)

![setupの実行フロー](diagrams/flow.svg)

## check

主要タスクが実行前に呼ぶ非対話の検証。`.env`・各ディレクトリ・フォントの不足を列挙し、
`Run: task setup`を案内して終了コード1で終了する（`task`未導入なら`uv run --script …`を案内）。
導入・作成・書き込みはしない。要求する項目はタスクごとに異なる（[配線表](../README.md)）。

## 入力

- os: macos／wsl／linux（省略可）。省略時は`Darwin`ならmacOS、Linuxで`/proc/version`に
  `microsoft`があればWSL、なければLinuxと判定し、`Detected: <os>`を表示する

[セットアップ手順](../../../docs/operations/setup.md)を参照。

[Task一覧へ戻る](../README.md)
