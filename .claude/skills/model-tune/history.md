# /model-tune の記録

新しい記録を先頭に追加する。

## 2026-12-22 — Claude Opus 5.6 / Claude Code 2.1.355

**参照した公式情報**
- https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-6 、build-with-claude/effort 、about-claude/pricing
- https://code.claude.com/docs/en/model-config 、sub-agents 、skills

**モデルプロファイル**
- Opus 5.5 で動いているプロンプトは残し、問題が出た箇所だけ変えるのが公式の方針
- effort の既定は 5.5 と同じ `medium`。同じレベルでも考える量は 5.5 と同じではない
- 5.5 より簡潔に書く。コーディングでは、計画を述べる前にツールを呼び始めることがある。検索や文書のツールでは読みすぎることがある
- エイリアスの解決先（Anthropic API の場合）: `opus` は Opus 5.6、`sonnet` は Sonnet 5.6、`haiku` は Haiku 5.5、`fable` は Fable 5.2
- Claude Code の effort の表では、範囲のはっきりした新機能の実装は `medium`、検証が重要な作業や境界条件の出やすい作業（既存コードの不具合修正など）は `high`

**反映した変更**（Issue #23）
- `usage.py` を現行の単価に直し、1 時間のキャッシュ書き込みと、Haiku の 10 万トークン超の単価を分けて計算する
- `/orchestrate` は、範囲と完了条件がはっきりしていて影響の狭い機能追加を `opus` / `medium` で起動する。依存するコードが多く既存の動きも変える変更と、境界条件の多いものは `xhigh` にする（公式の表では、境界条件の出やすい作業の目安は `high`。多いものを `xhigh` にするのはユーザーの判断で、効果は測っていない）。計画の承認を省く条件は、effort を目安にせず、範囲の狭さと除外条件だけで決める
- `/rv` に、`maxTurns` で止まった reviewer の再開と、見ていない範囲の報告を足す
- `/skill-create` の、組み込みコマンドの呼び出しと同名のスキルの説明を直す

**変えなかったもの**
- reviewer の報告ルール、frontmatter、settings、スキル名の衝突には、直す点が無かった
- 原因不明の不具合の調査に使う `opus` / `max` は、`xhigh` で足りるか未確認のまま残した
- 機能追加を `medium` にして品質が保てるかは測っていない

## 2026-11-10 — `/dev` の Plan モードを廃止（Claude Opus 5.5）

**参照した公式情報**
- `claude-api` スキル同梱の `shared/model-migration.md`（Migrating to Claude Opus 5.5、Migrating to Claude Opus 5 → Capability improvements の Agentic coding と Behavioral shifts の Task scope expansion）と `shared/prompt-audit.md`（「plan before acting」は削除対象）
- https://code.claude.com/docs/en/best-practices.md 、permission-modes.md 、goal.md

**判断の根拠**
- Opus 5 系は、タスクの仕様を最初にまとめて渡し、そのまま走らせると最も強い。途中で承認を挟むと、対話の往復が増えて効率も性能も落ちる
- 今のモデルは指示しなくても計画を立て、「先に計画せよ」は計画のしすぎを招く
- Claude Code のベストプラクティスは Plan モードを手順として挙げていない。勧めているのは、完了の条件を最初に書くこと、要件が固まっていなければ先に仕様を詰めること、合否の出るチェックを渡すこと
- 一方で、頼まれていない範囲まで作業を広げる傾向があるので、解釈によって作業が大きく変わるときだけ確認する指示は残す

**反映した変更**
- `/dev` は計画を示したらそのまま実装する。承認を待つのは `--plan` 指定時、取り消しにくい変更（DB スキーマ・公開 API の互換性・データの削除や移行）、Issue の範囲を超える変更、オーケストレータ配下モードのときだけ
- 要件の把握の段階で完了の条件（受け入れ条件と通すチェック）を決め、検証ではそれが通るまで直す
- `--quick` を廃止（既定の動きになった）

## 2026-11-09 — Claude Opus 5.5 / Claude Code 2.1.319

**参照した公式情報**
- https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5
- `claude-api` スキル同梱の `shared/model-migration.md`（Migrating to Claude Opus 5.5、Migrating to Claude Opus 5 → Behavioral shifts、Opus 4.7 → Code review）と `shared/prompt-audit.md`
- https://code.claude.com/docs/en/skills.md 、sub-agents.md 、model-config.md 、settings-reference.md 、worktrees.md

**モデルプロファイル**
- 思考は常にオン。effort が唯一の制御で、既定は `medium`（Opus 5 の `high` 以上の性能）。`xhigh` / `max` は効果を測れた作業だけに使う
- コードレビューに強い（見つけるバグが多く、誤検知が少ない）。一方で「重要なものだけ報告」という指示には字義どおり従い、見落としが増える
- サブエージェントを積極的に使う傾向がある（Opus 5 から）。レビュー・検証・見直しにはサブエージェントを使わず、メインの流れで行うのが推奨
- 長い作業の途中で、経過報告だけを書いてターンを終えることがある
- Claude Code: スキルの `effort` はそのターンのセッション設定を上書きする。メインと別のモデルで動くサブエージェントには、セッションの effort が適用されない。`attribution` を `false` にする書き方は v2.1.281 以降でしか読めない

**反映した変更**（PR #2）
- reviewer は確信度（high / medium / low）付きで網羅的に返し、絞り込みは `/rv` の裏取り段階で行う
- `/dev` のセルフレビューとテストの失敗分析を、サブエージェントなしでメインの流れで行う
- 常にセットで起動していた agent を統合（`clean-arch-guard` → `python-reviewer`、`migration-checker` → `database-reviewer`）。`/rv` の同一 agent の分割起動をやめる
- `/dev`・`/rv` の `effort: high` を削除。`test-runner` に `effort: medium`
- `/dev` に、計画承認後に止まってよい場面を明記
- 強調表現・圧力表現の削除、組み込みコマンド（`/init`, `/code-review`, `/security-review`）との名前衝突の解消
