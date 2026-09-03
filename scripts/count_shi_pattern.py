#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""「某氏」诗数复算 —— "N poems survive under bare surname-only attributions" 的权威口径。

⚠️ 需在 `.venv/bin/python` 下运行(依赖 opencc)。

## 口径(与管线严格对齐,复用管线自身代码)

- 诗源 = `build_release.load_corpus_full()`(已过 `poem_exclusions`,与 `build_match` 同口径)
- 判据 = `build_match` 的 `ANON` / `INST_PAT` / `SHI_PAT`,并保持管线判定顺序:
  先排除无名氏类(`ANON`)与机构名(`INST_PAT`),剩下的才看是否匹配 `SHI_PAT`
  (顺序要紧:「無名氏」本身也匹配 `^[一-鿿]{1,2}氏$`)。
- 扣除已归属到人的诗:`curated_poems.csv` 里按 (layer, corpus_author, corpus_title)
  逐首归属过的,不再算作「只以某氏留名」。该数随每次找回而下降,此即其漂移来源。
- 跨层去重 = `poem_norm.norm_text(正文)`,与站内去重同一归一函数;
  同一首见于两个上游库只计一次。
- 自检:本脚本的未去重分层数须与 `stats.json` 的 `shi_pattern` 桶一致,不一致即报警。

⚠️ 本数不是女性诗数的子集口径:`shi_pattern` 桶按定义未归属到人,
   既不计入女性分子、也不在站内展示。它回答的是「有多少首诗的作者只留下通名」。

用法:
    .venv/bin/python scripts/count_shi_pattern.py
    .venv/bin/python scripts/count_shi_pattern.py --value   # 只打印诗数
    .venv/bin/python scripts/count_shi_pattern.py --names   # 只打印署名数
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "scripts"))
os.chdir(REPO)

try:
    from build_release import load_corpus_full
    from build_match import ANON, INST_PAT, SHI_PAT, T2S
    from poem_norm import norm_text
except ImportError as e:
    print(f"❌ 导入管线模块失败({e}) —— 必须用 .venv/bin/python 跑,且在仓库根目录。",
          file=sys.stderr)
    sys.exit(1)


def is_shi_pattern(raw):
    """复刻 build_match 的判定顺序:ANON → INST_PAT → SHI_PAT。顺序不可调换。"""
    key = T2S.convert(raw)
    if not raw or key in ANON or raw in ANON:
        return False
    if INST_PAT.search(raw):
        return False
    return bool(SHI_PAT.match(key))


def load_curated_assigned():
    """curated_poems.csv 已逐首归属到人的 (layer, T2S(corpus_author), T2S(corpus_title))。

    ⚠️ 键必须繁简归一(2026-08-17 修):`build_release` 的诗级归属键本就是
    `(layer, dynasty, T2S(author), T2S(title))`,而本脚本原先两边都按原样比对 ——
    于是凡 corpus_title 写法与语料繁简不一致的行(A 层《全唐诗》是繁体、而 curated_poems
    里混写简体)**扣不掉**,「某氏」诗数虚高,且自检会与 stats.json 对不上。
    2026-08-17 柳氏《荅韓翃/荅韩翃》第一次踩到:本脚本 A=110 而 stats A=109。
    """
    import csv
    path = os.path.join(REPO, "data", "curated", "curated_poems.csv")
    out = set()
    with open(path, encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            out.add((r["layer"].strip(),
                     r["dynasty"].strip(),
                     T2S.convert(r["corpus_author"].strip()),
                     T2S.convert(r["corpus_title"].strip())))
    return out


def main():
    assigned = load_curated_assigned()
    layers = {}
    raw_counts = {}
    sigs = set()          # 不同的「某氏」署名(繁简归一后),即 build_starmap_data 的 shi_names
    skipped = 0
    hit_count = {k: 0 for k in assigned}   # 每个归属键在语料的命中数,用于 fail-fast
    for layer, _dy, author, title, text in load_corpus_full():
        if not is_shi_pattern(author):
            continue
        # ⚠️ 键须与 build_release 的诗级归属键**完全同构**:(layer, dynasty, T2S(author), T2S(title))。
        #    2026-08-17 两处修:①原先两边都不做 T2S,致 A 层繁体语料扣不掉、「某氏」虚高(柳氏首次触发)
        #                      ②原先漏 dynasty,与主管线不同构 —— 这次没撞不代表以后安全(复核指出)
        k = (layer, _dy, T2S.convert(author.strip()), T2S.convert(title.strip()))
        if k in assigned:
            skipped += 1          # 已认到人,不再算「只以某氏留名」
            hit_count[k] += 1
            continue
        layers.setdefault(layer, set()).add(norm_text(text))
        sigs.add(T2S.convert(author.strip()))
        raw_counts[layer] = raw_counts.get(layer, 0) + 1

    # fail-fast(2026-08-17 复核建议):每个「某氏」形态的归属键必须在语料**恰好命中 1 条**。
    # 0 条 = 键写错或上游已改(该诗根本没被扣掉,「某氏」会虚高);>1 条 = 归一后撞键(会多扣,「某氏」偏低)。
    # ⚠️ 只校验 is_shi_pattern 的那批 —— curated_poems 里非「某氏」形态的行(如耿玉真)本就不进本脚本。
    shi_keys = {k for k in assigned if SHI_PAT.match(k[2])}
    bad = {k: hit_count[k] for k in shi_keys if hit_count[k] != 1}
    if bad:
        print("❌ curated_poems 的「某氏」归属键在语料命中数不为 1,「某氏」数不可信:", file=sys.stderr)
        for k, n in sorted(bad.items()):
            print(f"   {k} → 命中 {n} 条", file=sys.stderr)
        sys.exit(1)

    A = layers.get("A", set())
    B = layers.get("B", set())
    union = A | B
    value = len(union)
    names = len(sigs)

    # 自检:归属扣除后的分层数须等于 stats.json 的 shi_pattern 桶。
    # ⚠️ **fail-closed,且 `--value` 模式同样生效** —— 这一条是 2026-08-11 复核揪出的:
    #    原实现只在非 --value 模式下报警,而 refresh_dataset_docs.py 恰恰用 --value 调它,
    #    等于「唯一会自动用这个数的地方,正好绕开了自检」;`except: pass` 又把读不到 stats
    #    的情形一并吞掉。口径漂了却静默写出一个错数,正是本脚本要防的那类事故。
    import json
    try:
        st = json.load(open(os.path.join(REPO, "data", "out", "stats.json"), encoding="utf-8"))
        want = {L: st["layers"][L]["buckets"]["shi_pattern"] for L in ("A", "B")}
    except Exception as e:
        print(f"❌ 读不到 stats.json 的 shi_pattern 桶({e}) —— 无法自检,不输出数字。",
              file=sys.stderr)
        sys.exit(1)
    bad = {L: (raw_counts.get(L, 0), want[L]) for L in ("A", "B") if raw_counts.get(L, 0) != want[L]}
    if bad:
        print(f"❌ 与 stats.json 的 shi_pattern 桶对不上(本脚本 vs stats):{bad}\n"
              f"   口径漂了,先查清再用这个数。(先跑一遍 build_match.py 看是不是 stats 过期)",
              file=sys.stderr)
        sys.exit(1)

    if "--names" in sys.argv:
        print(names)
        return
    if "--value" in sys.argv:
        print(value)
        return

    print("# 「某氏」诗数(作者只留通名、无个人名)\n")
    print(f"  A 层  原始 {raw_counts.get('A', 0):>4} 首 → 唯一 {len(A):>4}   (stats.json 桶应同此原始数)")
    print(f"  B 层  原始 {raw_counts.get('B', 0):>4} 首 → 唯一 {len(B):>4}")
    print(f"  已认到人、故不计入的 {skipped:>3} 首(curated_poems 逐首归属)")
    print(f"  两层重合(同一首诗两库各存一份) {len(A & B):>4}")
    print(f"  不同署名数(shi_names) {names:>4}")
    print(f"\n  ✅ 去重后 = {value} 首   ← 这是 about 页该用的值")
    print(f"  ⚠️ 朴素相加 {len(A)}+{len(B)} = {len(A) + len(B)} 是错的,"
          f"把重合的 {len(A & B)} 首算了两遍(历来 376/368/367/364 均系此错)")


if __name__ == "__main__":
    main()
