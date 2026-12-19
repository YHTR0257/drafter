---
name: plot-figure
description: 論文用の図をPython（matplotlib）で描き、`task generate:fig`で100%で貼れるPNG／SVGを出力する。フォント・文字サイズ・寸法・解像度・置き場の規約。解析結果に依らない模式的なプロット（Blackman図・相図・関数形など）を新規作成・更新するときに使う。概念図はdraw-diagram、解析出力から組む結果図はcompose-figureを使う。
---

# /plot-figure — Python図の作成規約

数式や定義から描ける図をmatplotlibで描く。解析リポジトリの結果をdrafterで描き直さない（compose-figure）。
出力の手順は `docs/operations/figures.md`。

## 1. 置き場

- `FIGURES_DIR/<図名>/code/<図名>.py` にスクリプト、`FIGURES_DIR/<図名>/` に出力を置く。
- 依存はPEP 723形式で宣言する（`# /// script` … `dependencies = ["matplotlib>=3.9,<4"]`）。
- 出力先は `Path(__file__).resolve().parents[1]` で決め、作業ディレクトリに依存しない。
- docstringに再生成コマンド、座標・式の定義、参考文献を書く。

## 2. 寸法と文字

| 項目 | 規約 |
|---|---|
| 縮尺 | `figsize` を最終寸法（inch = pt / 72）にし、論文には100%で貼る |
| 寸法 | 幅434pt（6.0 inch）以内、高さ600pt（8.3 inch）以内 |
| 解像度 | PNGは `dpi=300`。matplotlibがPNGに解像度を書き込む |
| フォント | Arial（日本語はHiragino Sans）。数式も `mathtext.fontset="custom"` でArialにする |
| ラベル・パネル記号・注記 | 10pt |
| 目盛りの数字・凡例 | 8pt |
| SVG | `svg.fonttype="path"`（閲覧環境のフォントに依存しない） |

Arialは `.env` の `FONTS_DIR` から登録し、見つからなければ止める（代替フォントで出力しない）:

```python
FONT_DIR = Path(os.environ.get("FONTS_DIR", ".")).expanduser()
for name in ("arial.ttf", "ariali.ttf", "arialbd.ttf", "arialbi.ttf"):
    if (FONT_DIR / name).is_file():
        font_manager.fontManager.addfont(FONT_DIR / name)
font_manager.findfont("Arial", fallback_to_default=False)
plt.rcParams.update(
    {
        "font.family": "Arial",
        "font.size": 10,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "legend.fontsize": 8,
        "mathtext.fontset": "custom",
        "mathtext.rm": "Arial",
        "mathtext.it": "Arial:italic",
        "mathtext.bf": "Arial:bold",
        "svg.fonttype": "path",
    }
)
```

## 3. 描き方

- 記号は本文と揃え、mathtextで斜体・下付きにする（`$C_{11}$`、`$A_{\mathrm{Z}}$`）。
- 条件・定義の説明は図に書き込みすぎず、キャプションへ回す。
- 色は塗り分けに必要な数だけにし、線種（実線・破線）でも区別できるようにする。
- `matplotlib.use("Agg")` にし、`plt.show()` は使わない。

## 4. 出力と確認

```bash
task generate:fig path=figures/<図名>/code/<図名>.py
```

- `FONTS_DIR` は `.env` から読まれる。直接 `uv run` する場合は環境変数で渡す。
- PNGを開き、文字の重なり・切れ・フォント（Arial）を見る。
- 寸法は `sips -g pixelWidth -g pixelHeight -g dpiWidth` で確認し、幅 ÷ dpi × 72 が434pt以内。
  Python図は `task generate:fig` の寸法警告の対象外なので、必ず自分で確認する。

## 5. 完了前の確認

- [ ] スクリプトが `code/` にあり、PEP 723で依存を宣言している
- [ ] `figsize` が最終寸法で、幅434pt・高さ600pt以内、PNGが300dpi
- [ ] 文字がArialで、ラベル10pt、目盛り・凡例8pt
- [ ] 記号が本文と一致している
- [ ] 実行したコマンドと確認結果を報告に書いた
