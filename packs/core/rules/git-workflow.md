# Git Workflow

## ブランチ運用

- **developブランチから作成する**
- PRのターゲットブランチはdevelop
- リリース用ブランチ（main等）が分離されている場合は、直接ブランチを切ったりpushしない

### ブランチ命名

`<type>/<issue番号>-<short-desc>`（Issue が無ければ `<type>/<short-desc>`）。type は `feat` / `fix` / `refactor` / `perf` / `test` / `chore` / `docs`。英語の kebab-case、50 文字以内。`/dev` はこの規則でブランチを作る。

## コミットメッセージ

```
<type>(<scope>): <description>

<optional body>
```

- type: ブランチ名の type と `ci`
- scope（省略可）: 変更対象のサービス/領域名（例: `backend`, `frontend`, `infra`, `monitoring`, `dev`）
- 日本語で記述（プロジェクト慣習）
- `Co-Authored-By` の行と、Claude のセッションの URL（`Claude-Session:` の行、PR 本文のセッションへのリンク）は、コミットメッセージにも PR の本文にも書かない。`.claude/settings.json` の `attribution` でも止めているが、設定が無い環境でも書かない（セッションの URL はリポジトリの読者には開けず、公開リポジトリに残す必要が無いため）

```
feat(backend): 新規APIエンドポイントを追加してデータ取得を効率化
fix(frontend): フォームバリデーションエラー時の表示を修正
```
