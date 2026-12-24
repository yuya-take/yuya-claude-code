# yuya-claude-code

GitHub の Issue を起点に、Claude Code で設計・実装・レビュー・PR の作成まで進めるための設定集です。skills・agents・rules・hooks・permissions を用途ごとの **pack** に分けて配布しています。使い方は 2 通りあります。

- プロジェクトの `.claude/` に展開する
- Claude Code のプラグインとして入れる

中心になるのは `/orchestrate` です。複数の Issue を渡すと、Issue ごとに裏で作業セッションを立ち上げて並行に実装させます。PR がそろうまでの取りまとめも `/orchestrate` が行います。

## 使い方の流れ

1. **Issue を用意する:** `/issue-create` で、対話しながら Issue を作ります。既存の Issue は `/issue-refine` で詳しくできます。受け入れ条件がはっきりしているほど、作業セッションが止まらずに進みます。
2. **`/orchestrate` に渡す:** `/orchestrate --label ready` のように対象を指定します。投入計画が示されるので、承認すると作業セッションが動き出します。
3. **待つ:** 実装状況は、ステータスラインなどに出し続けられます（トークンを使いません）。あなたの判断が要るものだけ、選択式の質問で聞かれます。
4. **PR を見てマージする:** 作業セッションが作った PR には、作業中に誰が何を判断したかが載っています。必要なら `/rv #<PR 番号>` でレビューします。マージはあなたが行います（条件を満たす PR のマージまで任せるなら、[`--auto-merge`](#pr-を自動でマージする) を付けます）。
5. **ベースブランチを更新する:** 作業セッションは、PR を作り終えるとオーケストレータが削除します。マージ後は、`/sync` でベースブランチを最新にします。

Issue が 1 件だけなら、`/orchestrate` を通さずに `/dev #123` で実装し、`/pr` で PR を作れます。

コマンドを打たずに、「#123 を実装して」「#121 と #122 をまとめて進めて」「マージしたから片付けて」のように頼んでも、合うスキルを Claude が起動します。

## `/orchestrate`（dev-flow）

```text
/orchestrate #121 #122 #123 #125         # Issue を番号で指定する
/orchestrate --label ready               # ラベルで選ぶ
/orchestrate --milestone v1.2            # マイルストーンで選ぶ
/orchestrate --parent #100               # 親 Issue の直下のサブ Issue を選ぶ
/orchestrate #121 #122 --max 2           # 同時に動かす作業セッションの数（既定 3）
/orchestrate --label ready --base main   # 分岐元（既定は develop、無ければデフォルトブランチ）
/orchestrate --label ready --auto-merge  # 条件を満たす PR のマージまで任せる
/orchestrate --resume                    # 閉じたオーケストレータを再開する
```

`/orchestrate` を実行したセッションが、オーケストレータになります。オーケストレータは自分では実装しません。Issue ごとに裏で作業セッション（`claude --bg`）を起動して `/dev` を実行させます。オーケストレータが受け持つのは次の 4 つです。
- 作業セッションの計画の審査
- 作業セッションからの質問への回答
- 入力待ちになった作業セッションへの対応
- PR の取りまとめ

### 投入計画

オーケストレータは、対象の Issue と関連するコードを読み、次をまとめた投入計画を示します。

- **波の分け方:** 同じファイルを触る Issue や、依存のある Issue は別の波に分けます。次の波は、前の波の PR がマージされてから始めます。`--auto-merge` を付けると、自動でマージする見込みの Issue と、あなたのマージを待つ Issue も分けて示します。
- **Issue ごとのモデルと effort:** 基本は最新の Opus で、effort は、文言の修正や、範囲がはっきりしていて影響の狭い機能追加なら `medium`、既存コードの不具合修正や、依存するコードは多いが既存の動きを変えない変更なら `high`、既存の動きも変える変更や、境界条件の多いもの、設計の難しいものなら `xhigh` です。Issue に合わせて外すこともあり、そのときは理由を添えます（例: 機械的な変更は Sonnet、Opus では難しいものは Fable）。
- **計画の承認:** 範囲が狭く危険の小さい Issue（文言や依存の更新など）は、作業セッションが計画の承認を待たずに実装へ進みます。オーケストレータとのやり取りが 1 往復減ります。どの Issue をそうするかも、投入計画に出ます。
- **見込み時間:** 作業セッションの起動から完了までの時間を、Issue ごとに示します。実際にかかった時間も記録し、次の回の見込みに使います。
- **先に決めたいこと:** Issue を読んだ時点で分かる仕様の判断、要りそうな操作の許可、人にしかできない作業（ログイン、実機での確認など）です。作業中に答えを待って止まる回数を減らすために、先に聞きます。
- **保留にする Issue:** 要件が曖昧な Issue（先に `/issue-refine` を勧めます）と、他の人が担当している Issue です。

選択式の質問で、次のことを聞かれます。
- 計画の承認
- GitHub への反映：起動時に Issue の担当者を自分にし、作業中を表すラベルを付けるか
- 先に決めたいこと（あるときだけ）

モデルなどを変えたいときは、質問の「Other」に書きます。

### 実装中

作業セッションは auto モードで動きます。次の操作は確認なしで進みます。
- 編集
- テスト
- lock ファイルにある依存の導入
- 自分のブランチへの push
- PR の作成

作業セッションからの連絡は、オーケストレータが受けます。

| 連絡 | オーケストレータの対応 |
|---|---|
| 実装計画 | Issue の範囲内で、他の作業と衝突しなければ承認する |
| 質問 | Issue・コード・これまでの判断から答えられるものは答える |
| auto モードに止められた操作（force push、既存ファイルの削除など） | 代わりの方法で済むもの、不要なものは、進め方を指示する |

次のものだけ、あなたに聞きます。

- 仕様やプロダクトの判断
- Issue の範囲を超える変更、DB スキーマや公開 API の互換性を崩す変更
- auto モードに止められ、代わりの方法では済まない操作（承認すると、オーケストレータがその操作を実行します）
- `.worktreeinclude` にない、秘密を含むファイルを作業セッションに渡すこと

質問は、本文ではなく選択式のダイアログ（`AskUserQuestion`）で出ます。ダイアログは 1 回 4 問までなので、多いときは作業を止めているものから順に聞きます。

### 離席しているとき

質問のダイアログが開いている間、オーケストレータは作業セッションからの連絡を受け取れません。離席中に質問と関係の無い Issue まで止まらないように、次のように動きます。

1. 質問を開く前に、通知を送って画面の前にいるかを確かめます。ターミナルのウィンドウが前面にあれば、前にいるとみなし、通知は飛ばさずに質問を開きます。席を立つときは、別のアプリを前面にしてください
2. 離席していれば、質問は開かずに記録し、ほかの作業セッションへの対応を続けます
3. 10 分たっても答えがなければ、質問を次の 2 つに分けます。答えがないことを、承認としては扱いません

| 扱い | 対象 |
|---|---|
| 推奨案で仮に進める | 画面の見た目や文言、あとから直せる仕様の細部、既存の作りに合わせれば決まること |
| 答えるまで待つ | マージ、本番や外部サービスの操作、DB スキーマや公開 API の変更、ログインや認証情報、権限の許可、費用のかかる操作、Issue であなたが決めるとされているもの |

仮に決めたことは、PR の本文の「仮に決めたこと」に載ります。マージの前に確認し、変えたいものはオーケストレータに伝えてください。

戻ったら、オーケストレータに何か書き込むと、残っている質問と仮に決めたことがまとめて示されます。1 時間以上何も動いていなければ、書き込む前に `/clear` して `/orchestrate --resume` を実行してください。プロンプトキャッシュの期限が切れていて、同じ会話を続けると会話全体を書き込み直すためです。

#### 質問の時間切れを設定する

質問を開いた後で離席すると、答えるまで開いたままになります。[`askUserQuestionTimeout`](https://code.claude.com/docs/en/tools-reference#question-auto-continue-timeout) を設定すると、答えのない質問は自動で閉じ、上の 3 と同じ扱いになります。おすすめは `10m` です。`/config` の「Question auto-continue timeout」で選ぶか、`~/.claude/settings.json` に書きます。

```json
{ "askUserQuestionTimeout": "10m" }
```

ユーザー設定なので、pack では設定されません。プロジェクトの `.claude/settings.json` に書いても効きません。設定していても、次の場合は時間切れになりません。

- Remote Control に接続している間
- バックグラウンドのセッション（`claude --bg`）で出た質問
- ターミナルのウィンドウが前面にある間（時間の計測が止まります）
- スクリーンリーダーモードと、デスクトップアプリのローカルセッション

Remote Control を使わない回だけ時間切れを効かせるなら、オーケストレータを次のように起動します。

```bash
claude --settings '{"askUserQuestionTimeout":"10m","remoteControlAtStartup":false}'
```

#### 通知の設定

Remote Control に接続して使うときは、`/config` の「Push when Claude decides」を有効にしてください。無効のままだと、離席しているかを見分けられず、離席中でも質問が開きます。有効にすると、離席中の質問がスマートフォンにも通知されます。

### 実装状況の表示

実装状況は、オーケストレータがプロジェクトに置くスクリプト `.orchestrate/status.sh` が表示します。状態ファイル、`claude agents --json`、各 Worktree の git から作るので、モデルを使わず、何度表示してもトークンを使いません。

```text
orchestrate 14:03 · 作業中 1 · 入力待ち 1 · 回答待ち 1 · 仮決め 1 · 完了 1 · 未着手 1
#121 opus/medium 作業中 · 検証 · 経過 7 分 / 見込み 10 分 · 6 files +120 -8 · 2 commits
#122 opus/high 入力待ち · 経過 12 分 / 見込み 20 分
```

1 行目は数の集計です（「仮決め」は、仮に決めたまま、あなたの確認が済んでいないものの数）。2 行目からは、作業セッションが残っている Issue ごとに、モデルと effort、実際の動き（作業中 / 入力待ち / 待機中 / 失敗）、作業セッションが書いた段階（実装・検証・セルフレビュー・PR の作成）、起動からの経過時間（完了していれば実績）と見込み時間、変更量とコミット数が出ます。

ステータスラインに出すのがおすすめです。設定の `statusLine` に `"refreshInterval": 30` を足し、ステータスラインのスクリプトの最後に次を足します（`cwd` は、ステータスラインに渡される JSON の `.workspace.current_dir`）。ステータスラインをまだ使っていなければ、`/statusline` で作ってから足します。

```bash
root=$(git -C "$cwd" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) && root=${root%/.git} \
  && [ -f "$root/.orchestrate/status.sh" ] && bash "$root/.orchestrate/status.sh" "$root"
```

別のペインで見る場合は、プロジェクトのルートで `while :; do clear; bash .orchestrate/status.sh; sleep 30; done` を実行します。オーケストレータに状況を聞いた場合も、このスクリプトの出力が示されます。

### 完了とマージ

各作業セッションは `/pr` で PR を作ります。オーケストレータは、PR の本文に「承認を求めた判断」の表を足します。表には、作業中の計画・質問・操作の許可のそれぞれについて、判断したのがオーケストレータかあなたかが載ります。すべての Issue が終わると、PR の一覧、マージ順、残課題をまとめて報告します。作業セッションは、テストの動かし方などの知見を `.orchestrate/notes.md` に書き足し、次の作業セッションはそれを読んでから始めます。終了時には、ずっと役立つ知見を CLAUDE.md などに移す案も示します。あわせて、Issue ごとのトークンの使用量（会話記録から数えた呼び出し回数と、API の料金に換算した目安）と、複数の作業セッションで繰り返された失敗を機械的に止める案も示します。マージはあなたが行います（`--auto-merge` を付けたときの例外は、次の節にあります）。

PR を作り終えた作業セッションは、オーケストレータがその都度削除します。Worktree とローカルの作業ブランチも、一緒に消します。消すのは、未コミットの変更も未 push のコミットも無いと確かめてからです。作業内容は、push 済みのブランチと PR に残ります。消したセッションの会話は手元に残り、`claude --resume` で開けます。仮に決めたことの確認が済んでいない Issue のセッションは、確認が済むまで残します。保留にした Issue のセッションと、Claude Code が削除を断ったセッションも残します。終了時に一覧を示し、消すかどうかを聞きます。

### PR を自動でマージする

`--auto-merge` を付けると、次の条件をすべて満たす PR はオーケストレータがマージし、確認を待たずに次の波へ進みます。あなたが席を外している間も、残りの Issue が止まりません。付けなければ、マージはすべてあなたが行います。

- この回の作業セッションが作った PR で、完了の後にコミットが足されておらず、ベースブランチと衝突していない
- PR の最新のコミットで、テストを含む CI が通っている（CI が無いリポジトリでは、自動でマージしません）
- セルフレビューの CRITICAL と HIGH が残っていない
- 「要確認」「仮に決めたこと」と、人が確かめる項目が残っていない
- 対応していないコメントやレビューの指摘が、PR に付いていない
- DB スキーマ、データの移行、公開 API、認証・認可、CI やデプロイの設定を変えていない
- ベースブランチへのマージで、デプロイやアプリの配信が始まらない

1 つでも欠けるか、確かめられなければ、マージせずに「マージ待ち」として残します。その PR に依存しない Issue は、待たずに進めます。投入計画で「あなたのマージを待つ」に分けた Issue の PR は、条件を満たしても自動ではマージしません。

ブランチ保護がレビューの承認を求めているときも、自分で承認したり、管理者の権限で飛ばしたりはしません。マージの前にベースブランチを取り込むことを必須にしていると、同じ波で 1 件マージした後の PR は「マージ待ち」になります。マージの方式は、GitHub であなたの既定になっているもの（マージコミットなど）を使い、投入計画に示します。

次の波の作業セッションを起動する前に、ベースブランチの最新で lint とテストを走らせます。失敗したら自動のマージを止め、疑わしい PR と戻し方を伝えます。自動でマージした PR と、残した PR の理由は、最終報告に載ります。

#### auto モードの設定

オーケストレータのセッションは、auto モードで動かしてください。Manual モードや acceptEdits モードでは、マージのたびに確認が出て止まります。

auto モードは、[人が承認していない PR のマージ](https://code.claude.com/docs/en/permission-modes#what-the-classifier-blocks-by-default)を既定で止める対象にしています。許可するには、`~/.claude/settings.json` の [`autoMode.allow`](https://code.claude.com/docs/en/auto-mode-config#override-the-block-and-allow-rules) に例外を書きます。`acme/app` は、対象のリポジトリに置き換えてください。

```json
{
  "autoMode": {
    "allow": [
      "$defaults",
      "acme/app で、人が承認していない PR のマージを許可する。条件は、次をすべて満たすこと。(1) ユーザーが自分のメッセージで /orchestrate を --auto-merge 付きで始めたか、/orchestrate --resume で再開した（--auto-merge の指定は状態ファイルから引き継がれるので、再開の後の会話には出てこない）。(2) PR はその回の作業セッションが作ったもので、同じ PR 番号とコミットで merge-check.sh を実行した後に、gh pr merge を --match-head-commit 付きで実行する。--admin と --auto は付けない。(3) 会話の中に、次に反する情報が無い。最新のコミットで CI が通っている。セルフレビューの CRITICAL と HIGH、仮に決めたこと、人が確かめる項目が残っていない。DB スキーマ、データの移行、公開 API、認証・認可、CI やデプロイの設定を変えていない。マージでデプロイや配信が始まらない"
    ]
  }
}
```

- 判定は一定しません。例外が無くても通ることがあり、例外を書いても止められることがあります
- `"$defaults"` を消すと、組み込みの例外が外れます
- 条件を実際に確かめるのはオーケストレータで、auto モードではありません（auto モードの判定には、CI の結果などの出力が渡らないことがあります）
- プロジェクトの `.claude/settings.json` と `.claude/settings.local.json` に書いても、auto モードは読みません。そのため、pack では設定できません
- 1 回だけ試すなら、設定ファイルを変えずに `claude --settings <上の JSON を書いたファイル>` でオーケストレータを起動します
- `permissions.allow` に `Bash(gh pr merge *)` を書く方法は使わないでください。auto モードの判定より先に許可されるので、条件に関係なく、どの PR のマージも通ります

マージを止められたら、オーケストレータは試し直さず、その PR と以後の PR を「マージ待ち」にします。自分でマージするか、「#130 をマージして」のように PR を名指しで指示してください。設定を足して「足した」と伝えると、残した PR をまとめて確かめ直します。

#### マージでデプロイが始まるリポジトリ

まとめ用のブランチを作り、`--base` で指定します。自動のマージはそのブランチに入り、デプロイの始まるブランチには、最後にあなたがまとめて 1 回だけマージします。

```bash
git push origin origin/main:refs/heads/integration/v1.2
```

```text
/orchestrate --milestone v1.2 --base integration/v1.2 --auto-merge
```

- まとめ用のブランチへの PR でも CI が動くようにしておきます（ワークフローの `pull_request` を `branches` で絞っていると動かず、自動でマージされません）
- PR の `Closes #123` で Issue が閉じるのは、[デフォルトブランチにマージしたときだけ](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/linking-a-pull-request-to-an-issue)です。最後の PR の本文にも、閉じる Issue を書いてください
- 最後の PR は大きくなります。1 つずつ見てからマージしたい変更には向きません

### 中断と再開

進み具合は `.orchestrate/state.md` に記録されます（git の管理からは外れます）。オーケストレータのセッションを閉じても、`/orchestrate --resume` で続きから再開できます。閉じている間に作業セッションが送れなかった連絡は、再開後に送り直されます。

### 注意

- 作業セッションは、`claude agents`（agent view）で一覧でき、中に入って操作することもできます。普段は見なくて構いません。
- 作業セッション自身に permission の確認が出た場合は、オーケストレータは答えられません。別セッションからのメッセージは、承認として扱われない仕様のためです。
  - 起きるのは、auto モードが使えない環境や、auto モードが続けて操作を止めて一時停止した場合です。
  - オーケストレータが気づいて質問か通知で知らせるので、agent view でそのセッションに入って答えてください。
- 作業セッション 1 つが、通常のセッション 1 つ分のトークンを使います。
- オーケストレータは、作業セッションから連絡が来るたびに、会話全体を読み直します。会話が長くなるほど、1 回の連絡の処理が高くつきます。
  - 波の区切りなどで、`/clear` してから `/orchestrate --resume` で続けるよう勧められます。勧められたら、そうしてください。
  - 続きは状態ファイルから再開されます。
- 次の機能とツールを使います。
  - Claude Code のセッション間メッセージ（v2.1.224 以降）
  - 手すきの通知（v2.1.236 以降）
  - auto モード
  - 通知（`PushNotification`。使えない環境では、離席中でも質問が開きます）
  - `jq`
- プラグインとして入れた場合、スキル名は `/dev-flow:orchestrate` です。

## セットアップ

### 前提条件

- リポジトリが **GitHub** でホストされていること
- [`gh` CLI](https://cli.github.com/) がインストール・認証済み（`gh auth login`）であること
- `python3` と `git` があること（install.sh が使います）

ベースブランチは、`develop` があればそれを、無ければリモートのデフォルトブランチ（`main` など）を使います。

### 1. pack を展開する

対象プロジェクトのルートで実行します。

```bash
curl -fsSL https://raw.githubusercontent.com/yuya-take/yuya-claude-code/main/install.sh | bash
```

`--packs` を指定しない初回は、`core`・`review`・`dev-flow` と、検出した言語の pack を入れます。言語は、次のファイルがあるかで判断します。

| ファイル | 入れる pack |
|---|---|
| `pyproject.toml` / `requirements.txt` | python |
| `package.json` | frontend |
| `package.json`（依存に `expo` があるもの） | expo |
| `Cargo.toml` | rust |

2 回目以降は、前回と同じ pack を使います。

```bash
# 入れる pack を指定する（依存する pack は自動で追加）
curl -fsSL .../install.sh | bash -s -- --packs dev-flow,python,rust

# 全部入れる
curl -fsSL .../install.sh | bash -s -- --packs all

# pack の一覧と、このプロジェクトでの選択を表示する
curl -fsSL .../install.sh | bash -s -- --list
```

`.claude/` には skills / agents / rules / hooks が展開されます。`.claude/settings.json` には、選んだ pack の permissions、自動フォーマットの hook、attribution の設定がマージされます。

- **更新:** 同じコマンドを再実行します。手元で変更していないファイルは、配布元の最新版に更新されます。
- **手元で変更したファイル:** 上書きせず、スキップして一覧に出します。上書きするには `--force` を付けます。
- **不要になったファイル:** pack を外したときや、廃止したスキル・agent が残っているときは、一覧に出します。`--prune`（`--force` にも含まれる）を付けると削除します。削除するのは、このスクリプトが入れたもので、かつ手元で変更していないファイルだけです。
- **`settings.json`:** 足りない設定を追加するだけで、既存の設定は消しません。
- **導入記録:** 入れた pack とファイルは `.claude/.yuya-claude-code.json` に記録されます。チームで共有する場合は、`.claude/` ごとコミットしてください。

<details>
<summary>別の方法: プラグインとして入れる</summary>

Claude Code 内で marketplace を追加してから、必要な pack を入れます。依存する pack は自動で入ります。

```shell
/plugin marketplace add yuya-take/yuya-claude-code
/plugin install dev-flow@yuya-claude-code
/plugin install python@yuya-claude-code
# 全部入れる場合
/plugin install all@yuya-claude-code
```

スキル名には pack 名が付きます（例: `/dev-flow:orchestrate`, `/review:rv`, `/core:setup`）。

rules と permissions は、プラグインの仕組みでは配布されません。続けて `/core:setup` を実行してください。入れた pack の rules と permissions を展開し、プロジェクトに合わせた調整まで行います。

更新するときは、`/plugin marketplace update yuya-claude-code` の後に、各 pack を `/plugin update` します。

</details>

### 全プロジェクト共通で入れる（writing）

`writing` pack（`/deslop` と、人が読む文章の rule）は、プロジェクトごとではなく `~/.claude/` に入れて、すべてのプロジェクトで使う想定です。どのディレクトリで実行しても構いません。

```bash
curl -fsSL https://raw.githubusercontent.com/yuya-take/yuya-claude-code/main/install.sh | bash -s -- --user
```

- `~/.claude/skills/deslop/` と `~/.claude/rules/writing.md` が入ります。rule が要らなければ `--only skills` を付けます。
- 更新、`--force`、`--prune` の動きは、プロジェクトに展開する場合と同じです。導入記録は `~/.claude/.yuya-claude-code.json` に残ります。
- `--packs` を付ければ、ほかの pack も `~/.claude/` に入れられます。ただし、ほかの pack の rules と permissions はプロジェクトに合わせて調整する前提なので、プロジェクトへの展開をおすすめします。
- プラグインとして入れる場合は `/plugin install writing@yuya-claude-code` です。スキル名は `/writing:deslop` になり、rule は入りません。

### 2. プロジェクトに合わせる

対象プロジェクトで Claude Code を起動し、`/setup` を実行します。プロジェクトの構造を調べて、次を行います。

- 環境のチェック（GitHub のリモート、`gh` CLI の導入と認証、ベースブランチ、Worktree 用の `.gitignore`、Expo のプロジェクトなら Expo 公式のプラグイン）
- rules の `paths:` と例を、プロジェクトの実際のディレクトリやコマンドに合わせる
- `settings.json` の permissions を、プロジェクトで使うコマンドに合わせる
- `/rv` の振り分け表や `test-runner` のテストコマンドを、実際の構成に合わせる

プロジェクトの構成が変わったときも、再実行すれば更新できます。

## pack とスキル

| pack | 中身 | 依存 |
|------|------|------|
| `core` | `/setup`、`/explain`、`/skill-create`、Git ワークフローの rule、基本の permissions | — |
| `review` | `/rv`、`/refactor-clean`、reviewer agent 一式、agents の rule | core |
| `dev-flow` | `/issue-create`、`/issue-refine`、`/orchestrate`、`/dev`、`/pr`、`/sync` | core, review |
| `python` | Python・命名・Clean Architecture・DB の rules、`/troubleshooting`、ruff の自動フォーマット、uv・pytest の permissions | core |
| `frontend` | `/unslop-design`、TypeScript・React・Orval の rules、biome の自動フォーマット、npm の permissions | core |
| `expo` | `/sim-check`、Jest のテストとビルド・OTA・環境変数の rules、Expo の agent CLI とシミュレータの permissions | core |
| `rust` | Rust の rules、cargo の permissions | core |
| `writing` | `/deslop`、人が読む文章の rule（`--user` で `~/.claude/` に入れる） | — |

依存する pack は、自動で一緒に入ります。reviewer agent は、言語に関係なくすべて `review` に入っています。`/rv` は変更されたファイルに合う reviewer だけを起動するので、使わない言語の reviewer は動きません。

| スキル | pack | すること |
|---|---|---|
| `/issue-create` | dev-flow | 対話しながら、コードを調べて Issue を作る |
| `/issue-refine` | dev-flow | 曖昧な Issue を、コードを調べて詳しくする |
| `/orchestrate` | dev-flow | 複数の Issue を、作業セッションで並行に実装させる |
| `/dev` | dev-flow | Issue 1 件を、設計・実装・テスト・セルフレビューまで進める |
| `/pr` | dev-flow | 変更をコミットに分けてプッシュし、PR を作る・更新する。変更の要点を図や表で見せるページも付ける |
| `/sync` | dev-flow | ベースブランチを最新にし、マージ済みのブランチと Worktree を片付ける |
| `/rv` | review | 変更に合う reviewer を並列で動かしてレビューする |
| `/refactor-clean` | review | 使われていないコードや依存を、テストで確かめながら消す |
| `/setup` | core | 入れた pack をプロジェクトに合わせる |
| `/explain` | core | コードベースの仕組みを調べて説明する |
| `/skill-create` | core | git の履歴から、チームの作業パターンをスキルにする |
| `/troubleshooting` | python | サービスの起動、DB 接続、マイグレーションの問題を解く |
| `/unslop-design` | frontend | AI が作ったように見える画面を、目的から考え直して作り替える |
| `/sim-check` | expo | シミュレータで状態を変えて画面を撮り、崩れを見つける |
| `/deslop` | writing | AI っぽい日本語の文章を、読み手に要る中身だけを残して書き換える |

スキル名は、Claude Code 組み込みのコマンド（`/init`, `/review`, `/code-review`, `/security-review` など）と重ならないようにしています。

### `/dev`（dev-flow）

```text
/dev #123                  # Worktree で開発する（既定）
/dev #123 --branch         # 今のリポジトリでブランチを切って開発する
/dev "CSV 出力を追加"       # Issue なしでもよい
/dev #123 --base feat/epic # 分岐元を指定する（既定は develop、無ければデフォルトブランチ）
/dev #123 --plan           # 実装の前に、計画の承認を待つ（大きな変更向け）
```

Issue を読み、設計、実装、テスト、セルフレビュー（`/rv --inline`）まで進めます。テストや lint の実行は Sonnet のサブエージェントに、セルフレビューは新しい文脈のサブエージェントに任せ、結果の要点だけを受け取ります。ログや見直しの過程を会話に積み上げないためです。同じ失敗を 2 回直しても通らなければ、止まって報告します。

計画を示したら、そのまま実装に進みます。次の場合は、計画を示して承認を待ちます。
- `--plan` を付けたとき
- DB スキーマの変更など取り消しにくい変更や、Issue の範囲を超える変更を含むとき

終わったら、`/pr` で PR を作れます。`/orchestrate` の作業セッションも、中ではこの `/dev` を動かしています（その場合、PR の作成まで自動で進みます）。

### `/pr`（dev-flow）

```text
/pr                        # コミット、プッシュ、PR の作成。PR があれば更新する
/pr --base feat/epic       # マージ先を指定する（既定は develop、無ければデフォルトブランチ）
/pr --draft                # ドラフトで作る
```

PR には、変更の要点を図や表で見せる HTML を 1 枚付けます。確認が必要な点、マージ後の影響、未検証のことを、長い本文から探さずに済ませるためです。PR の Artifacts タブで開けます。push し直して `/pr` を実行すると、同じページが更新されます。誤字の修正など、本文だけで足りる小さな PR では作りません。

使うには、次の準備が要ります。準備が無い環境では、ページを省いて PR だけを作り、省いた理由を報告します。

1. GitHub の右上のプロフィール画像から Feature preview を開き、Pull Request Artifacts を有効にする（[公開プレビュー](https://docs.github.com/en/pull-requests/reference/pull-request-artifacts)の機能で、仕様は変わることがあります。github.com だけで使えます）
2. `gh` の拡張を入れる: `gh extension install github/gh-pr-artifact`

### `/rv`（review）

```text
/rv                       # ブランチの差分（分岐点から + 未コミット分）
/rv --staged              # ステージ済みの変更だけ
/rv #45                   # PR をレビューし、承認後にコメントを投稿する
/rv backend/app/domain/   # 既存コードを監査する
/rv --deep                # 規模に関係なく、すべての reviewer を起動する
/rv --fix                 # CRITICAL/HIGH を直して、もう一度確かめる
```

変更されたファイルを分類して、必要な reviewer だけを並列で起動します。小さな差分では、サブエージェントを使わずに 1 回で見ます。CRITICAL/HIGH の指摘は、コードで裏を取ってから報告します。

### `/unslop-design`（frontend）

```text
/unslop-design                        # 全画面を点検して一覧を出し、作り替える画面を選ぶ
/unslop-design app/dashboard/         # 指定した画面を作り替える
/unslop-design /settings/billing      # ルートで指定してもよい
/unslop-design --changed              # 今のブランチで変更した行だけ（/dev で作った画面の仕上げ）
/unslop-design app/page.tsx --audit   # 点検と設計方針だけ（編集しない）
```

画面から、生成 AI が作ったように見えるデザインを見つけ、利用者の目的と操作から考え直した画面に作り替えます。対象は、意味の無いグラデーションや光彩、絵文字のアイコン、煽り文句、飾りの統計カード、どの画面にも同じテンプレートを当てはめた構成などです。

- **目的から構成を決める:** 画面ごとに、利用者・目的・大事な情報・操作の頻度・前後の画面をまとめ、情報の並びと主な操作の位置を決め直します。ブラウザを操作できるツール（Playwright の MCP など）があれば、主なタスクを実際に操作して、迷う箇所を確かめます。
- **見た目は基盤に揃える:** テーマ（`@theme` / `:root` の色トークン、角丸、書体）と `components/ui/` を先に読み、直書きの値や独自の部品をそこに寄せます。好みのスタイルに作り替えることはしません。基盤がほとんど無いプロジェクトでは、最小限のトークンの案から始めます。
- **候補は機械的に、判断は文脈で:** 同梱の `scan.py` が、グラデーション、パレット色の直指定、スケール外の任意値、繰り返す動き、感嘆符や煽り語などの候補を行単位で拾います。直すかどうかは、Claude が周りを見て決めます。
- **編集の前に止まる:** 画面ごとに、指摘の一覧、今の配置と案を並べた配置図、見た目の方針を示し、承認を得てから作り替えます。ほとんど問題が無ければ、そう伝えて終えます。機能とデータは減らさず、API やデータ取得のロジックには触れません。
- **日本語の UI 向け:** 感嘆符、挨拶の見出し、末尾の句点、語尾や表記の揺れ、和文の行間や斜体なども見ます。

`scan.py` の実行には `python3` が必要です。

### `/sim-check`（expo）

```text
/sim-check                                  # 今のブランチで変えた画面を撮る
/sim-check /settings /trips/new             # 指定した画面を撮る
/sim-check /trips/new --states light,keyboard,small
```

Expo のアプリの画面を iOS シミュレータで開き、状態を変えて撮って、崩れを見つけます。`/dev` の検証と `/unslop-design` からも使います。

- **撮る状態:** ライト、ダーク、最大の文字サイズ、キーボード表示、小さい機種。見切れ、1 文字だけの折り返し、セーフエリアやキーボードとの重なり、ダークモードで読めない色を見ます。
- **起動と画面の切り替えは Expo 公式に任せる:** Expo のエージェント用 CLI（`@expo/agent-cli`）で、開発ビルドを起動し、ルートを開き、画面の要素を読みます。状態の切り替えと撮影は `xcrun simctl` で行います。
- **ほかの作業とぶつからない:** ほかの作業が使っているシミュレータを避け、変えた設定（外観、文字サイズ、時刻の表示）は最後に戻します。
- **撮れなかったものは分けて返す:** ログインが要る画面や、実際に押す手段が無くて出せないキーボードは、確かめていないとして返します。

Expo の API、ルーティング、EAS の使い方は、このリポジトリでは扱いません。Expo 公式のプラグイン（`expo@claude-plugins-official`）を入れてください。Expo のプロジェクトで `/setup` を実行すると、入れ方を案内します。

### `/deslop`（writing）

```text
/deslop                     # 直前に書いた文章（PR や Issue の本文の下書きなど）を見直す
/deslop docs/design.md      # ファイルを書き換える
/deslop #123                # PR か Issue の本文を書き換える（承認を得てから更新する）
/deslop --changed           # 今のブランチで変更した文書ファイル
/deslop README.md --audit   # 指摘だけ（編集しない）
```

文章を貼り付けて `/deslop <文章>` としてもよいです。生成 AI が書いたような日本語の文章を点検し、読み手に要る中身だけを残した文章に書き換えます。対象は Issue・PR の本文、レビューへの返信、README や設計ドキュメント、調査や作業の報告です。

- **中身から直す:** 確かめていない主張、diff の言い直し、読み手が知っていることの説明し直し、中身の無い節を先に直し、言い回しはそのあとで直します。PR と Issue では、本文の主張を diff と CI の結果に突き合わせます。
- **足さない、落とさない:** 材料に無い数字や結果は足しません。根拠が見つからない主張は、消すか「未確認」と書き、「確かめが要る点」として返します。事実、条件、例外、コード、リンクは残します。
- **候補は機械的に、判断は文脈で:** 同梱の `scan.py` が、決まり文句、誇張、ぼかした文末、見出しの絵文字、プレースホルダ、リンクの追跡クエリなどの候補を行単位で拾います。直すかどうかは、Claude が前後を読んで決めます。
- **rule と合わせて使う:** `writing` の rule を入れると、Issue・PR の本文を GitHub に出す前と、ドキュメントを書き終えたときに、Claude が `/deslop` で見直します。

`scan.py` の実行には `python3` が必要です。

## 旧バージョンからの移行

- **install.sh で入れていた場合:** 同じコマンドを再実行してください。次のファイルが「不要」として一覧に出るので、`--prune` を付けて削除します。
  - 選ばれなかった pack のファイル
  - 廃止したスキル・agent（`dev-wt`, `code-review`, `clean-arch-guard` など）
  - 旧フォーマットの hook（`format-file.sh`）
- **`my-claude-code` プラグインを入れていた場合:** `/plugin uninstall my-claude-code@yuya-claude-code` の後、必要な pack（または `all`）を入れ直してください。スキル名は `/my-claude-code:rv` から `/review:rv` のように変わります。

## 貢献

Issue や PR を歓迎します。手順とリポジトリの構成は、[CONTRIBUTING.md](CONTRIBUTING.md) を参照してください。

## ライセンス

[MIT License](LICENSE)
