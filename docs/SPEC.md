# SPEC.md

`drafter` の詳細仕様（実装の補足・テスト方針・制約）。日常的なコマンドは
[AGENTS.md](../AGENTS.md)、構成は[architecture](architecture/README.md)、運用は
[operations](operations/README.md)を参照。

## Architecture

### Python package (`src/drafter/`)

モジュールとファイル別の責務は[Pythonモジュール](architecture/drafter/modules.md)を正とする。

### Paper structure (`papers/<name>/`)

Each paper directory contains:
- `main.tex` — top-level document (inputs section files)
- `sections/` — per-section `.tex` files (introduction, method, result, discussion, conclusion)
- `.latexmkrc` — LuaLaTeX build config
- `paper.yml` — optional defaults for go-task (string values)
- `dist/` — build output (gitignored)

Shared bibliography lives in `papers/bib/*.bib`.

### Concept figures (`figures/`, gitignored)

- `blackman-diagram/code/plot_blackman.py`: Blackman diagram の再生成スクリプト。
  `uv run figures/blackman-diagram/code/plot_blackman.py`（Matplotlib はスクリプト内で依存指定）。
  同ディレクトリの親に `blackman_diagram.png`（3000 × 2250 px、300 dpi）と SVG を出力。
  Times New Roman 12pt、10 × 7.5 inch。領域説明・線の注釈・目盛を表示し、軸名は省略する。
  座標は横軸 `C12/C11`、縦軸 `C44/C11`。無応力の立方晶を対象とし、結合の説明は定性的。
  フォントは `FONTS_DIR` の `times*.ttf` またはシステムの Times New Roman を使用する。

### Templates (`templates/`)

- `rules/*.yaml` — section-structure rules (used by the reviewer); one file per section
  (abstract, introduction, method, result, discussion, title)
- `pandoc/defaults.yaml` — Pandoc 変換のデフォルト設定（`from: latex+raw_tex`, `to: docx`）
- `pandoc/nature.csl`・`pandoc/ieee.csl` — DOCX の引用形式。`citation_style`で選択する。
  article の省略時は Nature、その他の体裁は省略時に従来の引用形式を使う。
  [CSL styles](https://github.com/citation-style-language/styles) から無改変で同梱
  （CC BY-SA 3.0、著作者・ライセンス表記は各ファイル内）。設定は[configuration](operations/configuration.md)。
- `msword/` — Pandoc `--reference-doc` に渡す Word テンプレート（**gitignore 対象**）
- `msword/ref/` — 体裁の参照元となる実物の Word 文書。テンプレートを直接編集するのではなく、
  `src/drafter/converter/word_template.py` を正としてここに合わせる

#### DOCX 変換（2段構成）

`from: latex+raw_tex` では Pandoc が `\input{}` を展開せず raw block として保持し、
docx ライターがそれを捨ててしまう（本文が丸ごと消える）。そのため変換は2段構成になっている。

1. `TexParser.resolve_inputs()` で `\input{}` を再帰展開し、`dist/<出力名>.expanded.tex` へ書き出す
2. その中間ファイルを Pandoc に渡す

中間ファイルは `dist/` にあり、削除すれば消える。出力ファイル名から導くため、
出力名が異なる場合は中間ファイルも分かれる。CLIの各DOCX体裁は同じ出力名を使うため並列実行しない。

中間ファイルが `dist/` にある結果、Pandoc の既定の画像探索先も `dist/` になる。
Pandoc は `\graphicspath` を解釈しないので、`cli.py`の
`--resource-path`で`.`と`/workspace/figures`を明示している。

Pandoc は `\tableofcontents` も無視する。本文（`\begin{document}` 以降。なければ全体）に
`\tableofcontents` があれば、`toc.py` が `--toc`・`--toc-depth`・`toc-title` を渡し、DOCX に Word の目次フィールドを入れる。
コメント・verbatim・マクロ定義の中は数えない。
- 深さ: `\tableofcontents` より前の最後の `\setcounter{tocdepth}`。なければ文書クラスの既定値
  （jlreq・article は3、book・report・jsarticle は2、jsbook・ltjsbook は1 など。不明なクラスは章があれば2、なければ3）。
- Pandoc は本文に `\chapter` があると `\section` を見出し2に、`\part` があると見出し3にする。
  `--toc-depth` はこの分だけ `tocdepth` に足す。結果が1未満なら目次を入れない。
- 題名: `\tableofcontents` より前の `\renewcommand{\contentsname}`（LaTeX の命令は除く）。
  なければ和文クラス（jlreq・js*・ltjs*・bxjs* など）は「目次」、他は Pandoc の既定。
- article テンプレートの表紙の上下中央揃え（`cover_page.py`）は、目次より前だけに掛ける。
- 目次の中身は Word で開いて「フィールドの更新」をすると入る。

#### Word テンプレート

`task compile:templates` で `templates/msword/` に3種類を生成する。体裁は
`msword/ref/Graduation_paper_split.docx` で実際に使われているスタイルに合わせている
（本文 Times New Roman + ＭＳ 明朝 12pt、見出し Arial + ＭＳ ゴシック、`第N章` 自動採番）。

| ファイル | 用途 | 本文 | 1行 | 行送り |
|---|---|---|---|---|
| `template-article.docx` | 既定。1段組・章節項の4階層を採番・章ごとに改ページ | 10pt | 45.3字 | 1.67行 |
| `template-review.docx` | 校閲用。1段組・行番号あり・章見出しのみ採番 | 12pt | 40.1字 | 2.00行 |
| `template-short.docx` | ショートペーパー。2段組・章節の2階層を採番・改ページなし | 10.5pt | 21.9字 | 1.67行 |

#### PPTX テンプレート（図表用）

`task compile:templates` で `templates/pptx/thesis-paper-template.pptx` と、PowerPoint のテンプレート形式
`.potx` も生成する（`templates/pptx/` は **gitignore 対象**）。
`src/drafter/converter/pptx_template.py` が python-pptx 同梱の既定テンプレートから組み立てる。
A4 縦（PowerPoint の A4 プリセット 190.5×275.2mm）・各辺 30mm の余白・空白レイアウト「図表」1つだけで、
プレースホルダーや装飾を持たない。フォントは Times New Roman と MS P ゴシック。
配色はテーマ名「Drafter」として定数で定義する。

#### thesis-paper（本文 DOCX + 図表 PPTX）

`compile:docx format=thesis-paper` は、`\input{}` 展開後の TeX（`dist/<名前>.expanded.tex`）に対して、
Pandoc の前に次を行い、`dist/<名前>-figures.pptx` を書き出す。実装は
`converter/thesis_paper.py`（抽出・採番・参照置換・環境除去）と `converter/pptx_figures.py`（組み立て）。

1. `figure`/`table`（`*`付き含む。`%` 内は無視）を出現順に取り出す。1図1PNG・1スライド1件。
2. 番号は原稿のカウンター定義に従う: `\counterwithin`/`\numberwithin` のリセット階層と
   `\renewcommand{\thefigure}`（`\the<level>`・`\arabic{...}`・文字）を読み、`\chapter`・
   `\section`・`\subsection`（`*`なし）を数える。定義がなければ通し番号。解釈できなければ警告して
   通し番号。`\chapter` がある文書は、LaTeX の既定どおり章でリセットして `<章>.<n>`。キャプションなし・
   `\caption*` の図表は番号を付けない（カウンターも進めない）。番号は文字列（`3.2.1-4` 等）で持ち、
   PPTX の caption とDOCX の参照に同じ値を使う。
3. `\ref`・`\autoref`・`\cref`・`\Cref` を `Fig. N`／`Table N` に置換。直前に「図」「表」「Fig.」
   「Table」がある `\ref` は番号のみ（接頭辞の二重化を避ける）。
   節・項と数式のラベルへの参照（`\eqref` は `(N)`）も PDF と同じ番号に置換する。見出しは
   `secnumdepth`（`\setcounter` が優先。jlreq は subsubsection まで、他は subsection まで）に従い、
   番号の付かない見出し（`*` 付き・`\paragraph` 等）の `\label` は直前の番号付き見出しの番号になる。
   `\appendix` 以降の章は A, B, …。数式は `\counterwithin(*){equation}`・`\renewcommand{\theequation}`
   に従って数え、`equation`（`\nonumber`・`\notag`・`\tag` を含むものと `*` 付きを除く）の末尾に
   `\qquad\text{(N)}` を書き込む（Pandoc は `\tag` を DOCX に出さないため）。Word テンプレートの見出し
   番号と書式が違う参照（付録・subsubsection 以下）は警告する。
4. 環境（画像・表）を本文から除き、その位置に `Fig. N <caption>`／`Table N <caption>` を独立した段落
   で残す（caption は LaTeX のまま。`\label` は除く）。DOCX は `template-article.docx` で変換する。
5. 画像・図の問題（画像が見つからない・許可外のパス・壊れたPNG・複数の画像・入れ子のcaption・複数の
   tabular・`\appendix`以降の図表）は全件を列挙して終了する。収まらない表と長すぎるcaptionは、それらを
   直した後に出る。閉じていない `\begin{figure}` は集計行なしで即終了する。未解決の `\input` もエラー。
6. DOCX は一時名に書き、Pandoc の成功後に本来の名前へ移す。PPTX はメモリ上で組み立て、その後に書く。
   失敗時はどちらも更新しない（前回の出力が残る）。`format=thesis-paper` は `--to docx` のみ。

PPTX は `fit_centered` で図を領域の中央に置く。表はネイティブ表で、収まらなければ 11pt から 7pt まで
縮小する。caption は図が下、表が上。

参考 docx から意図的に変えている組版パラメータ:

- **article は余白 25mm（`ARTICLE_MARGIN`）・本文 10pt・行グリッド 333**。PDF の体裁に近づけた
- **余白 1440 → 1134（20mm）**（article 以外）。1440 のままだと 12pt 本文で 1 行 37 字しか入らず短い
- **段間 720 → 425（7.5mm）**。720 は 2 段組には広すぎる
- **行グリッド 466 → 400**（`TIGHT_LINE_PITCH`）。466 は 12pt で約 1.94 行と広すぎる
- **2段組のみ本文 10.5pt**（`COMPACT_BODY_SIZE`）。12pt では 1 段が 17 字しか入らない
  行グリッドも 350（`COMPACT_LINE_PITCH`）に合わせ、article と同じ約 1.67 行の比率にしている

生成物はgitignore対象。`task setup`が`task compile:templates`を自動実行し、Word 3種類と
PPTX／POTX を生成する。再生成は`task compile:templates`。初回DOCX生成も Word の不足時に生成する。
Word の文書プロパティは作成者「drafter」だけに置き換え、PPTX の作成者・更新者も「drafter」とする。

論文ごとの既定は`<PAPERS_DIR>/<paper>/paper.yml`で指定する。
例: `word_template: 0_Article_template.docx`。コマンドライン指定が優先。
テンプレートの体裁を変えるときは docx を直接編集せず `word_template.py` を修正して再生成する。

### 設定ファイル (`config/`)

- `config/drafter.yaml.example` — LLM設定のサンプル。各利用者がコピーして `config/drafter.yaml` を作成する
- `config/drafter.yaml` — 実際の設定（**gitignore 対象**）。`DRAFTER_API_KEY` 環境変数でAPIキーを注入
- llama.cpp の場合は `api_key` 不要（エンドポイントを `http://localhost:8080/v1` に設定するだけ）

### AIエージェント設定

`AGENTS.md`（リポジトリ直下）と `.agents/` を正本とし、ツール固有のパスは相対 symlink で共有する。
編集は常に正本側で行う。

| 正本 | Claude Code | Codex |
|---|---|---|
| `AGENTS.md` | `CLAUDE.md` -> `AGENTS.md` | 正本を直接参照 |
| `.agents/skills/` | `.claude/skills` -> `../.agents/skills` | 正本を直接参照 |
| `.agents/agents/` | `.claude/agents` -> `../.agents/agents` | 共有不可（下記） |
| `.agents/rules/` | `.claude/rules` -> `../.agents/rules`（自動で読み込む） | `AGENTS.md` から参照 |

- カスタムエージェント定義は共有できない。Claude Code は Markdown + YAML frontmatter
  （`.claude/agents/*.md`）、Codex は TOML（`.codex/agents/*.toml`）で形式が異なる。
  `.agents/agents/` は Claude Code 形式の正本とし、Codex 用は `.codex/agents/` に
  TOML の実ファイルとして個別に管理する。symlink や変換ツールは追加しない
- スキルは `<skill-name>/SKILL.md` 形式で共有する。frontmatter の `name` と `description` は必須
- `.claude/settings.json` は Claude 固有のため実ファイルのまま管理する

#### 節単位の論文執筆

論文本文の執筆・改稿は
[write-paper](../.agents/skills/write-paper/SKILL.md) に従い、
節（`\section`）ごとに別の `paper-writer` へ必ず委譲する。
配下の項は同じ担当が執筆し、親は構成管理・統合・節間の整合性確認を行う。
Claude 用の定義は [.agents/agents/paper-writer.md](../.agents/agents/paper-writer.md)、
Codex 用は [.codex/agents/paper-writer.toml](../.codex/agents/paper-writer.toml) を正本とする。
モデルと推論強度は各定義で指定する。
両定義は、内容の受領・根拠確認・構成・執筆・執筆内容の確認の5 Phaseで進める。
共通の文体・番号・参照・記号定義・根拠・再現条件・未取得情報の扱いは
[共通記述基準](../.agents/skills/write-paper/references/writing-standards.md)を参照する。
執筆とレビューの両担当が適用し、不足はorchestratorへ集約する。
本文から日本語・英語を判断し、論文の文体で簡潔かつ一意に記述する。
担当範囲のTeX・Markdown編集、画像の読み取り・生成、配置に必要なコピー・移動を許可する。
生成画像は実測データとして扱わない。実行権限は親のサンドボックス・承認設定に従う。
設定フィールドは [Codex](https://learn.chatgpt.com/docs/agent-configuration/subagents) と
[Claude](https://code.claude.com/docs/en/sub-agents) の公式仕様に従う。

#### 論点別の論文レビュー

`.agents/skills/review-paper/SKILL.md` は、指定項目の専門的妥当性、記述の齟齬、冗長表現、言い換えの重複、図表を
読み取り専用で確認する。箇所・根拠・重要度・最小限の修正案を示し、資料不足は判断保留にする。
既存の `task review`（セクション構造に基づくAIレビュー）とは独立して使う。
`verify-equation` は導出・次元・規約・適用条件を、`verify-citation` は原稿の主張を
引用元PDF・DOI・abstractと照合する。資料不足や判読不能は判断保留とし、確認範囲を明記する。
`verify-results` は本文・図表と元データを、`check-reproducibility` は器具・実験条件と
計算環境・手順を、`check-submission` は投稿先の公式要件と未解決箇所の残存を確認する。
使い分けは[論文執筆のガードレール](operations/paper-guardrails.md)を参照。

#### セッション開始時の同期

`.agents/hooks/start.py` を、Codex の `.codex/hooks.json` と Claude の
`.claude/settings.json` の `SessionStart`（startup／resume）から呼ぶ。
現在のブランチの upstream に `git pull --ff-only --no-rebase --no-autostash` を試みる。
Gitea 固有のAPIや利用者のコミット操作は不要。認証を対話入力せず、15秒で打ち切る。
通信失敗・upstream 未設定・分岐・作業内容との競合などは無視して、セッションを継続する。
merge・rebase・自動stashは行わない。Codex は初回に `/hooks` で hook の信頼確認が必要。
設定形式は [Codex](https://learn.chatgpt.com/docs/hooks) と
[Claude](https://code.claude.com/docs/en/hooks) の公式仕様に従う。

#### Codex カスタムエージェント (`.codex/agents/`)

各 TOML は `name`・`description`・`developer_instructions` を定義する。
`paper-writer` は `gpt-6.2-sol` と `model_reasoning_effort = "medium"` を指定する。
その他はモデルを指定せず親の設定を引き継ぐ。実装用のカスタムエージェントは追加しない。

| エージェント | 役割 |
|---|---|
| `paper-writer` | 指定された1節と配下の項の執筆・改稿。主張と根拠を対応させる |
| `paper-reviewer` | 正確さ・根拠・論理・再現性の読み取り専用レビュー |
| `pr-creator` | 明示指示を受けた差分のコミットと、ユーザー承認後のリモート変更 |

`paper-reviewer` は既存の `drafter.reviewer` と同じくセクション単位で評価し、
日本語の箇条書きで `[重要度: 高/中/低]` と修正案を示す。
構造ルールに加え、専門的な内容の妥当性を評価する。既存の Python レビュー処理は変更しない。
Claude 用も `.agents/agents/paper-reviewer.md` に定義し、両方とも依頼の論点に応じて
数式・引用スキルを使う。執筆担当とは独立して批評し、原稿は編集しない。

### Fonts / Task / Compose builds

- フォントの指定・検証: [設定](operations/configuration.md)、[セットアップ](operations/setup.md)。
- 実行境界・Compose・イメージの配置: [構成](architecture/overview.md)。
  各TaskとCLIの対応は[配線表](../tools/go-task/README.md)を正とする。
- 手順: [セットアップ](operations/setup.md)、[使い方](operations/usage.md)、
  [図生成](operations/figures.md)。
- `uv run drafter <subcommand>`が公開CLI（`pyproject.toml`のconsole script）。
  論文別設定はCLI側で解決し、Taskは引数を渡す。
- ホスト側の`setup`・`create`・`generate`は`drafter`を経由せず、`tools/go-task/<グループ>/`の
  `setup.py`・`create.py`・`generate.py`を`uv run --script`（PEP 723のインライン依存）で直接実行する。
- `generate.py`はdraw.ioのPNGに216dpiのpHYsを書き込み（1単位 = 1pt）、`FIGURE_MAX_WIDTH`・
  `FIGURE_MAX_HEIGHT`（既定438・600pt）を超える図を警告する。
  OS判定とOS別処理は`setup.py`に集約する。

## Testing

テストは`src/drafter/`の構造をミラーした`tests/drafter/`に配置する。
Taskの引数転送は`tests/test_taskfile.py`で実CLIを使わず検査する。
`tools/go-task/<グループ>/*.py`のテストは`tests/setup/`・`tests/create/`・`tests/generate/`に置き、
`importlib`でスクリプトを読み込む。
`scripts/verify-compose.sh`は一時ディレクトリの論文をTaskで作成・検査・出力し、
PDF／DOCXの3体裁、日本語・空白入りパス、ホスト所有権、任意UID、
bib・フォントの読み取り専用マウントと図のマウントを確認する（`FONTS_DIR`が必要）。実論文には触れない。
`TASK_BIN`にgo-taskの実行ファイルを指定できる。未導入時はTaskのテストだけスキップする。

```
src/drafter/                    tests/drafter/
├── common/tex_parser.py    →   ├── common/test_tex_parser.py
├── common/config.py        →   ├── common/test_config.py
├── reviewer/splitter.py    →   ├── reviewer/test_splitter.py
├── reviewer/prompt_builder →   ├── reviewer/test_prompt_builder.py
├── formatter/pipeline.py   →   ├── formatter/test_pipeline.py
├── linter/rules/pandoc_compat→ ├── linter/rules/test_pandoc_compat.py
├── converter/config.py     →   ├── converter/test_config.py（中間ファイルのパス導出含む）
├── converter/thesis_paper  →   ├── converter/test_thesis_paper.py・test_thesis_pipeline.py
├── converter/pptx_figures  →   ├── converter/test_pptx_figures.py
├── converter/toc.py        →   ├── converter/test_toc.py
├── converter/cover_page.py →   ├── converter/test_cover_page.py
└── converter/word_template →   └── converter/test_word_template.py
```

- pytest の設定は `pyproject.toml` の `[tool.pytest.ini_options]` で管理（`pytest.ini` は不要）
- `pipeline.py` は外部依存（API・Pandoc・latexmk）があるためユニットテスト対象外。構成要素を個別にテストする方針
- テストヘルパーは各テストファイル内にローカル定義し、共通 `conftest.py` は設けない（依存関係を明示的に保つ）

## Key constraints

- Papers use **LuaLaTeX** (not pdflatex). The `jlreq` document class is used for Japanese
  typesetting.
- `.tex`, `.pdf`, `.png` files must **not** be committed (enforced by prek hook).
- Python package requires `>=3.12`; type checking is strict mypy
  （`uv run mypy src tools/go-task/*/*.py`）。
- `ruff` line length is 100, target version py311.
- 新しいモジュールを追加したらミラーテストを同時に作成すること。
