---
paths:
  - "**/*.test.{ts,tsx}"
  - "**/__tests__/**/*.{ts,tsx}"
  - "**/jest.setup.*"
  - "**/jest.config.*"
---

# Expo のテスト（Jest）

jest-expo を preset にしたテストに当てはまる。Jest と `@testing-library/react-native` の版は SDK ごとに変わり、書き方も変わる（SDK 58 は Jest 30 と Testing Library 14 で、`render`・`fireEvent`・`renderRouter` を `await` する）。記憶ではなく、`package.json` の版と同じプロジェクトの既存のテストに合わせる。

## 置き場所

- `app/`（`src/app/`）の下に、テストもテスト用の部品も置かない。そこのファイルはすべて画面として読み込まれる。画面のテストは外に置き、`expo-router/testing-library` の `renderRouter` で開く
- `__tests__/` の下のファイルはすべてテストとして実行されるので、共通の部品はその外に置く
- macOS はファイル名の大文字と小文字を区別しない。`RouteMap.tsx` と `routeMap.ts` を同じディレクトリに置くと、意図と違うほうが読み込まれる

## Jest の中で本物と違うもの

- jest-expo は `fetch` を中身の無い模型に差し替える。API を呼ぶ処理のテストでは、`fetch` か API のクライアントをモックする
- ネイティブのモジュールが無いので、import しただけ、描いただけで落ちる部品がある（地図、`ReanimatedSwipeable` など）。テストごとにモックせず、`jest.setup` で全部のテストに模型を入れる。`renderRouter` に `app/` のディレクトリを渡すと全部の画面を読み込むので、1 つの画面のモック漏れで、ほかの画面のテストも落ちるため。模型は受け取った props を残し、テストから押したり値を読んだりできるようにする
- ライブラリが Jest 用の設定を用意しているものは、それを使う（reanimated の `react-native-reanimated/jest/resolver`、`react-native-gesture-handler/jestSetup`、async-storage の公式のモックなど）
- `expo-constants` の `expoConfig` や `expo-crypto` の戻り値のように、Jest では本物と違う値になるものがある。値に頼るテストでは、その値をテストの中で決める
- SVG の中に描いた文字は `getByText` で見つからない。`accessibilityLabel` を付けて、それで探す。大きさを `onLayout` で決める部品は、テストで `layout` のイベントを送る
- 日付を扱うテストは、`jest.config` でタイムゾーンを固定する（CI は UTC で動くため、手元と結果が変わる）
- `renderRouter` で全部の画面を読み込むと、最初の 1 回が遅い。タイムアウトに当たったら `testTimeout` を延ばす

## Jest では確かめられないもの

見切れ、重なり、セーフエリア、キーボードとの位置関係、ジェスチャの手触り、地図の見た目は、Jest が通っても確かめたことにならない。シミュレータで撮って確かめる（`/sim-check`）。
