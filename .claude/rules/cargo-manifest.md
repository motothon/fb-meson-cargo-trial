---
paths: ["mesonbuild/cargo/manifest.py"]
---
# Cargo マニフェスト
- 仕様の正本は `PROBLEM.md` の Interface Description 1。既存のデータクラス・フィールド名を変えない。
- ワークスペース継承、依存の別名、features、target 別依存などの組み合わせを自分で洗い出してテストする。
- `version.py` / `cfg.py` / `toml.py` の公開インターフェースに依存するので、そちらの契約と突き合わせる。
- 必須項目の欠落や型違いのときのエラー処理を `PROBLEM.md` で確認する。
