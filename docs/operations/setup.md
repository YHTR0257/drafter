# セットアップ

定義元: [セットアップ処理](../../tools/go-task/setup/setup.py)、
[Task定義](../../tools/go-task/setup/setup.yml)、[環境変数例](../../.env.example)。

Phase 1で起動環境、Phase 2でOSとパス、Phase 3で依存・ビルドを準備する。

[フロー図の編集元](../../tools/go-task/setup/diagrams/flow.drawio)

![セットアップの流れ](../../tools/go-task/setup/diagrams/flow.svg)

## Phase 1: 起動環境

### STEP 1: Docker・Git・uvを導入する

Docker Compose v2、Git、[uv](https://docs.astral.sh/uv/getting-started/installation/)を事前に用意する。
不足していると、setupがOS別の導入手順を表示して終了する。

| OS | Docker | Git | uv |
|---|---|---|---|
| macOS | `brew install --cask docker` | `brew install git` | `brew install uv` |
| WSL | Docker Desktop（WSL連携を有効化） | `sudo apt install git` | 下記スクリプト |
| Linux | [公式手順](https://docs.docker.com/engine/install/) | `sudo apt install git` | 下記スクリプト |

uvスクリプト: `curl -LsSf https://astral.sh/uv/install.sh | sh`。WSLではLinux側に入れる。

```bash
docker compose version
docker info
uv --version
```

確認事項: Docker daemonへ接続できること。TeX／Pandocのホスト導入は不要。

### STEP 2: CLIを確認する

リポジトリルートで実行する。uvはPythonとロック済み依存を必要に応じて取得する。

```bash
uv run drafter --help
```

確認事項: `compile`・`lint`・`review`・`templates`が表示されること。
`setup`・`create`・`generate`は`drafter`のサブコマンドではなく、`tools/go-task/<グループ>/`の
スクリプトを各Taskが実行する。

## Phase 2: OSとホストパス

### STEP 1: 対象OSを判定する

OSは実行環境から自動判定する。判定結果は`Detected: <os> (override with os=...)`と表示される。

| 判定 | 条件 |
|---|---|
| `macos` | `platform.system()`が`Darwin` |
| `wsl` | Linuxで`/proc/version`に`microsoft`を含む |
| `linux` | 上記以外のLinux |

```bash
task setup              # 自動判定
task setup os=wsl       # 上書き（macos | wsl | linux）
uv run --script tools/go-task/setup/setup.py [--os wsl]   # task未導入のとき
```

Windowsネイティブは対象外。POSIXシェルとDockerのバインドマウントを前提とするため、WSLで実行する。
確認事項: go-taskやprekの導入前に確認が表示されること。
go-taskの導入は、macOSは`brew install go-task`、WSL・Linuxは公式インストーラーを使用する。
macOSでbrewがない場合は[Homebrew](https://brew.sh/)を事前導入する。

### STEP 2: ディレクトリを入力する

| 入力 | 用途 |
|---|---|
| `PAPERS_DIR` | 論文ディレクトリ群の親 |
| `BIB_DIR` | 共有BibTeXファイル群 |
| `FONTS_DIR` | `times.ttf`・`msmincho.ttc`・`msgothic.ttc`を含むフォントのディレクトリ |
| `FIGURES_DIR` | 図のソースと出力のディレクトリ。既定は`<リポジトリ>/figures` |

macOS・Linuxは絶対パス、WSLは`C:\Users\name\Documents\papers`などのWindowsパスも入力できる。
WSLのWindowsパスは`wslpath -u`で変換し、存在確認後に`.env`へ保存する。
日本語・空白入りパスに対応する。存在しないディレクトリは作成前に確認する。
既存`.env`は変更するか確認し、変更時も他の設定キーを保持する。
既存`.env`を維持する場合も、`FIGURES_DIR`（未設定なら`<リポジトリ>/figures`）が無ければ作成する。
LinuxのDocker Engineは、存在しないマウント元をroot所有で作るため、事前に作成しておく。

確認事項: `.env`に4つのパスがあり、フォント・bib・図の実体を参照していること。
`FONTS_DIR`の既定値は、`.env`の既存値、なければWSLの`/mnt/c/Windows/Fonts`（存在する場合）。
必要なフォント（`times.ttf`・`msmincho.ttc`・`msgothic.ttc`）が`FONTS_DIR`にない場合は、
ファイル名を挙げて警告する（setupは継続）。macOS・Linuxではフォントを利用者が用意する。
論文のフォント参照は
`Path=/usr/share/fonts/ms-fonts/`とする。
旧版の`Path=/workspace/…/fonts/`は、この値へ書き換える（`main.tex`の`\setmainfont`等）。

## Phase 3: 開発依存とビルド

### STEP 1: 確認して準備を進める

setup内で順に確認される。不要な操作はスキップできる。

```bash
uv sync --locked
prek install
task docker:build
```

確認事項: 承認した操作だけが実行されること。イメージ内にCLIがインストールされること。

### STEP 2: テンプレートの自動生成を確認する

setup は任意の依存・hook・ビルド処理の後に、次を自動実行する。

```bash
task compile:templates
```

確認事項: Word 3種類と図表用 PPTX／POTX が`templates/`配下に生成されること。
生成にはコンテナを使い、イメージがなければ Compose がビルドする。ホストへの Pandoc 導入や参照原本は不要。
失敗時は setup も失敗する。書式を更新した場合は、同じコマンドで再生成する。

### STEP 3: 論文を作成して出力する

```bash
task create:paper paper='日本語の 論文'
task compile:pdf paper='日本語の 論文'
task compile:docx paper='日本語の 論文'
```

確認事項: 指定した`PAPERS_DIR`配下に論文が作成され、`dist/`に成果物が生成されること。

## 前提

対象はmacOS・WSL・Linux。uvの初回起動によるPython・依存の取得はsetup開始前に行われる。
API設定は`config/drafter.yaml.example`を参照する。

### 図生成ツール（任意）

最後に`drawio`・`plantuml`・`mmdc`（Mermaid CLI）の有無を確認する。不足は確認のうえ導入する。

| ツール | macOS | WSL・Linux |
|---|---|---|
| `drawio` | `brew install --cask drawio` | GitHubの最新リリースから`.deb`（amd64／arm64）を取得し`apt install` |
| `plantuml` | `brew install plantuml` | `sudo apt install plantuml` |
| `mmdc` | 手順を表示（`npm install -g @mermaid-js/mermaid-cli`） | 同左 |

`.deb`の取得に失敗する場合や未対応のCPUでは、手順の表示のみ行う。
WSLのdraw.ioの起動にはWSLg等のLinux GUI実行環境が必要。[図の生成](figures.md)を参照する。

### 検証状況

macOSは実機で確認済み。WSL・Linuxは自動テスト（OS判定・プロファイル切替・導入コマンド）のみで、
実機は未検証。

## Phase 4: 事前検証

### STEP 1: setupの完了を確認する

```bash
task check
```

`compile:*`・`lint`・`review`・`docker:*`・`create:paper`・`generate:*`は、実行前に同じ検証を行う。
`.env`の有無、`PAPERS_DIR`・`BIB_DIR`・`FONTS_DIR`・`FIGURES_DIR`の設定・絶対パス・存在、
`FONTS_DIR`の必須フォントを確認し、不足を列挙して終了コード1で止まる。
導入・作成・書き込みはしない。`FIGURES_DIR`が未設定なら`<リポジトリ>/figures`を確認する。
タスクごとの要求項目は[配線表](../../tools/go-task/README.md)を参照。

確認事項: 不足があるとき、`Run: task setup`（`task`未導入なら`uv run --script …`）が表示されること。
