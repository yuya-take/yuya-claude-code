#!/usr/bin/env python3
"""文章の「AI っぽさ」の候補を、機械的に拾う。

判定はしない。出力は候補の一覧と数の集計で、直すかどうかは /deslop が文脈を見て決める。
コードブロック、インラインコード、URL、引用（> の行）、frontmatter は見ない。

  scan.py [<ファイル> ...] [--summary] [--limit <件数>]

  ファイルを省略すると、標準入力の文章を見る
  --summary  候補の行ではなく、ファイルごとの件数を多い順に出す（複数の文書を見比べるため）
"""

import argparse
import re
import sys
from collections import Counter

EMOJI = "[\U0001F300-\U0001FAFF☀-➿⭐⭕⬆⬇⬅⤴⤵〰〽]"
HEAD = r"^\s*(?:#{1,6}\s*|[-*+]\s+|\d+[.)]\s+)"

# (分類, 名前, 正規表現, 強さ, 見方)
# 強 = 1 つでも直してよい。弱 = 単独では直さない。重なっているか、読み手の邪魔になっているときに直す
RULES = [
    # --- 残骸 ---
    ("残骸", "チャットの決まり文句",
     r"もちろんです[!！。]|喜んで(?:お手伝い|お答え)|お役に立て(?:れ)?ば(?:幸い|嬉しい)|他に(?:も)?(?:何か|ご不明な点|ご質問|お気づき)"
     r"|お気軽に(?:お申し付け|ご相談|お尋ね|お問い合わせ|お知らせ|ご連絡|どうぞ)|素晴らしい(?:ご?質問|ご?指摘|アイデア|観点)|おっしゃる(?:通り|とおり)",
     "強", "消す。返信なら、したことと結果だけを書く"),
    ("残骸", "チャットの決まり文句（英語）",
     r"(?i)\b(?:I hope this helps|Certainly!|Great question|You'?re absolutely right|Let me know if|Feel free to|Happy to help)",
     "強", "消す"),
    ("残骸", "プレースホルダ",
     r"\[(?:ここに|ここへ|要追記|追記|記入|TODO|TBD|説明|Your |Insert |Add )[^\]]*\]|\b\d{4}-XX-XX\b|INSERT_[A-Z_]+"
     r"|(?:ここに|こちらに).{0,20}(?:記入|追記|入力)してください",
     "強", "材料から埋める。埋められなければ「確かめが要る点」に回す"),
    ("残骸", "チャットの出力の引用記法",
     r"contentReference\[oaicite|oaicite:\d+|【\d+†[^】]*】|\bturn\d+(?:search|view|news)\d+",
     "強", "消す"),
    # --- 書式 ---
    ("書式", "見出し・箇条書きの先頭の絵文字", HEAD + r"(?:\*\*)?" + EMOJI,
     "強", "消す。リポジトリの慣習（gitmoji など）なら残す"),
    ("書式", "ラベル付きの箇条書き", r"^\s*(?:[-*+]|\d+[.)])\s+\*\*[^*]+\*\*\s*[:：]?",
     "弱", "続くと単調になる。普通の文か表にできないか見る"),
    ("書式", "本文中の絵文字", EMOJI,
     "弱", "飾りなら消す"),
    ("書式", "ダッシュ", r"——|――|—|―",
     "弱", "挿入句なら読点か括弧にするか、文を分ける"),
    # --- 中身 ---
    ("中身", "抽象的な効果",
     r"(?:可読性|保守性|拡張性|再利用性|生産性|開発効率|ユーザー体験|開発体験|信頼性|安定性|品質|パフォーマンス|利便性|メンテナンス性)"
     r"(?:の|が|を|も)(?:向上|改善|高め|高ま|強化)|さらなる(?:改善|向上|効率化|発展|強化)",
     "弱", "何がどう変わるかを書く。言えなければ消す"),
    ("中身", "方針を守ったことの宣言",
     r"ベストプラクティスに(?:従|沿|基づ|則)|(?:既存|従来|現在)の(?:挙動|動作|機能|仕様|振る舞い)(?:を|は)(?:維持|保持|損な|変え)"
     r"|後方互換性を(?:保|維持|確保)|(?:規約|ガイドライン|方針|規則)に(?:準拠|沿|従|則)|(?:一貫性|整合性)を(?:保|持た|確保|維持)",
     "弱", "実際にしたことと、どう確かめたかを書く"),
    ("中身", "誇張",
     r"シームレス|堅牢|包括的|網羅的|強力な|革新的|画期的|飛躍的|劇的|抜本的|大幅(?:に|な)|直感的|洗練され|圧倒的|万全|徹底的"
     r"|重要な(?:一歩|役割|意味を持)|大きな一歩|礎と(?:なる|なり)|(?:鍵|カギ)と(?:なる|なり)|(?:非常に|極めて)重要|重大な影響|早急な対応|喫緊",
     "弱", "事実（数字、範囲）で示すか、形容を消す"),
    ("中身", "中身の無いことが多い節",
     r"^#{1,6}\s*(?:まとめ|おわりに|結論|今後の(?:展望|課題|予定|改善)|メリット|利点|期待される効果|特徴|注意事項|補足"
     r"|Summary|Conclusion|Benefits|Key (?:Changes|Features|Points)|Future (?:Work|Improvements)|Overview)\s*$",
     "弱", "本文の繰り返しや一般論だけなら節ごと消す。テンプレートの節は残す"),
    ("中身", "「なし」の欄",
     r"(?:特に|とくに)(?:なし|ありません|無し)|(?:Breaking [Cc]hanges?|破壊的変更)\s*[:：]?\s*(?:なし|None|N/A)",
     "弱", "テンプレートに無い欄なら節ごと消す"),
    ("中身", "未実施のチェック項目", r"^\s*[-*+]\s+\[ \]",
     "弱", "実施した記録があれば結果を書き、無ければ「未確認」と書く。レビュアー向けの項目だけ分ける"),
    # --- 構成 ---
    ("構成", "前置き・締めの決まり文句",
     r"(?:について|を)(?:説明|解説|紹介|ご紹介|整理|まとめ)(?:します|いたします|していきます)|以下に.{0,30}(?:まとめ|示し|記載し|整理し)ます"
     r"|結論から(?:言うと|申し上げると|述べると)|(?:重要|大事|大切)なのは|ポイントは(?:\d+|[一二三四五])つ|いかがでしたか"
     r"|まとめると|要するに|以上(?:です|となります)[。！]?\s*$|(?:本|この)\s?(?:PR|プルリクエスト|記事|ドキュメント|Issue)では"
     r"|について(?:ご)?報告(?:します|いたします)",
     "弱", "消して、すぐ本題に入る"),
    ("構成", "前置き・締めの決まり文句（英語）",
     r"(?i)\b(?:It'?s worth noting|In summary|In conclusion|Let'?s dive|Here'?s (?:a|the) (?:breakdown|summary|overview))",
     "弱", "消す"),
    # --- 言い回し ---
    ("言い回し", "冗長な文末",
     r"することができ(?:ます|る|た|ません|ない)|することが可能(?:です|である|となります|になります)|となっております|させていただ(?:き|く|いて)"
     r"|(?:解決|対応|実現|利用|実行|導入|設定|変更)が可能(?:です|となります|になります)",
     "強", "「できる」「します」「です」に縮める"),
    ("言い回し", "「〜ことができる」", r"(?<!する)ことができ(?:ます|る|た|ません|ない)",
     "弱", "可能の形（読める、使える）で済むなら縮める"),
    ("言い回し", "「〜を行う」", r"を行(?:い|う|っ|わ|なう|ないます)",
     "弱", "「〜する」で済むなら縮める"),
    ("言い回し", "ぼかした文末",
     r"と(?:考えられ|思われ|推測され|予想され|見られ)(?:ます|る)|と言える(?:でしょう|だろう)|ではないでしょうか|かもしれません"
     r"|可能性が(?:あります|あり|ある|高い)|と考えております|と存じます",
     "弱", "確かめたことは言い切る。不確かなら、何が不確かかを書く"),
    ("言い回し", "翻訳調",
     r"ことが(?:知られて|わかって|分かって|明らかになって|示されて)い|を示唆し|を可能に(?:する|します|し)|することが(?:重要|不可欠|求められ)",
     "弱", "言い切るか、根拠を書く。「を可能にする」は「できる」に"),
    ("言い回し", "誰も言っていないことの否定",
     r"(?:単なる|ただの).{1,20}ではなく|だけでなく|のみならず",
     "弱", "後半だけ書く。実際にある誤解を正すときは残す"),
    ("言い回し", "返信の定型", r"ご指摘(?:いただき)?ありがとうございます|大変申し訳(?:ございません|ありません)|ご不便をおかけ",
     "弱", "返信なら、したことと結果を先に書く"),
    ("言い回し", "英語の AI 語彙",
     r"(?i)\b(?:delve|seamless(?:ly)?|robust|comprehensive|leverag(?:e|es|ed|ing)|crucial|pivotal|showcas(?:e|es|ing)"
     r"|underscor(?:e|es|ing)|tapestry|testament|meticulous(?:ly)?|streamlin(?:e|ed|es|ing)|empower(?:s|ing)?)\b",
     "弱", "重なっていれば、事実で示すか平易な語にする"),
    ("言い回し", "英語の否定の対比", r"(?i)\bnot (?:just|only|merely)\b.{0,60}\bbut\b",
     "弱", "後半だけ書く"),
]
COMPILED = [(c, n, re.compile(p, re.M), s, a) for c, n, p, s, a in RULES]

# 元の行で見るもの（URL の中にあるため、URL を消す前に見る）
RAW_RULES = [
    ("残骸", "リンクの追跡クエリ",
     re.compile(r"[?&](?:utm_source=(?:chatgpt|openai|copilot|perplexity|claude|gemini)[\w.]*|referrer=grok[\w.]*)"),
     "強", "クエリを外す"),
    ("残骸", "読者が開けないリンク", re.compile(r"claude\.ai/(?:code/)?session_\w+|claude\.ai/chat/[\w-]+|chatgpt\.com/c/[\w-]+"),
     "強", "消す。AI の利用を明記するなら、ツール名で足りる"),
]

CONJ = re.compile(r"(?:^|[。！？!?]\s*)(?:\s*(?:[-*+]|\d+[.)])\s+)?(また|さらに|加えて|まず|次に|最後に|そのため|一方で|なお|つまり|したがって|このように)[、,]", re.M)
FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"`[^`\n]+`")
URL = re.compile(r"\]\([^)]*\)|<https?://[^>]+>|https?://\S+")
BOLD = re.compile(r"\*\*[^*\n]+\*\*|__[^_\n]+__")
HEADING = re.compile(r"^#{1,6}\s")
# 未チェックが正しい節（Issue の受け入れ条件など）。この見出しの下の `- [ ]` は候補にしない
CHECKLIST_OK = re.compile(r"(?:受け入れ|完了|達成|終了)条件|Acceptance|Definition of Done|TODO|タスク|やること", re.I)
BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s")


def prose_lines(text):
    """(行番号, 元の行, 見る対象の行) を返す。コード・引用・frontmatter・HTML コメントの中は飛ばす。"""
    lines = text.splitlines()
    i, in_fence, in_comment = 0, False, False
    if lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() == "---":
                i = j + 1
                break
    for n in range(i, len(lines)):
        raw = lines[n]
        if FENCE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        line = raw
        if in_comment:
            if "-->" not in line:
                continue
            line = line.split("-->", 1)[1]
            in_comment = False
        line = re.sub(r"<!--.*?-->", "", line)
        if "<!--" in line:
            line = line.split("<!--", 1)[0]
            in_comment = True
        if line.lstrip().startswith(">"):
            continue
        line = URL.sub("", INLINE_CODE.sub("", line))
        yield n + 1, raw, line


def scan(text):
    hits = []
    stats = Counter()
    conj = Counter()
    commas_per_sentence = []
    comment_line = next((i + 1 for i, l in enumerate(text.splitlines()) if "<!--" in l), 0)
    heading = ""
    for lineno, raw, line in prose_lines(text):
        for cat, name, rx, strength, advice in RAW_RULES:
            for m in rx.finditer(raw):
                hits.append((lineno, strength, cat, name, m.group(0), advice))
        if not line.strip():
            continue
        stats["行"] += 1
        stats["字数"] += len(re.sub(r"\s", "", line))
        if HEADING.match(line):
            stats["見出し"] += 1
            heading = line
        stats["箇条書き"] += bool(BULLET.match(line))
        stats["太字"] += len(BOLD.findall(line))
        stats["絵文字"] += len(re.findall(EMOJI, line))
        stats["ダッシュ"] += len(re.findall(r"——|――|—|―", line))
        stats["矢印"] += line.count("→")
        for m in CONJ.finditer(line):
            conj[m.group(1)] += 1
        for sentence in re.split(r"[。！？!?]", line):
            if len(sentence.strip()) >= 10:
                commas_per_sentence.append(sentence.count("、") + sentence.count("，"))
        for cat, name, rx, strength, advice in COMPILED:
            if name == "本文中の絵文字" and re.match(HEAD + r"(?:\*\*)?" + EMOJI, line):
                continue
            if name == "未実施のチェック項目" and CHECKLIST_OK.search(heading):
                continue
            for m in rx.finditer(line):
                hits.append((lineno, strength, cat, name, m.group(0).strip(), advice))
    if comment_line:
        hits.append((comment_line, "弱", "残骸", "HTML コメント", "<!--", "テンプレートの説明が残っているなら消す"))
    stats["文頭の接続詞"] = sum(conj.values())
    long_sentences = sum(1 for c in commas_per_sentence if c >= 4)
    avg = sum(commas_per_sentence) / len(commas_per_sentence) if commas_per_sentence else 0
    return hits, stats, conj, avg, long_sentences


def summary_line(label, stats, conj, avg, long_sentences):
    bullets = f"{stats['箇条書き']}/{stats['行']} 行" if stats["行"] else "0 行"
    conj_detail = "、".join(f"{k} {v}" for k, v in conj.most_common(4))
    parts = [
        f"本文 {stats['字数']} 字",
        f"見出し {stats['見出し']}",
        f"太字 {stats['太字']}",
        f"箇条書き {bullets}",
        f"絵文字 {stats['絵文字']}",
        f"ダッシュ {stats['ダッシュ']}",
        f"矢印 {stats['矢印']}",
        f"文頭の接続詞 {stats['文頭の接続詞']}" + (f"（{conj_detail}）" if conj_detail else ""),
        f"読点 {avg:.1f} 個/文（4 個以上の文 {long_sentences}）",
    ]
    return f"== {label}: " + " / ".join(parts)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--limit", type=int, default=300)
    args = ap.parse_args()

    sources = []
    if args.paths:
        for p in args.paths:
            try:
                with open(p, encoding="utf-8") as f:
                    sources.append((p, f.read()))
            except (OSError, UnicodeDecodeError) as e:
                print(f"skip: {p} ({e})", file=sys.stderr)
    else:
        sources.append(("(入力)", sys.stdin.read()))

    results = [(label, *scan(text)) for label, text in sources]

    if args.summary:
        rows = []
        for label, hits, stats, *_ in results:
            strong = sum(1 for h in hits if h[1] == "強")
            rows.append((strong, len(hits) - strong, stats["字数"], label))
        for strong, weak, chars, label in sorted(rows, key=lambda r: (-r[0], -r[1])):
            print(f"{label}: 強 {strong} / 弱 {weak} / 本文 {chars} 字")
        return

    printed = 0
    for label, hits, stats, conj, avg, long_sentences in results:
        for lineno, strength, cat, name, matched, advice in sorted(hits, key=lambda h: (h[0], h[1] != "強")):
            if printed >= args.limit:
                break
            print(f"{label}:{lineno} [{strength}] {cat}/{name}: 「{matched}」 — {advice}")
            printed += 1
        print(summary_line(label, stats, conj, avg, long_sentences))
    if printed >= args.limit:
        print(f"（候補が多いため {args.limit} 件で打ち切った。--limit で増やせる）")


if __name__ == "__main__":
    main()
