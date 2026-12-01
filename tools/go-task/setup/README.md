# setup

定義元: [setup.yml](setup.yml)、[setup.py](setup.py)。

Docker・Git・uvを前提に、go-task／prekの導入、パス設定、hook・ビルドを対話確認する。
`setup.py`は`drafter`パッケージに依存しない単独スクリプト（PEP 723のインライン依存）で、
`uv run --script`が`click`と`python-dotenv`を取得して実行する。
対象OS（macOS・WSL・Linux）は実行環境から自動判定し、`os=`で上書きできる。

| 入口 | 呼び出し | 処理本体 |
|---|---|---|
| `setup [os=macos\|wsl\|linux]` | `uv run --script setup.py [--os ...]` | [`setup.py`](setup.py) |

[フロー図の編集元](diagrams/flow.drawio)

![setupの実行フロー](diagrams/flow.svg)

## 入力

- os: macos／wsl／linux（省略可）。省略時は`Darwin`ならmacOS、Linuxで`/proc/version`に
  `microsoft`があればWSL、なければLinuxと判定し、`Detected: <os>`を表示する

[セットアップ手順](../../../docs/operations/setup.md)を参照。

[Task一覧へ戻る](../README.md)
