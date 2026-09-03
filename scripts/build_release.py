#!/usr/bin/env python3
"""发布物打包:诗歌级女性作品子集 + 机器可读统计。

输入:data/interim/author_match.csv(匹配产物)+ 原始语料
输出:
  data/out/women_poems.csv  唯一命中女性作者的全部作品(标注子集本体)
  data/out/stats.json       headline 数字 + 分桶分布(机器可读,含生成时间与输入版本)
"""
import csv
import glob
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from opencc import OpenCC

from corpus_exclude import get_excluder

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"
OUT = ROOT / "data" / "out"
T2S = OpenCC("t2s")  # 与 build_match 同口径,供 curated_poems 诗级归属匹配

WERNEROR_EXCLUDE = {"当代", "近现代", "民国末当代初", "近现代末当代初", "清末近现代初", "清末民国初"}


def load_corpus_full():
    """yield (layer, dynasty_label, author_raw, title, text)。
    诗级排除(poem_exclusions.csv)在此过滤,与 build_match.load_corpus 同口径。"""
    cp = RAW / "chinese-poetry"
    exc = get_excluder(T2S.convert)
    for f in sorted(glob.glob(str(cp / "全唐诗" / "poet.tang.*.json"))):
        for p in json.load(open(f)):
            if exc.excluded(p.get("author", ""), p.get("title", ""), p.get("paragraphs")):
                continue
            yield "A", "唐", p.get("author", ""), p.get("title", ""), "/".join(p.get("paragraphs", []))
    for f in sorted(glob.glob(str(cp / "全唐诗" / "poet.song.*.json"))):
        for p in json.load(open(f)):
            if exc.excluded(p.get("author", ""), p.get("title", ""), p.get("paragraphs")):
                continue
            yield "A", "宋", p.get("author", ""), p.get("title", ""), "/".join(p.get("paragraphs", []))
    for f in sorted(glob.glob(str(cp / "宋词" / "ci.song.*.json"))):
        for p in json.load(open(f)):
            if exc.excluded(p.get("author", ""), p.get("rhythmic", ""), p.get("paragraphs")):
                continue
            yield "A", "宋", p.get("author", ""), p.get("rhythmic", ""), "/".join(p.get("paragraphs", []))
    for f in glob.glob(str(cp / "五代诗词" / "**" / "*.json"), recursive=True):
        try:
            data = json.load(open(f))
        except Exception:
            continue
        if isinstance(data, list):
            for p in data:
                if isinstance(p, dict) and p.get("author") and (p.get("paragraphs") or p.get("sentences")):
                    if exc.excluded(p["author"], p.get("title", p.get("rhythmic", "")),
                                    p.get("paragraphs") or p.get("sentences")):
                        continue
                    yield ("A", "五代", p["author"], p.get("title", p.get("rhythmic", "")),
                           "/".join(p.get("paragraphs") or p.get("sentences") or []))
    for f in sorted(glob.glob(str(RAW / "werneror-poetry" / "*.csv"))):
        if Path(f).stem.split("_")[0] in WERNEROR_EXCLUDE:
            continue
        with open(f, newline="") as fh:
            for row in csv.DictReader(fh):
                dy = (row.get("朝代") or "").strip()
                if dy and dy not in WERNEROR_EXCLUDE:
                    if exc.excluded((row.get("作者") or "").strip(), (row.get("题目") or "").strip(),
                                    row.get("内容")):
                        continue
                    yield "B", dy, (row.get("作者") or "").strip(), (row.get("题目") or "").strip(), (row.get("内容") or "").strip()


def main():
    match = list(csv.DictReader(open(INTERIM / "author_match.csv")))

    # --- stats.json ---
    stats = {"generated": subprocess.run(["date", "+%Y-%m-%d"], capture_output=True, text=True).stdout.strip(),
             "inputs": {"cbdb": "cbdb_20260627.sqlite3",
                        "chinese_poetry": "clone 2026-07-03", "werneror_poetry": "clone 2026-07-03"},
             "layers": {}}
    for layer, label in (("A", "Tang-Song (chinese-poetry)"), ("B", "pre-Qin through Qing (Werneror/Poetry)")):
        lr = [r for r in match if r["layer"] == layer]
        total = sum(int(r["n_poems"]) for r in lr)
        buckets = defaultdict(int)
        for r in lr:
            buckets[r["bucket"]] += int(r["n_poems"])
        fem_s = sum(int(r["n_poems"]) for r in lr if r["bucket"] == "resolved" and r["female"] == "1")
        male_s = sum(int(r["n_poems"]) for r in lr if r["bucket"] == "resolved" and r["female"] == "0")
        fem_i = fem_s + sum(int(r["n_poems"]) for r in lr if r["bucket"] == "multi_consensus" and r["female"] == "1")
        male_i = male_s + sum(int(r["n_poems"]) for r in lr if r["bucket"] == "multi_consensus" and r["female"] == "0")
        fem_au = len({r["person_id"] for r in lr if r["bucket"] == "resolved" and r["female"] == "1"})
        male_au = len({r["person_id"] for r in lr if r["bucket"] == "resolved" and r["female"] == "0"})
        stats["layers"][layer] = {
            "label": label,
            "poems_total": total,
            "buckets": dict(sorted(buckets.items(), key=lambda kv: -kv[1])),
            "female_poems": fem_i,
            "female_poems_share_of_all": round(fem_i / total, 6),
            "female_poems_share_of_gender_known": round(fem_i / (fem_i + male_i), 6),
            "female_authors_resolved": fem_au,
            "authors_resolved": fem_au + male_au,
            "female_author_share": round(fem_au / (fem_au + male_au), 6),
            "poems_per_author_female": round(fem_s / fem_au, 1),
            "poems_per_author_male": round(male_s / male_au, 1),
        }
    json.dump(stats, open(OUT / "stats.json", "w"), ensure_ascii=False, indent=1)

    # --- women_poems.csv ---
    women_keys = {}  # (layer, dynasty, author) -> (person_id, name_chn)
    for r in match:
        if r["bucket"] != "resolved" or r["female"] != "1":
            continue
        # ⚠️ 诗级归属人(via=curated_poem)不进作者级兜底:build_match 给他们建的合成行,author 取的是
        # curated_poems 的 name;当 name 与语料作者串同形(如「卢氏」这类通名),该键会与原作者键**撞键**,
        # 于是原作者名下**未被 poem_attr 精确点名的**诗会全部 fallback 到这个合成人头上 —— 静默错账,
        # 且正是通名混桶最危险的方向(把诗记到另一个同名女性头上)。诗级归属的人每首都在 curated_poems
        # 里逐条列出、只经 poem_attr 取诗,本就不需要作者级兜底,故此处一律跳过。
        # (2026-08-16 立:此前 curated_poems 四例 name 均与 corpus_author 不同形,故一直未暴露。)
        if r.get("via") == "curated_poem":
            continue
        women_keys[(r["layer"], r["dynasty"], r["author"])] = (r["person_id"], r["name_chn"])

    # 诗级归属(curated_poems.csv):(layer, dynasty, T2S(author), T2S(title)) 精确 → person,优先于作者键级。
    # key 与 build_match 扣减同口径(含 layer/dynasty + T2S 归一),避免 match/release 分裂致静默错账。
    poem_attr = {}
    CURATED_POEMS = ROOT / "data" / "curated" / "curated_poems.csv"
    if CURATED_POEMS.exists():
        for r in csv.DictReader(open(CURATED_POEMS, encoding="utf-8")):
            k = (r["layer"], r["dynasty"], T2S.convert(r["corpus_author"].strip()), T2S.convert(r["corpus_title"].strip()))
            # 重复键 fail-fast(2026-08-16 立):两行归一后同键时,dict 会静默后覆盖前 ——
            # 而 build_match 的扣减是按行累加的(两行扣 2 首、合成人 n=2),此处却只写出 1 首,
            # 两边就此分裂;更坏的是下面的「点名数 vs 实写数」闸也从这个已被覆盖的 dict 取期望值,
            # 于是 1==1 照样过闸,错账全程无声。同键指向不同 person 尤其危险(等于把诗判给了谁全看行序)。
            if k in poem_attr and poem_attr[k] != (r["person_id"], r["name"]):
                raise SystemExit(f"❌ curated_poems 同键指向不同 person:{k} → {poem_attr[k]} vs {(r['person_id'], r['name'])}")
            if k in poem_attr:
                raise SystemExit(f"❌ curated_poems 重复行(归一后同键):{k};一首诗只能点名一次。")
            poem_attr[k] = (r["person_id"], r["name"])
    attr_hits = defaultdict(int)

    # 正文订正(text_corrections.csv):数字语料层讹字订正,按 person_id 匹配、old 子串→new。
    # 不改 data/raw 原始字段(留 provenance),仅订正构建产物(women_poems→站点)展示文本。
    # 每条订正须在语料命中≥1 行,否则=上游已改字/该订正失效→静默无操作,fail-fast 逼人核对或删除。
    TEXT_CORR = ROOT / "data" / "curated" / "text_corrections.csv"
    corrections = defaultdict(list)  # person_id -> [(old, new, corr_idx)]
    corr_hits = defaultdict(int)
    if TEXT_CORR.exists():
        for i, r in enumerate(csv.DictReader(open(TEXT_CORR, encoding="utf-8"))):
            corrections[r["person_id"].strip()].append((r["old"], r["new"], i))

    def apply_corr(pid, text):
        for old, new, i in corrections.get(str(pid), ()):
            if old in text:
                text = text.replace(old, new)
                corr_hits[i] += 1
        return text

    n = 0
    with open(OUT / "women_poems.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["layer", "dynasty", "person_id", "name", "corpus_author", "title", "text"])
        for layer, dy, author, title, text in load_corpus_full():
            if poem_attr:
                pk = (layer, dy, T2S.convert(author.strip()), T2S.convert(title.strip()))
                pa = poem_attr.get(pk)
                if pa:
                    w.writerow([layer, dy, pa[0], pa[1], author, title, apply_corr(pa[0], text)])
                    n += 1
                    attr_hits[pk] += 1
                    continue
            key = (layer, dy, author.strip())
            if key in women_keys:
                pid, name = women_keys[key]
                w.writerow([layer, dy, pid, name, author, title, apply_corr(pid, text)])
                n += 1
    # 正文订正校验:每条 text_corrections 须命中≥1 行,否则该订正在语料已无对应旧文本(上游改字/表失效),fail-fast
    corr_stale = [i for lst in corrections.values() for (_o, _n, i) in lst if corr_hits.get(i, 0) == 0]
    if corr_stale:
        raise SystemExit(f"❌ text_corrections 订正校验失败:第 {corr_stale} 条(0-based)的 old 文本在语料 0 命中"
                         f"(上游已改字或该订正失效);请核对 old 是否与语料逐字一致,或删除该订正。")
    get_excluder(T2S.convert).assert_all_hit()  # 每条诗级排除须命中≥1,否则 fail-fast
    # 诗级归属校验:每条 curated_poems 必须在语料恰好命中 1 次,否则 build_match 已扣减/加档而此处无诗行=静默错账,fail-fast
    bad = {k: attr_hits.get(k, 0) for k in poem_attr if attr_hits.get(k, 0) != 1}
    if bad:
        raise SystemExit(f"❌ curated_poems 诗级归属校验失败:(layer,dynasty,简体author,简体title)→命中数 {bad};"
                         f"应恰好 1,请核对 corpus_author/corpus_title 是否与语料署名逐字一致。")
    # 诗级归属人「只拿点名的诗」校验(2026-08-16 立):其名下写出的诗行数必须恰等于 curated_poems 给他的行数。
    # 多出来 = 有诗从别处漏进来(典型:合成 name 与语料作者串同形致作者级兜底撞键),属静默错账中最危险的一类
    # —— 把同名另一位女性的诗记到了她头上,产物看着正常、人数诗数都自洽,只有逐人核诗数才看得出。
    cp_expect = defaultdict(int)
    for (_l, _d, _a, _t), (pid, _n) in poem_attr.items():
        cp_expect[str(pid)] += 1
    cp_actual = defaultdict(int)
    for row in csv.reader(open(OUT / "women_poems.csv", encoding="utf-8")):
        if row and row[0] != "layer" and row[2] in cp_expect:
            cp_actual[row[2]] += 1
    cp_bad = {p: (cp_expect[p], cp_actual.get(p, 0)) for p in cp_expect if cp_actual.get(p, 0) != cp_expect[p]}
    if cp_bad:
        raise SystemExit(
            "❌ curated_poems 诗级归属人的诗数与点名数不符 —— 有诗从作者级兜底漏进来了(静默错账)。\n"
            + "\n".join(f"   person {p}: 点名 {e} 首 → 实写 {a} 首({a - e:+d})" for p, (e, a) in sorted(cp_bad.items()))
            + "\n   多半是该人的 name 与语料 corpus_author 同形、在 women_keys 里撞了键。")
    print(f"women_poems.csv: {n} poems", file=sys.stderr)
    print(json.dumps(stats["layers"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
