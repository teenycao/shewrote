#!/usr/bin/env python3
"""导出卡牌站(shewrote-site)构建数据。

展示层口径:站点全部使用简体,以保证主要读者群的可读性;
数据集本体(women_profiles/poems CSV)保持繁体原貌不动——简化只发生在本导出层。

合成三个源:
- data/out/women_profiles.csv  档案(权威字段)
- data/out/women_poems.csv     全部诗作全文
- web/starmap_data.js          代表句 rt/rl(复用星图管线的甄选)

产出 data/out/site/:
- poets.json     全部女性索引(轻,前端舞台/搜索直接吃):id/slug/名/简体名/拼音/朝代/生卒/籍贯/字号/存诗量/代表句
- poems.json     {person_id: [{t,x}]} 全文(重,仅构建期用)

slug 规则:name_pinyin 小写连字符;撞名追加 -{person_id}(可读优先,id 兜底)。
"""
import csv
import html
import io
import json
import re
from pathlib import Path

from opencc import OpenCC

import check_collection_dupes

_T2S = OpenCC("t2s")

# t2s 陷阱与异体字兜底:
# 沈=姓氏,禁转「沉」(OpenCC 在部分语境会转);其余为 OpenCC 不覆盖的异体字
_PROTECT = "沈"
_VARIANTS = {"鵶": "鸦", "僊": "仙", "陜": "陕", "谿": "溪", "栢": "柏", "隣": "邻", "帬": "裙"}

# 「徵」的乐律义(zhǐ,宫商角徵羽)在简体中**保留本字**,不简作「征」——OpenCC t2s 一律转,
# 于是站上出现「安排宫征」「移宫变征」「含宫嚼征」这类错字。
# ⚠️ 不能整字加进 _PROTECT:同一个字的「征召/征兆」义(徵和/徵兵/徵士/徵诗/徵君…)**必须**转「征」。
# 故按上下文护。**规则依据(2026-08-25 逐处枚举,数已复核)**:
#   women_poems.csv 59 处 + supplement_poems.csv 1 处 + overrides.csv 5 处(书名《清代闺阁诗人徵略》,
#   不经本函数)= 三文件当次快照共 65 处「徵」;本正则命中 **19 处**(徵音×3 / 徵招×4 / 变徵×2 /
#   移商换徵×2 / 按徵移宫 / 清商清徵 / 引商刻徵 / 安排宫徵 / 琴徵闲按 / 含宫嚼徵 / 移宫变徵 /
#   和声奏宫徵),逐处目验**全为乐律义**;未命中 46 处逐处目验**全为征召/征兆义**。
#   ⚠️ 该结论的范围**只到上列三文件的当次快照**,不是「一切将来文本」。
# ⚠️ 已知局限(2026-08-25 跨模型复核提出,当前数据未触发):
#   ① 单邻字启发式无词边界能力,「商徵」一类跨词组合会误护;
#   ② 连续「徵」只护得住一个(「宫徵徵」「徵徵音」),当前全库无此形;
#   ③ 将来出现新的乐律语境须补表。判据=该处读 zhǐ 否。
# ⚠️ 本正则跑在 t2s **之前**,所以上下文字必须**繁简两形都列**——
#    2026-08-25 加测试时当场逮到:只列简体时,源文本作「宮徵」「換徵」(繁)就护不住。
#    现网 19 处恰好都是简体上下文,属侥幸不是设计,故补繁体形。
_ZHI_PREV = "宫宮商角羽变變换換嚼刻按琴清"   # 这些字之后的「徵」= 乐律
_ZHI_NEXT = "招音羽"                        # 「徵」之后是这些字 = 乐律(徵招=词牌 · 徵音=乐调)
_ZHI_RE = re.compile(f"(?<=[{_ZHI_PREV}])徵|徵(?=[{_ZHI_NEXT}])")

# 正字 name-level override:OpenCC t2s 把「昇」当「升」的繁体简化(昇→升),但个别人名以「昇」为
# 规范字(通用规范汉字表收录·多用于人名)。此处**只改展示名 n**(见下方 poets.append),
# 不动全局 t2s、不动正文/代表句(全局护会阻断全库正文所有 昇→升,故走更稳的 name-override)。
# ⚠️ ns 字段**故意保持 t2s 简体形态**(如管道升)不套此 override:ns 只进站内搜索索引(buildSearchText),
# 不做显示——如此索引里同时含正字 n(管道昇)与简体 ns(管道升),两种写法都能搜到(搜索侧不做繁简/异体归一)。
# 110223 管道昇:元代书画家(赵孟頫妻),canonical name 及通行文献(《书史会要》《图绘宝鉴》等)均作
# 「管道昇」,t2s 会误简为「升」,故按其名规范字保留正字。
# 55450 庞蕙纕 / 55563 屈蕙𬙋→屈蕙纕 / 90000035 钱蕙纕:同「昇」一类——OpenCC t2s 把「纕」(U+7E95)
# 机械简作「𬙋」(U+2C64B,CJK 扩展 C)。该字极冷僻:常用输入法打不出、多数字体缺字形,而所据一手
# 文献(《嘉定詩鈔》《閨秀詞鈔》等)与通行著录均作「纕」。故按 110223 先例只改展示名 n;
# ns 仍保留 t2s 形态(𬙋)进搜索索引,两种写法都能搜到。(2026-08-18 立,此前三人均显示为 𬙋。)
_NAME_ORTHOGRAPHY = {"110223": "管道昇",
                     "55450": "庞蕙纕", "55563": "屈蕙纕", "90000035": "钱蕙纕"}



def _keep_bmp(src, dst):
    """逐字回退:t2s 把 BMP 字「简」成了 BMP 外(扩展 B/C/D)码位时,保留原字。

    2026-08-19 立。缘由=同一个机制昨天(08-18)已在「纕(U+7E95)→𬙋(U+2C64B)」上发现过,
    但只按 name-override 修了 4 个**展示名**;**诗歌正文里还有 40 个字、约 270 处**没修——
    实测 `scripts/check-font-coverage.mjs` 的 44 字「已知无解」豁免表里,
    **40 个的繁体来源字在源字体 Noto Serif SC(30,928 码位)中都有**
    (篘✓→𥬠✗ · 圞✓→𪢮✗ · 爇✓→𦶟✗ · 殢✓→𣨼✗ …),
    即**不是字体没有,是我们自己把能显示的字换成了显示不了的**,站上回落黑体/豆腐块。

    规则刻意只卡「BMP → 非 BMP」这一种,**不碰任何 BMP→BMP 的正常简化**
    (昇→升 等一律照旧,故原注释里「全局护会阻断全库 昇→升」的顾虑在此不成立)。
    长度不等(一对多/多对一)时不回退,避免错位。
    """
    if len(src) != len(dst):
        return dst
    return "".join(a if (ord(b) > 0xFFFF and ord(a) <= 0xFFFF) else b
                   for a, b in zip(src, dst))


def convert(s, _lang=None, astral_guard=True):
    """astral_guard=False 只给 `ns`(搜索索引)用:那里**故意**保留 t2s 原样形态,
    使正字与 t2s 形态两种写法都能搜到(见 poets.append 处 ns 注释)。"""
    if not s:
        return s
    # 哨兵碰撞闸(2026-08-25 立·跨模型复核提出):下面用 \x00/\x01 占位「护住」不该被 t2s 转的字,
    # 还原时无条件写回「沈」/「徵」——源文本若自带这两个控制字符,就会被**静默篡改成别的字**。
    # 现网数据两者计数均为 0;不 fail-open,撞上即停,由人判该文本是不是脏数据。
    if "\x00" in s or "\x01" in s:
        raise SystemExit("❌ 源文本含哨兵控制字符(\\x00/\\x01),会被 convert() 静默改字:" + repr(s[:60]))
    guarded = s.replace(_PROTECT, "\x00")
    guarded = _ZHI_RE.sub("\x01", guarded)          # 乐律义「徵」按上下文护,见上方注释
    out = _T2S.convert(guarded).replace("\x00", _PROTECT).replace("\x01", "徵")
    for a, b in _VARIANTS.items():
        out = out.replace(a, b)
    if astral_guard:
        out = _keep_bmp(s, out)
    return out

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "out" / "site"
OUT.mkdir(parents=True, exist_ok=True)


# ── 折叠表作用域回归闸(2026-08-21 立·复核提出)────────────────────
# poem_norm.VARIANTS 里的「餠/昺/穽」三字是 2026-08-21 为韩希孟(52533)一人加的,
# 当时实测全库各仅 1 处、全属她。**「今天没外溢」不等于「将来安全」**——
# 尤其「昺」是人名用字(宋末帝赵昺)。故立此闸:一旦这三字出现在 52533 以外的人身上,
# 构建即中止,要求人工复核该处是真异文还是可折叠异体,再决定是否收窄折叠表。
_VARIANT_SCOPE_GUARD = {"餠", "昺", "穽"}
_VARIANT_SCOPE_OWNER = "52533"          # 韩希孟

# ── 展示归一表(本文件 _VARIANTS)的同款作用域闸(2026-08-22 立·复核提出)────
# 上面那道闸管的是 poem_norm.VARIANTS(去重表);_VARIANTS 是**展示归一表**,是另一张。
# 「隣→邻」「帬→裙」两条系 2026-08-22 为崔仲容(94515)、竇梁賓(94886)而加,当时实测全库各仅 1 处。
# 同「昺」的教训:**今天没外溢 ≠ 将来安全**。故一旦这两字出现在指定人以外,构建中止、要求人工复核。
_DISPLAY_VARIANT_OWNERS = {"隣": {"94515"}, "帬": {"94886"}}


def _display_variant_scope_guard(rows):
    stray = {}
    for r in rows:
        pid = r.get("person_id")
        for ch, owners in _DISPLAY_VARIANT_OWNERS.items():
            if pid in owners:
                continue
            if ch in (r.get("text") or "") or ch in (r.get("title") or ""):
                stray.setdefault(ch, []).append(f'{pid} {r.get("name")}《{r.get("title")}》')
    if stray:
        lines = "\n".join(f'  「{c}」→ ' + " · ".join(sorted(set(v))[:5]) for c, v in stray.items())
        raise SystemExit(
            "❌ 展示归一表作用域越界:_VARIANTS 的「隣/帬」当初只为崔仲容(94515)、竇梁賓(94886)而加,\n"
            f"   现在这些字出现在别人名下:\n{lines}\n"
            "   → 先回原书判该处是真异文/人名用字还是可归一的异体;若不可归一,把 _VARIANTS 收窄为定向规则。\n"
            "   (闸建于 2026-08-22,跨模型复核提出)")


def _variant_scope_guard(rows):
    stray = {}
    for r in rows:
        if r.get("person_id") == _VARIANT_SCOPE_OWNER:
            continue
        for ch in _VARIANT_SCOPE_GUARD:
            if ch in (r.get("text") or "") or ch in (r.get("title") or ""):
                stray.setdefault(ch, []).append(f'{r.get("person_id")} {r.get("name")}《{r.get("title")}》')
    if stray:
        lines = "\n".join(f'  「{c}」→ ' + " · ".join(sorted(set(v))[:5]) for c, v in stray.items())
        raise SystemExit(
            "❌ 折叠表作用域越界:poem_norm.VARIANTS 的「餠/昺/穽」当初只为韩希孟(52533)一人而加,\n"
            f"   现在这些字出现在别人名下:\n{lines}\n"
            "   → 先回原书判该处是真异文还是可折叠异体;若是真异文,把折叠表收窄为定向规则。\n"
            "   (闸建于 2026-08-21,见 poem_norm.py 该三字旁注)")


def load_star():
    raw = (ROOT / "web" / "starmap_data.js").read_text()
    m = re.search(r"const STAR_DATA = (\{.*)", raw, re.S)
    d = json.loads(m.group(1).strip().rstrip(";"))
    return {w["id"]: w for w in d["women"]}, d.get("kin", [])


# kin 三元组语义:(a, b, label) = a 是 b 的 label(锚点验证:沈宜修-母->葉小鸞)
# 反向标签:b 在 a 页显示为 INV[label]
KIN_INV = {
    "母": "女", "女兒": "母", "姊": "妹", "姊妹": "姊妹",
    "從妹": "從姊", "從女;姪女": "姑母", "子婦;兒媳": "婆母",
    "夫之姐妹": "兄弟之妻", "孫女": "祖母", "表姐妹": "表姐妹",
    "從姊妹": "從姊妹",
}
KIN_DISP = {"從女;姪女": "姪女", "子婦;兒媳": "兒媳"}

# 注:2026-07-10 曾加过一套「生卒年方向校正」(KIN_AGE_SIGN + 同年降级),本是为遮 build_starmap_data
# 的 sorted() 丢方向 bug。2026-07-13 已在源头保方向(见 build_starmap_data),且经交叉核实发现
# 估算生年会误翻真实 kin code(张学雅一门姐妹估年并列 1649 → 误把长姊学雅翻成妹),故整套年龄启发式移除:
# 方向与长幼一律以 CBDB kin code 为准。生卒年真实性交由 v1.4 MQWW 系统校验单独处理。


def build_kin(kin_pairs):
    """person_id -> [{id, rel}];方向与长幼以 CBDB kin code 为准,正反双向展开。"""
    out = {}
    seen = set()
    for a, b, lab in kin_pairs:
        if (a, b, lab) in seen:
            continue
        seen.add((a, b, lab))
        # 方向与长幼一律以 CBDB kin code 为准(build_starmap_data 已在三元组主宾中保方向)。
        # 既不按生卒年翻转方向,也不对同年姐妹降级:CBDB 生年多为估算上界(如张学雅一门姐妹并列
        # 估作 1649),用不可靠估算年覆盖 kin code 会致错(2026-07-13 交叉核实:张学雅/张学鲁
        # 曾被误翻;故完全以 kin code 为准)。生卒年真实性待 v1.4 MQWW 系统校验时另行核。
        out.setdefault(b, []).append({"id": a, "rel": KIN_DISP.get(lab, lab)})
        inv = KIN_INV.get(lab)
        if inv:
            out.setdefault(a, []).append({"id": b, "rel": inv})
    print(f"kin: 方向与长幼一律以 CBDB kin code 为准({sum(len(v) for v in out.values())} 条展示)")
    return out


def slugify(py, pid, used):
    s = re.sub(r"[^a-z0-9]+", "-", py.lower()).strip("-") or f"p-{pid}"
    if s in used:
        s = f"{s}-{pid}"
    used.add(s)
    return s


def clean_py(py):
    """展示用拼音归一:HTML 实体解码 + 空白折叠。

    **只用于 `py` 展示字段,绝不喂给 slugify** —— slug 必须继续由**原始** name_pinyin 生成,
    否则已公开的 URL 会断:如「暨氏女」原始 py 作 `Ji Shi n&uuml;`,slug 是 `ji-shi-n-uuml`;
    实体解码成 `Ji Shi nü` 后再 slugify 会得到 `ji-shi-n`(ü 被非 ASCII 规则吃掉),换了个地址。
    双空格那 134 人恰好不受影响(slugify 的 `[^a-z0-9]+` 贪婪,一个或多个空白都折成一个 `-`),
    但一并从原始值取 slug,规则才统一、以后不必逐例判断。
    (CBDB name_pinyin 原样带进,上游即含双空格与实体;此处不改 data/out,只改站点展示。)
    """
    return re.sub(r"\s+", " ", html.unescape(py or "")).strip()


_POS_DIGIT = {"○": 0, "一": 1, "二": 2, "三": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_DIGIT = ["", "一", "二", "三", "四", "五", "六", "七", "八", "九"]
_POS_SERIAL = re.compile(r"其([一二三四五六七八九])([○一二三四五六七八九])(?![○一二三四五六七八九])")


def normalize_serial(title):
    """组诗序号:位值制「其一○」→ 常用中文「其十」(仅展示层)。

    chinese-poetry(《全宋诗》系)对十以上的组诗序号用**位值制**——一○=10、一一=11、五○=50。
    这是编者的著录写法,中文读者读起来像错字(「宫词 其一二」)。同一首诗在 Werneror 层
    题作「宫词 其十二」,但跨层去重保留 A 层(它带分行结构、诗句能正确断行),于是站上显示的
    是位值制那一版。
    **序号是编者所加、非诗人原题**,故只在展示层归一,`data/out` 的题名保持语料原貌。
    (影响约 30 首。)
    """
    def sub(m):
        _SERIAL_HITS.append(m.group(0))
        v = _POS_DIGIT[m.group(1)] * 10 + _POS_DIGIT[m.group(2)]
        tens, ones = divmod(v, 10)
        return "其" + ("十" if tens == 1 else _CN_DIGIT[tens] + "十") + _CN_DIGIT[ones]
    return _POS_SERIAL.sub(sub, title or "")


# 命中计数护栏:正则本身偏宽(会转题名任意位置的「其一二」一类串),当前经人工枚举确认
# 只命中 30 条(杨皇后 22 / 李清照 7 / 朱淑真 1)。若上游换源或新增诗人带来更多命中,
# 须人工复核那些新命中是否真是组诗序号(而非「其一、二」省顿号式合称等),故超出即失败。
_SERIAL_HITS = []
_SERIAL_AUDITED = 30


def assert_serial_scope():
    n = len(_SERIAL_HITS)
    if n > _SERIAL_AUDITED:
        raise SystemExit(
            f"❌ 组诗序号归一命中 {n} 处,超出已人工审核的 {_SERIAL_AUDITED} 处。\n"
            f"  新增命中:{sorted(set(_SERIAL_HITS))}\n"
            f"  → 请逐条确认它们确为组诗序号(位值制编号),而非「其一、二」合称或题内数字;"
            f"确认后再调高 _SERIAL_AUDITED。")
    print(f"组诗序号归一:{n} 处(已审核上限 {_SERIAL_AUDITED})")


def assert_slug_lock(poets):
    """slug 锁:已公开的 person→slug 映射不许变;新人自动登记。

    slug 是**已公开的持久标识**(/poet/<slug> 已被搜索引擎收录、已在百度推送优先表里、
    读者可能已收藏),但它是从可变的上游字段 name_pinyin 现推出来的 —— 上游改一个空格、
    有人「顺手」把 clean_py 接进 slugify,URL 就会静默改掉,而站上没有 301。
    故把映射锁进 data/curated/slug_lock.csv,构建期比对:**旧人 slug 变了即 fail-fast**。

    (2026-07-29 立。同版把 py 展示值做了清洗而 slug 仍走原始值 —— 正是这种「同一字段两种
    取值」最容易被后来者统一掉,故加锁。)
    新人自动追加、只打印提示:锁的目的是防既有 URL 漂移,不是拦新增。
    """
    lock_path = ROOT / "data" / "curated" / "slug_lock.csv"
    cur = {p["id"]: p["slug"] for p in poets}
    old = {}
    if lock_path.exists():
        with open(lock_path, newline="", encoding="utf-8") as f:
            old = {r["person_id"]: r["slug"] for r in csv.DictReader(f)}
    drift = [(pid, old[pid], cur[pid]) for pid in old if pid in cur and old[pid] != cur[pid]]
    if drift:
        lines = "\n".join(f"    {pid}: {a} → {b}" for pid, a, b in drift[:20])
        raise SystemExit(
            f"❌ slug 锁校验失败:{len(drift)} 位已公开诗人的 slug 变了(会断链,站上无 301):\n{lines}\n"
            f"  → 若确属有意改动,须先定 301 或旧 slug 别名,再手工更新 data/curated/slug_lock.csv")
    gone = [pid for pid in old if pid not in cur]
    if gone:
        print(f"⚠️ slug 锁:{len(gone)} 位已登记诗人不在本次产物中({gone[:5]}…),锁行保留未删")
    new = [pid for pid in cur if pid not in old]
    if new:
        merged = dict(old)
        merged.update({pid: cur[pid] for pid in new})
        rows = sorted(merged.items(), key=lambda r: int(r[0]) if r[0].isdigit() else 0)
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(["person_id", "slug"])
        w.writerows(rows)
        lock_path.write_bytes(buf.getvalue().encode("utf-8"))
        print(f"slug 锁:新登记 {len(new)} 人({', '.join(cur[p] for p in new[:5])}…)")
    else:
        print(f"slug 锁:{len(old)} 人映射未变 ✅")


def split_display_lines(x):
    """站点侧 splitLines 的数据侧对应实现(先 '/' 再终止符)。

    ⚠️ 站点侧唯一实现在 ../shewrote-site/src/lib/split-lines.mjs;两份的一致性由
    scripts/test_splitlines_parity.py **全库逐首**比对看住(2026-08-26 立)。改这里必须同步改那里。
    """
    return [seg.strip()
            for c in str(x or "").split("/")
            for seg in re.split(r"(?<=[。！？!?])", c)
            if seg.strip()]


# py str.strip() 与 JS String.prototype.trim() 的空白集合**并不相同**——实测两处分叉:
#   U+0085(NEL)  python 吃、JS 不吃      U+FEFF  JS 吃、python 不吃
# 诗行拆分两侧各有一份实现(见 split_display_lines),这两个字符只要混进正文,两侧就会切出不同的行,
# 而行序正是划线键的一部分 -> 读者已划的线静默错位。**不改 trim 语义去对齐**(那会动到既有诗的
# 分行、键照样漂),改为把这两个字符挡在数据之外。分叉集合本身由 scripts/test_splitlines_parity.py
# 每次跑时重新测出并与此处对照,集合变大即报。(2026-08-26 立,跨模型复核提示后实测得到。)
DIVERGENT_WS = {"\u0085", "\ufeff"}


def assert_no_divergent_ws(poems_by_person):
    hits = [(pid, po.get("t"), hex(ord(c)))
            for pid, plist in poems_by_person.items() for po in plist
            for c in DIVERGENT_WS if c in str(po.get("x") or "")]
    if hits:
        raise SystemExit(
            f"[X] 正文里混进了 py/js 拆行分叉字符,共 {len(hits)} 处(前 5:{hits[:5]}):\n"
            f"   这些字符 python strip 与 JS trim 一个吃一个不吃 -> 两侧切出的行数不同 -> "
            f"划线键 (slug, 诗序, 行序) 静默错位、读者已划的线失效。\n"
            f"   -> 先在上游/curated 侧把它们去掉,不要靠改 trim 语义对齐(那会动到既有诗的分行)。")


def apply_fragments(frags, poems_by_person):
    """把 poem_fragments.csv 的逐联原题贴到对应的诗上,写进 poem["f"]。

    块 = 语料 '/' 分出的**一联**(不是一个展示行);一块内可含多个展示行,每行带自己的 li。
    校验四道,全部 fail-fast:①basis 必填 ②from_titles 槽数 == 联数
    ③块内各行按序拼起来须与 split_display_lines 逐项全等 ④每条须命中恰 1 首。
    回命中数(=len(frags),否则已经抛了)。
    """
    frag_hits = [0] * len(frags)
    for pid, plist in poems_by_person.items():
        for poem in plist:
            for i, fr in enumerate(frags):
                mc = fr.get("match_contains") or ""
                if not mc.strip():
                    raise SystemExit(f"poem_fragments.csv 缺 match_contains(空串会命中同人全部诗): "
                                     f"{fr.get('person_id')} {fr.get('match_title')}")
                if fr["person_id"].strip() != pid or fr["match_title"] != poem["t"] or mc not in poem["x"]:
                    continue
                if not (fr.get("basis") or "").strip():
                    raise SystemExit(f"poem_fragments.csv 缺 basis(须注明书证): {pid} {poem['t']}")
                if poem.get("f"):
                    raise SystemExit(f"❌ poem_fragments 有两条规则命中同一首: {pid}《{poem['t']}》"
                                     f"—— 后一条会静默覆盖前一条的原题,必须收窄 match_contains")
                couplets = [c for c in poem["x"].split("/") if c.strip()]
                raw = fr.get("from_titles") or ""
                titles = [t.strip() for t in raw.split(";")]
                if len(titles) != len(couplets):
                    hint = ("(单联者留空即可)" if len(couplets) == 1 else
                            f"(本首 {len(couplets)} 联,原题不详的留空槽,即写 {len(couplets) - 1} 个分号)")
                    raise SystemExit(
                        f"❌ poem_fragments 联数不符: {pid}《{poem['t']}》语料 '/' 分出 {len(couplets)} 联 / "
                        f"from_titles {len(titles)} 槽。二者须严格相等{hint}")
                blocks, li = [], 0
                for c, ti in zip(couplets, titles):
                    segs = [seg.strip() for seg in re.split(r"(?<=[。！？!?])", c) if seg.strip()]
                    blocks.append({"t": ti, "l": [{"x": seg, "i": li + k} for k, seg in enumerate(segs)]})
                    li += len(segs)
                # 不变量:块内各行按序拼起来必须与 split_display_lines 逐项全等。
                # ⚠️它保证的是「**数据侧**生成的 f[].l[].i 与**数据侧**拆行逐项一致」,
                # 不是全局保证:跨语言那一半靠 test_splitlines_parity.py,而手改产物 JSON、
                # 旧缓存、迁移脚本仍可绕过。比「总数相等」强(总数相等不能证明没换位),
                # 但别写成「唯一保证」(跨模型复核 2026-08-26 指出措辞过硬)。
                flat = [ln["x"] for b in blocks for ln in b["l"]]
                ref = split_display_lines(poem["x"])
                if flat != ref:
                    raise SystemExit(
                        f"❌ poem_fragments 分行不变量失败: {pid}《{poem['t']}》"
                        f"块内行序与 splitLines 不一致\n  块内={flat}\n  参照={ref}")
                poem["f"] = blocks
                frag_hits[i] += 1
    bad = [(frags[i]["person_id"], frags[i]["match_title"], frag_hits[i])
           for i in range(len(frags)) if frag_hits[i] != 1]
    if bad:
        raise SystemExit(f"❌ poem_fragments 校验失败(每条须命中恰 1 首,防 stale/歧义):{bad}")
    return len(frags)


def main():
    star, kin_pairs = load_star()
    kin_by_person = build_kin(kin_pairs)

    # A/B 层去重,键与 build_profiles.py 完全同构(v1.2 起:忽略标题,poem_norm 全文归一。
    # 旧键无法覆盖标题规范差「六首 一/其一」与异体字「鴈/雁」造成的重复。)
    # 用 .venv/bin/python 运行(opencc 在 venv 里);跑完校验总数=Σn_poems
    # 注:A 行在 csv 前部——同诗两版保留 A(带 / 分行结构,展示需要)
    from poem_norm import Deduper
    poems_by_person = {}
    dd = Deduper()
    with open(ROOT / "data" / "out" / "women_poems.csv") as f:
        _rows = list(csv.DictReader(f))
        _variant_scope_guard(_rows)
        _display_variant_scope_guard(_rows)
        for r in dd.dedupe_records(_rows):
            poems_by_person.setdefault(r["person_id"], []).append(
                {"t": normalize_serial(convert(r["title"], "zh-cn")), "x": convert(r["text"], "zh-cn")}
            )

    # 补源诗(supplement_poems.csv,include_in_site):语料外补录,汇入展示;带 s=sup 供页面标出处(§6)。
    # 语料 women_poems.csv 保持纯语料不含补源——此为站点组装层合并。
    # transcription_status 值域(2026-09-01 立)。⚠️改这里前先读上面 pd 那段注释。
    #   verified          出处已核、正文逐字目验
    #   verified_emended  出处已核,但正文有个别字**不可径读**、系校定(推定);须另加诗注向读者说明
    #   needs_proofread   出处或正文尚未核实 → 页面挂「出处待核」
    KNOWN_STATUSES   = {"", "verified", "verified_emended", "needs_proofread"}
    PENDING_STATUSES = {"needs_proofread"}

    SUP_POEMS = ROOT / "data" / "curated" / "supplement_poems.csv"
    if SUP_POEMS.exists():
        n_sup = 0
        for r in csv.DictReader(open(SUP_POEMS, encoding="utf-8")):
            if (r.get("include_in_site") or "1").strip() != "1":
                continue
            _poem = {"t": convert(r["title"], "zh-cn"), "x": convert(r["text"], "zh-cn"),
                     "s": "sup", "sr": convert((r.get("source_title") or "").strip(), "zh-cn")}
            # 待核补录:transcription_status 属 PENDING_STATUSES → 带 pd 标,页面显示「出处待核」而非假出处。
            # ⚠️ 2026-09-01 由「非 verified 即待核」改为**白名单式显式列举**。病根:该判断把
            #   「出处待核」与「出处已核、但正文有个别字系校定」混成一类,而二者对读者的含义相反——
            #   前者是「这首诗的来历我们还没核」,后者是「来历核过了,只有一个字是我们推的」。
            #   盛善才《哭夫》即后者(该字印面残损不可径读,依文义+同刻字形校定,已另加诗注说明):
            #   若沿用旧判断,给它挂「出处待核」是**假话**——它的三页书影全部逐页目验过。
            #   ∴ 新增值一律**默认不挂 pd**,要挂必须显式进 PENDING_STATUSES,避免下次加值时静默误标。
            _st = (r.get("transcription_status") or "").strip()
            if _st not in KNOWN_STATUSES:
                raise SystemExit(
                    f"supplement_poems.csv 出现未登记的 transcription_status={_st!r}"
                    f"(person_id={r.get('person_id')} 《{r.get('title')}》)。"
                    f"新增取值须先在 build_site_data.py 的 KNOWN_STATUSES/PENDING_STATUSES 登记,"
                    f"并想清它该不该挂「出处待核」标。")
            if _st in PENDING_STATUSES:
                _poem["pd"] = 1
            poems_by_person.setdefault(r["person_id"].strip(), []).append(_poem)
            n_sup += 1
        if n_sup:
            print(f"补源诗: +{n_sup} 首(语料外,带 s=sup)")

    # 民选代表句(curated_lines.csv):读者划线聚合 ≥3 独立 UV 达标、人工逐字回 women_poems.csv
    # 核过属实的句子,顶替程序摘句(第一首第一句,无质量排序)。键=person_id。
    # 存 poem/line 索引 + 已核文本:build 时按索引回 poems.json 解析并断言 == 存档文本——
    # 数据版本索引若漂移(重排/合并)即抛错,绝不静默显错句(内容真实性铁律)。
    def _split_lines(x):
        out = []
        for chunk in str(x or "").split("/"):
            for seg in re.split(r"(?<=[。！？!?])", chunk):
                seg = seg.strip()
                if seg:
                    out.append(seg)
        return out

    voted_lines = {}
    VOTED = ROOT / "data" / "curated" / "curated_lines.csv"
    CROWD_MIN = 3  # 与站点 services/marks + [slug].astro 的 CROWD_MIN 同阈
    if VOTED.exists():
        for r in csv.DictReader(open(VOTED, encoding="utf-8")):
            pid = r["person_id"].strip()
            pi, li = int(r["poem_index"]), int(r["line_index"])
            n_uv = int(r["n_uv"])
            plist = poems_by_person.get(pid) or []
            if pid in voted_lines:  # 一人一句:重复 person_id 即数据错
                raise SystemExit(f"民选代表句重复 person_id: {r['name']}({pid})")
            if n_uv < CROWD_MIN:  # 未达阈值的行不该在表里
                raise SystemExit(f"民选代表句未达阈值: {r['name']} n_uv={n_uv}<{CROWD_MIN}")
            if not (0 <= pi < len(plist)):
                raise SystemExit(f"民选代表句 poem 索引越界: {r['name']} poem={pi}(np={len(plist)})")
            lines = _split_lines(plist[pi]["x"])
            if not (0 <= li < len(lines)):
                raise SystemExit(f"民选代表句 line 索引越界: {r['name']} poem={pi} line={li}")
            got = lines[li]
            # 文本断言:索引若因数据版本漂移指向别的句子,即抛错,绝不静默显错句(铁律)
            if got != r["line"]:
                raise SystemExit(
                    f"民选代表句漂移: {r['name']} poem={pi} line={li}\n"
                    f"  存档: {r['line']}\n  现解析: {got}\n"
                    f"  → 数据版本索引已变,须重拉划线快照核对 curated_lines.csv")
            # 出处断言:CSV title 必须与实际 poem 标题一致(防装饰字段悄悄写错、误导核对)
            if r["title"] != plist[pi]["t"]:
                raise SystemExit(
                    f"民选代表句出处不符: {r['name']} poem={pi}\n"
                    f"  CSV title: {r['title']}\n  实际 poem: {plist[pi]['t']}")
            voted_lines[pid] = {"rt": plist[pi]["t"], "rl": got, "n": n_uv}
        if voted_lines:
            print(f"民选代表句: {len(voted_lines)} 位读者划出的句子顶替程序摘句")

    # 人物级注(person_notes.csv):挂在人身上而非诗上的读者可见注。
    # 两种 scope:
    #   name = 展示名的证据状态(如王玉京:史传只称「卫敬瑜妻王氏」,「玉京」出处未查到);
    #   bio  = 小传(2026-08-30 开;teeny 看卓英英页时指出「这种该放小传而不是诗注」——
    #          她有 4 首而那条人物级的话只挂在第 1 首下,读者点开另外三首什么都看不到)。
    #          ⚠️这不是把 ⚪#10「诗人简介」整条长线做完,只是让已写出的人物级文字待在对的位置。⚠️这不是把方法论搬上前端:**人物称谓本身的证据状态属事实呈现**
    # (2026-08-02 跨模型复核指出:名字无保留地印在人物页,而保留只写在修订记录里,读者看不到)。
    # basis 列记文献依据、不上前端。scope 预留 bio 等(站点 feedback #10 诗人简介同域)。
    PNOTES = ROOT / "data" / "curated" / "person_notes.csv"
    person_notes = {}
    if PNOTES.exists():
        for r in csv.DictReader(open(PNOTES, encoding="utf-8")):
            pid = (r.get("person_id") or "").strip()
            scope = (r.get("scope") or "").strip()
            note = (r.get("note") or "").strip()
            if not pid or not note:
                raise SystemExit(f"person_notes.csv 行不完整: {r}")
            if scope not in ("name", "bio"):
                raise SystemExit(f"person_notes.csv 未知 scope: {scope!r}(支持 name / bio)")
            if not (r.get("basis") or "").strip():
                raise SystemExit(f"person_notes.csv 缺 basis(须注明文献依据): {pid}")
            if scope in person_notes.get(pid, {}):
                raise SystemExit(f"person_notes.csv 同一 person_id 同一 scope 重复: {pid} / {scope}")
            person_notes.setdefault(pid, {})[scope] = note
    if person_notes:
        print(f"人物级注: {len(person_notes)} 条")

    # 诗注/正题覆盖(poem_annotations.csv):给个别诗补正题 + 考注(如薛涛裸题「句」→《续父井梧吟》+ 神童续父注)。
    # 键=(person_id, 简体题, 正文含子串);每条须命中恰好 1 首,否则 fail-fast(防 stale/歧义)。仅改展示层,不动语料/诗数。
    # 放在民选代表句校验之后:代表句按原题/索引校验完毕,正题覆盖不扰其断言(薛涛代表句=《春望词》,与本注「句」不同首)。
    ANN = ROOT / "data" / "curated" / "poem_annotations.csv"
    # (pid, 旧题) → 新题:供下方代表句 rt 同步订正。星图管线(build_starmap_data)先于本步跑、
    # 拿不到正题覆盖,故 star 里的 rt 会留旧题;若该诗恰是此人代表句,页面 hero 区就会显示已订正
    # 掉的错题(2026-07-25 王庄妃《题蓟州汤泉》→《无题》实测暴露;薛涛那条因代表句非同首而未触发)。
    title_fix = {}
    if ANN.exists():
        anns = list(csv.DictReader(open(ANN, encoding="utf-8")))
        ann_hits = [0] * len(anns)
        for pid, plist in poems_by_person.items():
            for poem in plist:
                for i, a in enumerate(anns):
                    if a["person_id"].strip() == pid and a["match_title"] == poem["t"] \
                            and a["match_contains"] in poem["x"]:
                        if a.get("new_title", "").strip():
                            title_fix[(pid, poem["t"])] = a["new_title"].strip()
                            poem["t"] = a["new_title"].strip()
                        if a.get("note", "").strip():
                            poem["note"] = a["note"].strip()
                        ann_hits[i] += 1
        stale = [(anns[i]["person_id"], anns[i]["match_title"], ann_hits[i])
                 for i in range(len(anns)) if ann_hits[i] != 1]
        if stale:
            raise SystemExit(f"❌ poem_annotations 校验失败(每条须命中恰 1 首,防 stale/歧义):{stale}")
        if anns:
            print(f"诗注/正题: {len(anns)} 条已应用")

    # 残句形态(poem_fragments.csv,2026-08-22 定「方案二·每联独立成块」):
    # 《全唐诗》的「句」是辑佚栏目——收的是原书此处每个篇名下只录一两联者,编者收拢在其名下,每联缀小字篇名。
    # 上游数字化时把那层小字篇名丢了,只留数联连排的正文 → 站上读成一首多句诗(实为数篇各录一联)。
    # 本表把原题按序补回,展示层每联独立成块。⚠️**仍是一条记录,诗数不变**——绝不拆成多条:
    # 拆开等于宣称站上有《寄赠》等数首完整之诗,而原书此处每篇只录一联,是结论比证据硬。
    # 键同 poem_annotations:(person_id, 简体题, 正文含子串),每条须命中恰 1 首,否则 fail-fast。
    #
    # ⚠️ 2026-08-26 改「块↔行」为一对多(2026-08-22 第二轮复核提出的数据模型缺陷):
    #   旧模型每块恰含一个展示行,于是**某联内部若另有句号,它会被切成两块**,第二块凭空多出一个
    #   「所出篇名未载」的块头 —— 那是把「展示分行」当成了「联」。现在**块 = 语料 '/' 分出的一联**,
    #   一块内可含多个展示行,每行带自己的 li(与 splitLines 同序同数,划线键不变)。
    #   ∴ from_titles 的条数 = **联数(即 '/' 段数)**,不再是展示行数。
    # from_titles 用 ; 分隔,空槽=该联原题不详(不硬凑题名,「不造题」红线);全空亦合法
    # (原书此处两联都没给篇名),故不设「至少一个非空」——**意图性由必填的 basis 承担**。
    FRAG = ROOT / "data" / "curated" / "poem_fragments.csv"
    if FRAG.exists():
        frags = list(csv.DictReader(open(FRAG, encoding="utf-8")))
        n_frag = apply_fragments(frags, poems_by_person)
        if n_frag:
            print(f"残句形态: {n_frag} 条已应用")

    # 《句》系体例说明(2026-08-26 定;当日经复核改过一次措辞):
    # 题作《句》而**没有**逐联原题可补的那批(现 36 首),逐首取书证成本与收益不成比例,
    # 而读者今天根本不知道「句」是什么意思。故只加一句**只讲体例、不对任何一首下断言**的说明。
    # ⚠️**初稿写的是「某人的诗只剩一两联传世时,收在她名下题作《句》」,已废**:
    # 「只剩……传世」是**存佚**判断,而这句话贴在一首具体的诗底下,读者会读成对**这一首**的断言——
    # 与 v1.5.41.1 判为回归的「全篇已佚」是同一个毛病,只是换了副面孔(跨模型复核 2026-08-26 指出)。
    # 现文只说总集把零散诗句汇在一起题作《句》,不涉任何一首的全篇存佚。
    # 一位诗人页上只在**她的第一首**《句》上出一次(李清照有 17 首《句 其N》,每首都出=噪音)。
    JU_TITLE = re.compile(r"^句(\s|$)")   # 「句」「句 一」「句 其三」命中;「续韦蟾句」不命中
    ju_marked = 0
    for pid, plist in poems_by_person.items():
        for poem in plist:
            if JU_TITLE.match(poem.get("t") or "") and not poem.get("f"):
                poem["jl"] = 1          # jl = 辑佚残句(体例说明)
                ju_marked += 1
                break                   # 每人只标第一首
    if ju_marked:
        print(f"《句》系体例说明: {ju_marked} 位诗人各标 1 首")

    assert_no_divergent_ws(poems_by_person)

    poets, used = [], set()
    with open(ROOT / "data" / "out" / "women_profiles.csv") as f:
        rows = list(csv.DictReader(f))
    # 存诗量降序、同量按名,与星图一致的稳定顺序
    rows.sort(key=lambda r: (-int(r["n_poems"] or 0), r["name"]))

    s = lambda v: convert(v, "zh-cn") if v else v
    for r in rows:
        pid = r["person_id"]
        st = star.get(pid, {})
        rt, rl = s(st.get("rt")), s(st.get("rl"))
        if not rl:  # 补源人等无星图代表句:取首诗兜底(poems_by_person 已简体,不再转)
            fp = (poems_by_person.get(pid) or [{}])[0]
            rt = rt or fp.get("t")
            body = fp.get("x") or ""
            rl = rl or (body.split("。")[0][:24] + ("。" if "。" in body[:25] else ""))
        # 民选顶替:读者划出的句子胜过程序摘句/兜底,rlv=达标票数(供页面「读者划出」徽标)
        rlv = None
        v = voted_lines.get(pid)
        if v:
            rt, rl, rlv = v["rt"], v["rl"], v["n"]
        # 正题订正**必须放在最后**:rt 有三条来源(星图 / 首诗兜底 / 民选顶替),前两条早于
        # poem_annotations 覆盖生成、民选的 v["rt"] 也是在覆盖前记录的(见上方 voted_lines 赋值)。
        # 若订正写在前面,任何一位「民选代表句所在诗恰被改过题」的诗人,首屏都会显示已订正掉的旧题。
        # (须在全部 rt 来源决定之后执行,置于此处方能全覆盖。)
        rt = normalize_serial(rt)   # 星图来源的 rt 未过上面的归一,此处补齐
        rt = title_fix.get((pid, rt), rt)
        # 人物级注:name(展示名的证据状态)在前、bio(小传)在后,同人两种都有则拼接。读者可见。
        _pn = person_notes.get(pid) or {}
        nn = " ".join(x for x in (_pn.get("name"), _pn.get("bio")) if x) or None
        # hb = 有小传。给人物页「稀疏提示块」用:写过小传的人不该再被说成「只找到一个署名和一个朝代」。
        # ⚠️**不能用 nn 代替** —— scope=name 的注(如谁氏女「这不是她的名字」)不增加生平信息,不该抑制该块。
        # (2026-08-30 建:当日先在站仓判据处留了「暂无实例故未建」的注,补嵩山女小传时当场就有了实例。)
        hb = bool(_pn.get("bio")) or None
        al = (r["aliases"] or "").replace(" / ", "、")
        kin = kin_by_person.get(pid)
        poets.append({
            "id": pid,
            "slug": slugify(r["name_pinyin"] or "", pid, used),
            "n": _NAME_ORTHOGRAPHY.get(pid, s(r["name"])),
            "ns": convert(r["name"], "zh-cn", astral_guard=False),  # ns 只进搜索索引、不做显示:保持 t2s 简体(如管道升),使正字/简体两形都可搜到;展示正字走 n(见 _NAME_ORTHOGRAPHY)
            "py": clean_py(r["name_pinyin"]),
            "dy": s(r["dynasty"]),
            "b": int(r["birth_year"]) if r["birth_year"] else None,
            "d": int(r["death_year"]) if r["death_year"] else None,
            "pl": s(r["place"]) or None,
            "al": s(al) or None,
            "als": s(al) or None,
            "nn": s(nn) if nn else None,
            "hb": hb,
            "np": int(r["n_poems"] or 0),
            "rt": rt,
            "rl": rl,
            "rlv": rlv,
            "mqww": r["in_mqww"] == "1",
            "kin": [{"id": k["id"], "rel": s(k["rel"])} for k in kin] if kin else None,
            "sup": r.get("supplement") == "1",
        })

    (OUT / "poets.json").write_text(
        json.dumps(poets, ensure_ascii=False, separators=(",", ":"))
    )
    (OUT / "poems.json").write_text(
        json.dumps(poems_by_person, ensure_ascii=False, separators=(",", ":"))
    )
    n_poems = sum(len(v) for v in poems_by_person.values())
    np_sum = sum(p["np"] for p in poets)
    print(f"poets.json: {len(poets)} 人 | poems.json: {n_poems} 首(去重后) vs Σn_poems={np_sum}")
    mismatch = [(p["n"], p["np"], len(poems_by_person.get(p["id"], [])))
                for p in poets if p["np"] != len(poems_by_person.get(p["id"], []))]
    if mismatch:
        print(f"⚠️ {len(mismatch)} 人条数与 np 不符(转换器差异?),前 5: {mismatch[:5]}")
    else:
        print(f"✅ 全部 {len(poets)} 人诗数与 n_poems 精确一致")
    missing_rep = sum(1 for p in poets if not p["rl"])
    assert_serial_scope()
    assert_slug_lock(poets)
    print(f"无代表句: {missing_rep} | slug 撞名兜底: {sum(1 for p in poets if p['slug'].endswith('-'+p['id']))}")

    # 整组拼接重复(合集卡 vs 单首卡):只报警不删,命中须逐条目验后写 poem_exclusions。
    check_collection_dupes.report(poems_by_person, {p["id"]: p["n"] for p in poets})


if __name__ == "__main__":
    main()
