---
paths: ["mesonbuild/cargo/toml.py"]
---
# TOML 読込
- 仕様の正本は `PROBLEM.md` の Interface Description 3。公開する関数名・戻り値の形を変えない。
- ファイル不在、構文エラー、空ファイル、文字コードなど異常系を自分で洗い出してテストする。
- 使う TOML ライブラリと Python バージョン（3.10〜3.12）の差を確認する。
- 読み込んだ構造を使う `manifest.py` との契約を確認する。
