---
paths:
  - "**/package.json"
  - "**/app.json"
  - "**/app.config.{js,ts}"
  - "**/eas.json"
  - "**/fingerprint.config.js"
  - "**/.env.example"
---

# Expo のビルドと OTA

## OTA で届けられる変更か

OTA（EAS Update）で届くのは JS とアセットだけ。次の変更は、新しいビルドを出すまで利用者に届かない。
- ネイティブのコードを含む依存の追加・更新、Expo SDK の更新
- `app.json` / `app.config` のネイティブに関わる項目（plugins、権限、scheme、bundle ID、アイコン、スプラッシュ、`ios.infoPlist`、entitlements など）

迷ったら `npx --yes @expo/agent-cli@latest status` を見る。今 OTA を出したら入っているビルドに届くかと、今の fingerprint のビルドが EAS にあるかが分かる。

新しいビルドが要る変更をしたとき:
- `runtimeVersion` の方針が `appVersion` なら、同じ PR で `expo.version` を上げる。上げ忘れると、古いビルドに合わない JS が OTA で届き、無いネイティブのモジュールを呼んで落ちる。`fingerprint` なら別の runtime として分かれるが、新しいビルドを出すまで届かない
- PR の説明に、新しいビルドが要ることを書く
- `eas update` は、受け取るビルドが 1 つも無くても成功する。成功したことは、届いたことの証拠にならない

## 環境変数

- `EXPO_PUBLIC_` の値はビルドのときにアプリへ埋め込まれ、誰でも取り出せる。秘密（API の秘密鍵、サービスのトークン）は入れない。EAS の環境変数を secret にしても、アプリに埋め込む値は守られない
- 値が埋め込まれるのは、`process.env.EXPO_PUBLIC_X` とそのまま書いた箇所だけ。分割代入や `process.env[key]` で読むと、値が入らない。読む場所は 1 つのモジュールにまとめる
- 変数を足したら、ビルドと OTA で使う全部の環境（`eas.json` の各プロファイルの `env`、または EAS の環境変数の各環境）と `.env.example` に足す。抜けた環境だけ既定値（localhost など）で動き、原因の分かりにくいネットワークのエラーになる。EAS の環境変数は `eas env:list --environment <環境>` で確かめる

## ネイティブのディレクトリ

`ios/` と `android/` が git に無いなら、`npx expo prebuild` が作るもの（CNG）。手で直さず、`app.json` と config plugin で設定する。prebuild は既定でこのディレクトリを作り直すので、手で加えた変更は消える。
