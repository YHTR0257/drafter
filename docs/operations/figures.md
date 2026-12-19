# 図の生成

定義元: [図生成処理](../../tools/go-task/generate/generate.py)、
[Task定義](../../tools/go-task/generate/generate.yml)。

## Phase 1: ソースの準備

### STEP 1: 使うツールを確認する

| mode | 必要なツール | 出力設定 |
|---|---|---|
| `drawio` | draw.io Desktopの`drawio` | 各ページのデータ`output` |
| `mermaid` | Mermaid CLIの`mmdc` | `%% output: filename.svg` |
| `plantuml` | PlantUMLの`plantuml` | `' output: filename.svg` |
| `python` | uv | Pythonコードの保存先指定 |

ホストへ事前導入し、PATHから起動できることを前提とする。
`task setup`が不足を検出し、確認のうえ導入する。OS別の導入方法は
[セットアップ](setup.md)の「図生成ツール」を参照する。

確認: `drawio --version`と`plantuml -version`が実行できること。
draw.io Desktop 27.0.2以降はページ番号が1始まり。drafterは自動で切り替える。
PNG出力はdraw.ioは3倍、PlantUMLは300dpiで書き出す。
draw.ioのPNGには216dpi（3倍 × 72）の解像度を書き込む。100%で貼るとdraw.ioの1単位が1ptになる。
draw.ioの文字サイズ（画面上の「pt」）はそのまま紙面のptになるので、100%で使う図はラベルを10にする。
PNGが`FIGURE_MAX_WIDTH`×`FIGURE_MAX_HEIGHT`（既定438 × 600pt、jlreqのA4本文領域）を超えると警告する。出力は残る。
PDF出力は1単位 = 0.75ptで、PNGと縮尺が異なる。100%で使う図はPNGで書き出す。
WSL・Linuxでの動作は未検証。

図の置き場は`.env`の`FIGURES_DIR`で指定する（省略時は`<リポジトリ>/figures`）。
リポジトリ内の`figures/`は`.gitignore`の対象で、図のソースと出力はコミットされない（ローカルのみ）。

### STEP 2: 出力名をソースに設定する

入力は`FIGURES_DIR`（既定は`figures/`）配下に置く。Taskには入力パスだけを指定する。
出力先はソースファイルのディレクトリからの相対パスで、SVG／PNG／PDFを指定する。

draw.ioは何も選択していない状態でDiagramのEdit Dataを開き、`output`を追加する。
複数ページでは各ページに異なる出力名を指定する。圧縮XMLも読み込める。

Mermaidの例:

```text
%% output: flow.svg
flowchart LR
  A --> B
```

Pythonの例:

```python
from pathlib import Path
import matplotlib.pyplot as plt

plt.plot([0, 1], [0, 1])
plt.savefig(Path(__file__).with_name("plot.svg"))
```

確認事項: Pythonはコードで出力名・形式を決める。依存は必要に応じてPEP 723形式で宣言する。
Pythonの図はPNGの解像度を書き換えず、寸法の警告も出さない。規約はskill `plot-figure`。

## Phase 2: 生成

### STEP 1: モードと入力を指定する

```bash
task generate:fig path=figures/model/model.drawio
task generate:fig:drawio path=figures/model/model.drawio
task generate:fig:mermaid path=figures/flow/flow.mmd
task generate:fig:python path=figures/plot/plot.py
task generate:fig:plantuml path=figures/model/model.puml
```

確認事項: ソース内の指定どおりにファイルが出力されること。
直接実行は`uv run --script tools/go-task/generate/generate.py --path <path>`。
拡張子で自動判別し、`--mode`で明示指定できる。PlantUMLの出力指定は単一行コメントに書く。
Pythonはソースのディレクトリを作業ディレクトリとして実行する。
draw.io／Mermaid／PlantUMLの出力は`FIGURES_DIR`配下に限定する。
