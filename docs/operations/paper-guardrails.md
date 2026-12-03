# 論文執筆のガードレール

定義元: [共有スキル](../../.agents/skills/)、
[Claudeの批評担当](../../.agents/agents/paper-reviewer.md)、
[Codexの批評担当](../../.codex/agents/paper-reviewer.toml)。

## 検査の使い分け

| スキル | 対象 | 主な確認内容 |
|---|---|---|
| `review-paper` | 指定論点・節 | 妥当性、節をまたぐ齟齬、冗長表現 |
| `verify-equation` | 指定式とその周辺 | 導出、次元、規約、成立条件、本文との対応 |
| `verify-citation` | 主張と引用元 | 原稿・引用元PDF・DOI・abstractの対応と支持範囲 |
| `verify-results` | 本文・図表と元データ・解析出力 | 数値・単位・母数・丸め・不確実性の一致 |
| `check-reproducibility` | 実験・計算手法 | 器具・装置、実験条件、入力・コード・環境・再生成手順 |
| `check-submission` | 投稿原稿・提出物 | 公式投稿要件、申告事項、未取得情報・仮画像・未解決参照の残存 |

執筆・レビューの両方で[共通記述基準](../../.agents/skills/write-paper/references/writing-standards.md)
を適用する。器具・実験条件・引用の不足はorchestratorを通じて執筆者に確認する。
結果未取得時は明示的プレースホルダーを使い、画像は共通の仮画像を再利用する。

Codexは `$verify-equation`、Claudeは `/verify-equation` のように指定する。
スキル名・原稿・確認範囲・一次資料を一緒に伝える。例:

```text
verify-equation で、原稿の式(3)について、定義域・次元・式(2)からの導出を確認してください。
verify-citation で、考察の引用[12]が対象文を支持するか、引用元PDFとDOIのabstractで確認してください。
```

DOIは文献の識別子であり、DOIの存在だけでは主張の支持を確認できない。
Crossrefに登録されたabstractは取得できるが、未登録の場合もある。
[Crossrefのメタデータ仕様](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)と
[abstract仕様](https://www.crossref.org/documentation/principles-practices/best-practices/abstracts)。

## 判定と独立した批評

- 確認済みの範囲と未確認の範囲を分ける。資料不足は判断保留とし、問題なしに含めない。
- 数値的一致・次元一致と証明を区別する。abstractだけで詳細な数値・機序まで保証しない。
- 根拠には原稿の箇所、引用元の版・ページ・式番号、URL・DOI・取得日を付ける。
- `paper-reviewer` には対象原稿と一次資料、確認項目を渡す。
  執筆担当の結論を正解として渡さず、反例・仮定・限界を独立に確認させる。
- 批評担当は原稿を編集しない。執筆担当が指摘の根拠を確認して修正し、変更箇所を再検査する。
  エージェント間の合意だけでは検証済みにしない。
- 原稿・取得PDF・検査報告はローカルで扱い、Giteaへの投稿は別途依頼時に行う。

引用は主張と対応する原典に基づいて確認する。
[ORIの引用に関する指針](https://ori.hhs.gov/ethically-questionable-citation-practices)も参照。

## 検査手順の正本

- [verify-results](../../.agents/skills/verify-results/SKILL.md)
- [check-reproducibility](../../.agents/skills/check-reproducibility/SKILL.md)
- [check-submission](../../.agents/skills/check-submission/SKILL.md)

元データがなければ再計算は判断保留とする。手順の記載確認と再実行確認を区別する。
投稿要件は投稿先・論文種別・研究デザインに適用される公式規定だけを使う。
