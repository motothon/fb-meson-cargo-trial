# fb-meson-cargo-trial

- FeatureBench Level 1（Meson の Cargo 連携）のブラインド検証用リポジトリ。
- 仕様の正本は `PROBLEM.md`。インターフェース名・入出力はそこの記述に従う。
- マスクで空になった箇所を実装し、必要なテストはこのリポジトリ内に新しく追加する。

## ローカルテスト
`pip install -e .` のあと、次を実行する（新規追加したテストも実行する）。
`pytest unittests/optiontests.py unittests/failuretests.py unittests/datatests.py unittests/taptests.py`

## 禁止事項
- 外部ネットワークや `mesonbuild/meson` 本家の過去コミットを参照して答えを調べないこと。

## 改善ログ
- 完了時の改善ログは `~/.claude/self-improve/improvement-log.tsv`（`self-improve` スキル）に従う。
