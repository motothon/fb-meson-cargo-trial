---
paths: ["mesonbuild/cargo/version.py"]
---
# Cargo version 変換
- 仕様の正本は `PROBLEM.md` の Interface Description 5。公開する関数名・戻り値の形を変えない。
- バージョン制約の演算子、ワイルドカード、プレリリース、境界値（ちょうど一致・範囲の端）を自分で洗い出してテストする。
- 不正な入力のときの扱いを `PROBLEM.md` で確認し、推測で決めない。
- 呼び出し元（`manifest.py` など）が期待する形式と食い違っていないか確認する。
