---
paths: ["mesonbuild/cargo/cfg.py"]
---
# Cargo cfg 条件式
- 仕様の正本は `PROBLEM.md` の Interface Description 2。既存の字句解析・IR クラスとの整合を保つ。
- 入れ子の `all` / `any` / `not`、比較、未知のキー、空の条件など境界を自分で洗い出してテストする。
- 構文エラー時の例外の種類は `PROBLEM.md` と既存コードに合わせる。
- 評価結果を使う側（`manifest.py` / `interpreter.py`）との契約を確認する。
