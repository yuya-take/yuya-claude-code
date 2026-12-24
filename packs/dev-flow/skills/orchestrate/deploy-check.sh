#!/usr/bin/env bash
# /orchestrate --auto-merge で、マージで始まった開発環境へのデプロイが成功したかを確かめる。
# 終わるまで待つ。モデルを使わない。デプロイのやり直しや切り戻しはしない。
#
#   deploy-check.sh <マージコミット（40 桁）> <ベースブランチ> <名前> [<名前> ...]
#
# 名前は、投入計画で許可されたデプロイのもの。GitHub Actions ならワークフローの名前、ホスティングの連携なら
# コミットに付くチェックやステータスの名前か、デプロイの環境の名前。
#
# 1 行目に「成功」「失敗」「確かめられない」のどれかを出し、続けて名前ごとの状態を 1 行に 1 つ出す。
# 「確かめられない」は、始まっていない、省略された、取り消された、承認を待っている、終わらない、のどれかがあるときと、
# gh や jq で状態を調べられなかったとき。どのマージのデプロイか区別できないものは、成功にしない。
# 終了コードは、成功なら 0、それ以外は 1、引数の誤りは 2。
set -uo pipefail

if [ $# -lt 3 ]; then
  echo "使い方: deploy-check.sh <マージコミット> <ベースブランチ> <名前> [<名前> ...]" >&2
  exit 2
fi
sha=$1 base=$2
if ! [[ $sha =~ ^[0-9a-f]{40}$ ]]; then
  echo "マージコミットは 40 桁で渡す（短いと gh が何も返さない）: $sha" >&2
  exit 2
fi
shift 2
interval=${DEPLOY_CHECK_INTERVAL:-30} # 調べ直す間隔（秒）
limit=${DEPLOY_CHECK_LIMIT:-3600}     # 終わるのを待つ上限（秒）
grace=${DEPLOY_CHECK_GRACE:-180}      # 始まっていないデプロイが始まるのを待つ秒数

finish() {
  printf '%s\n%s\n' "$1" "$2"
  [ "$1" = 成功 ]
  exit
}

command -v jq >/dev/null 2>&1 || finish 確かめられない "jq が無い"
err=$(mktemp) || finish 確かめられない "一時ファイルを作れない"
trap 'rm -f "$err"' EXIT

# Actions の run、チェック、ステータス、デプロイの状態を、この 6 つにそろえる
state='
  def state:
    if . == "success" then "成功"
    elif . == "skipped" or . == "neutral" then "省略された"
    elif . == "cancelled" then "取り消された"
    elif . == "waiting" or . == "action_required" then "承認を待っている"
    elif IN("queued", "in_progress", "pending", "requested") then "終わっていない"
    else "失敗" end;
  def run: (if .status == "completed" then .conclusion else .status end) | state;'

# このコミットで始まったものを {name, state} の列で出す。取れなければ失敗を返す
collect() {
  local runs checks statuses deploys newer id at event run env
  # workflow_run で始まった run は除く。付くコミットが、元のマージではなく、始まった時点のデフォルトブランチの先頭になるため
  runs=$(gh run list --commit "$sha" --limit 100 --json databaseId,workflowName,workflowDatabaseId,status,conclusion,createdAt,event 2>"$err") || return 1
  runs=$(printf '%s' "$runs" | jq -c "$state"'
    [.[] | select(.event != "workflow_run") | {name: .workflowName, state: run, run: .databaseId, id: .workflowDatabaseId, at: .createdAt, event}]' 2>"$err") || return 1
  # 続けてマージすると、待っていた古い run は取り消される。後の run は前のコミットも含むので、その結果で決める。
  # ただし、省略されたジョブがある後の run の成功は使わない（デプロイのジョブが、後のコミットの変更だけを見て省略されていることがあるため）
  while IFS=$'\t' read -r run id at event; do
    [ -n "$run" ] || continue
    newer=$(gh run list --branch "$base" --workflow "$id" --event "$event" --limit 50 --json databaseId,status,conclusion,createdAt 2>"$err" \
      | jq -c --arg at "$at" "$state"'[.[] | select(.createdAt > $at) | {run: .databaseId, createdAt, state: run} | select(.state != "省略された")]
          | max_by(.createdAt) // {state: "取り消された"}' 2>>"$err") || return 1
    if [ "$(printf '%s' "$newer" | jq -r .state)" = 成功 ]; then
      newer=$(gh run view "$(printf '%s' "$newer" | jq -r .run)" --json jobs 2>"$err" \
        | jq -c '{state: (if any(.jobs[]; .conclusion == "skipped") then "取り消された" else "成功" end)}' 2>>"$err") || return 1
    fi
    runs=$(printf '%s' "$runs" | jq -c --argjson run "$run" --argjson newer "$newer" 'map(if .run == $run then .state = $newer.state else . end)' 2>"$err") || return 1
  done < <(printf '%s' "$runs" | jq -r '.[] | select(.state == "取り消された" and (.name | IN($ARGS.positional[]))) | [.run, .id, .at, .event] | @tsv' --args "$@")
  checks=$(gh api "repos/{owner}/{repo}/commits/$sha/check-runs?per_page=100" --paginate --jq '.check_runs[] | select(.app.slug != "github-actions") | {name, status, conclusion}' 2>"$err") || return 1
  statuses=$(gh api "repos/{owner}/{repo}/commits/$sha/status?per_page=100" --paginate --jq '.statuses[] | {name: .context, status: "completed", conclusion: .state}' 2>"$err") || return 1
  # 同じ環境へのデプロイが複数あれば、すべて見る（別のサービスかもしれないため）。後のデプロイに置き換わると、成功の後に inactive が付く
  deploys=$(gh api "repos/{owner}/{repo}/deployments?sha=$sha&per_page=100" --jq '.[] | [.id, .environment] | @tsv' 2>"$err") || return 1
  deploys=$(while IFS=$'\t' read -r id env; do
    [ -n "$id" ] || continue
    gh api "repos/{owner}/{repo}/deployments/$id/statuses?per_page=100" 2>"$err" | jq -c --arg name "$env" '
      (map(select(.state != "inactive")) | max_by([.created_at, .id]) | .state) // "pending"
      | {name: $name, status: "completed", conclusion: .}' 2>>"$err" || exit 1
  done <<<"$deploys") || return 1
  printf '%s\n' "$checks" "$statuses" "$deploys" | jq -cs --argjson runs "$runs" "$state"'$runs + map({name, state: run})' 2>"$err"
}

# 名前ごとに 1 つの状態にまとめる。1 行目は、待つなら wait、始まっていないものがあれば none、それ以外は結果。
# 始まっていないものがあり、ほかに動いているものがあれば待つ（CI の後にデプロイが始まる構成があるため）
judge='
  . as $found
  | [$ARGS.positional[] as $n | [$found[] | select(.name == $n) | .state] as $s | {name: $n, state: (
      if $s == [] then "始まっていない"
      else first(("失敗", "終わっていない", "承認を待っている", "取り消された", "成功", "省略された") | select(IN($s[]))) end)}] as $r
  | [$r[].state] as $s
  | (if any($s[]; . == "失敗") then "失敗"
     elif any($s[]; . == "終わっていない") then "wait"
     elif any($s[]; . == "始まっていない") then (if any($found[]; .state == "終わっていない") then "wait" else "none" end)
     elif all($s[]; . == "成功") then "成功"
     else "確かめられない" end),
    ($r[] | "\(.name): \(.state)"),
    (select(any($s[]; . == "始まっていない")) | [$found[] | select(.name | IN($ARGS.positional[]) | not) | "\(.name)（\(.state)）"] | unique
      | "このコミットで始まったほかのもの: \(if . == [] then "無し" else join(", ") end)")'

start=$(date +%s) changed=$(date +%s)
prev="" failures=0
while :; do
  clock=$(date +%s)
  if now=$(collect "$@") && now=$(printf '%s' "$now" | jq -r "$judge" --args "$@" 2>"$err") && [ -n "$now" ]; then
    failures=0 kind=${now%%$'\n'*}
    lines=${now#*$'\n'}
    case "$kind" in
      失敗) finish "$kind" "$lines" ;;
      # ほかのものが終わった後に始まることもあるので、最後に状態が変わってから数える
      none) [ "$now" = "$prev" ] && [ $((clock - changed)) -ge "$grace" ] && finish 確かめられない "$lines" ;;
      成功 | 確かめられない) [ "$now" = "$prev" ] && finish "$kind" "$lines" ;;
    esac
    [ "$now" = "$prev" ] || changed=$clock
    prev=$now
  else
    failures=$((failures + 1)) kind="" prev=""
    lines="gh で状態を取れない: $(grep -v '^hint:\|^ ' "$err" | head -n 1)"
    [ "$failures" -ge 3 ] && finish 確かめられない "$lines"
  fi
  case "$kind" in
    成功 | 確かめられない) ;; # もう一度調べて決める
    *) [ $((clock - start)) -ge "$limit" ] && finish 確かめられない "$lines" ;;
  esac
  sleep "$interval"
done
