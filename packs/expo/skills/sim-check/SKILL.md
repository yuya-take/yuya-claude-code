---
name: sim-check
description: Expo（React Native）アプリの画面を iOS シミュレータで開き、ライト・ダーク、大きい文字サイズ、キーボード表示、小さい画面のスクリーンショットを撮って、見切れ・重なり・読めない色などの崩れを見つける。画面を作った・直したあとの確認、/dev の受け入れ条件の確認、画面の点検で使う。
argument-hint: "[<ルート> ...] [--states light,dark,large-text,keyboard,small] [--out <dir>]"
---

# /sim-check

引数: `$ARGUMENTS`

| 指定 | 意味 |
|---|---|
| `<ルート>` | 撮る画面（例: `/settings`、`/trips/1`）。無ければ、今のブランチで変えた画面（`app/` の下の変更と、変えた部品を使う画面） |
| `--states` | 撮る状態。既定は `light` と `large-text`。ダークに対応していれば `dark`、入力欄のある画面は `keyboard` も撮る |
| `--out <dir>` | 保存先。既定は `.expo/sim-check/`（git に入らない） |

見切れ、キーボードに隠れる入力欄、セーフエリアとの重なり、ダークモードで読めない色は、Jest が通っても見つからない。シミュレータで状態を変えて撮れば見つかる。

Expo のコマンドは、Expo 公式のエージェント用 CLI `npx --yes @expo/agent-cli@latest`（以下 `agent-cli`）で動かす。各コマンドの詳しい使い方は `agent-cli help <コマンド>` で見る。

## 1. 起動する

1. `agent-cli status` を見る。開発ビルドか Expo Go か、入っているビルドが今のコードに合うか、この Worktree に結び付いたシミュレータと dev server があるかが分かる
2. シミュレータを選ぶ。1 台で動くアプリは 1 つなので、ほかの作業が使っているものは避ける。`xcrun simctl spawn <UDID> launchctl list | grep UIKitApplication` で、動いているアプリが分かる
3. `agent-cli dev --ios --local --device "<シミュレータの名前>" --detach --wait-ready` で起動する。dev server のポートは空いているものが選ばれる。入っているビルドが今のコードに合わなければ、ローカルでビルドする（数分以上かかる）
4. ビルドに失敗したとき:
   - `No code signing certificates are available` で止まったら、`expo run:ios` がシミュレータを実機と取り違えている（Xcode 27 で確認）。そのシミュレータに開発ビルドが入っていれば、ビルドせずに `npx expo start --dev-client --port <ポート>` で dev server だけを起動して次へ進む。入っていなければ、確かめていないと返す
   - それ以外は、`agent-cli dev:logs` と `agent-cli inspect:build-log` で原因を読む。直せなければ、確かめていないと返す

## 2. 画面を開く

- `agent-cli navigate <ルート> --ios` で開く（dev server を自分で起動したときは `--dev-server-url http://127.0.0.1:<ポート>` も付ける）。開発ビルドを dev server につなぎ、開発メニューを出さずに開く。冷えた状態からだと、つながるまで 10 秒ほどかかる
- そのシミュレータで初めて開く scheme には「"<アプリ>" で開きますか?」の確認が出て、押す手段が無いので止まる。確認が出たら、ユーザーに一度「開く」を押してもらう（シミュレータごとに 1 回でよい）。`xcrun simctl openurl` で自分で開いたときも同じ
- 撮る前に、`agent-cli runtime:tree` が目当ての画面の要素を返すのを待つ。返した直後は画面の切り替えの途中のことがあるので、2 枚続けて撮って同じになってから使う
- ログインやデータが要る画面は、プロジェクトの CLAUDE.md や README に、開発用のアカウントや見本のデータの用意の仕方が無いか探す。`agent-cli runtime:tap <testID>` で画面をたどれるなら、たどる。どちらも無ければ、その画面は確かめていないと返し、用意の仕方を足すことを提案する。その場で専用の仕組みを作り込まない（作業のたびに作り直すことになるため）

## 3. 状態ごとに撮る

先に `xcrun simctl status_bar <UDID> override --time 9:41` で時刻を固定する（前後の比較で差が出ないように）。撮るのは `xcrun simctl io <UDID> screenshot <出力先>/<画面>-<状態>.png`。

| 状態 | 切り替え方 | 見るもの |
|---|---|---|
| `light` | `xcrun simctl ui <UDID> appearance light` | 基準。余白と揃え、セーフエリアとの重なり、浮いているボタンと一覧の重なり |
| `dark` | `xcrun simctl ui <UDID> appearance dark`。`app.json` の `userInterfaceStyle` が `light` か `dark` に固定されていれば撮らない | 読めない色、直書きの色、画面とキーボードや `Alert` の外観の食い違い |
| `large-text` | `xcrun simctl ui <UDID> content_size accessibility-extra-large`。開いている画面には効かないので、切り替えてから `navigate` で開き直す | 見切れ、1 文字だけの折り返し、ボタンからのはみ出し、文字が大きくならない部品 |
| `keyboard` | 入力欄を実際に押す手段（Expo MCP の tap など）があれば、押して撮る。`agent-cli runtime:tap` と `runtime:type` は props を呼ぶだけで、キーボードは出ない。画面のキーボードが出ないときは、Simulator のハードウェアキーボードの接続を外す | 入力欄や送信のボタンが隠れないか |
| `small` | 小さい機種（iPhone 16e など）を起動し、`xcrun simctl install <UDID> "$(xcrun simctl get_app_container <元の UDID> <bundle ID>)"` で同じビルドを入れる。`navigate` は結び付いたシミュレータしか開かないので、`agent-cli navigate <ルート> --print-url` が出す URL を `xcrun simctl openurl <UDID> '<URL>'` で開く（初めは 2 の確認が出る） | 幅が狭いときの折り返しと重なり |

押す手段が無くて撮れない状態は、コードで確かめられる範囲（キーボードなら `KeyboardAvoidingView` やキーボードの高さの扱い）を見たうえで、確かめていないと返す。

画像は大きい（3 倍の解像度）ので、見るときは `sips -Z 800 <元> --out <縮小>` で縮めてから読む。見つけた崩れは、画面と状態と場所を書き留める。

## 4. 片付ける

変えた設定を戻す。ほかの作業がこのシミュレータを使うことがあるため。
- `xcrun simctl ui <UDID> appearance light`、`xcrun simctl ui <UDID> content_size large`（始める前の値が違ったら、その値に）、`xcrun simctl status_bar <UDID> clear`
- このスキルで起動した小さい機種は、入れたアプリを消して止める（`xcrun simctl uninstall`、`xcrun simctl shutdown`）
- このスキルで起動した dev server は止める（`agent-cli dev:stop`）

## 5. 報告

画面と状態ごとに、次の形で返す。スクリーンショットは画像ではなく、ファイルの場所で返す。

```
| 画面 | 状態 | ファイル | 見つけた崩れ |
|---|---|---|---|
| /settings | large-text | .expo/sim-check/settings-large-text.png | 「通知」の説明が 2 行目で切れる |
| /trips/new | keyboard | — | 確かめていない（押す手段が無い）。KeyboardAvoidingView は無い |
```

続けて、使ったシミュレータ（名前と UDID）、開発ビルドか Expo Go か、確かめられなかった画面と状態とその理由を書く。
