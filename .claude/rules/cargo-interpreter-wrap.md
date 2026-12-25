---
paths: ["mesonbuild/cargo/interpreter.py", "mesonbuild/wrap/wrap.py"]
---
# Cargo interpreter と wrap 連携
- 仕様の正本は `PROBLEM.md` の Interface Description 4。既存のクラス・メソッドのシグネチャを変えない。
- Cargo.lock の解決、ワークスペースのメンバー、features、生成する Meson 変数名の重複を自分で洗い出してテストする。
- `wrap.py` の変更は既存の wrap 処理を壊さないこと。既存テスト（optiontests など）で回帰を確認する。
- ダウンロードを伴う処理は、外部ネットワークに頼らずテストできる形を考える。
