"""诗级排除(data/curated/poem_exclusions.csv):把该从女性语料中剔除的条目滤掉——
既包括「误收到某女性名下、实为他人(多为男性)作」的诗,也包括同一作品的重复条目
(如整组拼接卡与逐首单卡并存,见 check_collection_dupes)。
**build_match(计数/stats)与 build_release(写 women_poems 行)两 loader 共用同一份排除**,
保证 stats.json 的 n_poems 与 women_poems.csv 的行数一致(否则 build_site_data 的「人数×诗数」断言会炸)。

匹配键 = (T2S(corpus_author), T2S(corpus_title)),繁简归一后精确匹配 → 只命中被误收的那一首,
不误伤同名他诗、也不碰真作者(男性)语料(男性本不在女性子集)。

**同题异篇**:标题不足以唯一定位时(如李清照名下四条 title 全等的《失调名》,内容各异),
在 `corpus_text_head` 列填该条正文开头若干字,匹配时一并比对正文(去标点、只看汉字)。
留空 = 只按作者+标题匹配,与历来行为一致。同一 (作者,标题) 下可登记多行:
带 text_head 的先判,都不中再看是否有留空的通配行 —— 故「删同题中的一条、留其余」是安全的。

**⚠️ 一条是另一条的前缀时(`match_mode=exact`)**:默认 `startswith` 前缀匹配,
在「短的那条正文恰是长的那条的开头」时**无法只命中短的**——写短条的正文作 head,长条也会 startswith 它,
两条一起被删(「恰好命中」闸会拦下,但也就做不成这件事)。实例:元淳《句》A 层四联、B 层三联,
B 是 A 的严格前缀。此时在 `match_mode` 列填 `exact`,改为**整篇归一后全等**才算命中。
该列后加于表尾;**旧行不必回填**——csv.DictReader 对缺列返回 None,视同默认 `prefix`。

每条排除须在语料命中≥1 首,否则 assert_all_hit() fail-fast(标题/作者写错、或上游已删该诗→静默无操作)。
"""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_EXCL_CSV = ROOT / "data" / "curated" / "poem_exclusions.csv"

_HAN = re.compile(r"[^一-鿿]")


def _body(text):
    """正文归一:list(paragraphs) 或 str 一律拼平后只留汉字,消除标点/分隔符差异。"""
    if text is None:
        return ""
    if isinstance(text, (list, tuple)):
        text = "".join(str(t) for t in text)
    return _HAN.sub("", str(text))


class Excluder:
    def __init__(self, t2s):
        self._t2s = t2s
        self.keys = {}   # (author_s, title_s) -> [row_idx, ...](同键可多行)
        self.head = {}   # row_idx -> 正文开头(已归一);None = 通配
        self.hits = {}   # row_idx -> count(命中次数;同一首诗在 A/B 两层各一条即 2,属正常)
        self.texts = {}  # row_idx -> {正文归一后的指纹};**这才是护栏的判据**
        self.expected = {}  # row_idx -> 预期不同正文种类数(CSV expected_texts 列,缺省 1)
        self.kind = {}   # row_idx -> "duplicate" | "not_in_female_subset"(见 excluded_kind)
        self.mode = {}   # row_idx -> "prefix"(默认) | "exact"(整篇全等;短条是长条前缀时用)
        if _EXCL_CSV.exists():
            for i, r in enumerate(csv.DictReader(open(_EXCL_CSV, encoding="utf-8"))):
                k = (t2s(r["corpus_author"].strip()), t2s(r["corpus_title"].strip()))
                self.keys.setdefault(k, []).append(i)
                h = _body(t2s((r.get("corpus_text_head") or "").strip()))
                self.head[i] = h or None
                mm = ((r.get("match_mode") or "").strip() or "prefix")
                if mm not in ("prefix", "exact"):
                    raise ValueError(f"poem_exclusions.csv 未知 match_mode: {mm!r}(只允许 prefix/exact)")
                if mm == "exact" and not h:
                    raise ValueError("poem_exclusions.csv: match_mode=exact 必须同时填 corpus_text_head")
                self.mode[i] = mm
                self.hits[i] = 0
                self.texts[i] = set()
                ev = (r.get("expected_texts") or "").strip()
                self.expected[i] = int(ev) if ev else 1
                # 缺省 not_in_female_subset:保守——只有明写 duplicate 才从全库分母扣。
                k = (r.get("corpus_kind") or "").strip() or "not_in_female_subset"
                if k not in ("duplicate", "not_in_female_subset"):
                    raise ValueError(f"poem_exclusions.csv 未知 corpus_kind: {k!r}")
                self.kind[i] = k

    def excluded(self, author, title, text=None):
        """兼容旧调用:命中即 True(不区分 kind)。"""
        return self.excluded_kind(author, title, text) is not None

    def excluded_kind(self, author, title, text=None):
        """命中则返回 "duplicate" / "not_in_female_subset",未命中返回 None。

        **两类的区别只在全库分母**(见 build_match.load_corpus):
        - duplicate  = 同一首诗的重复记录(如整组拼接条与逐首分列条并存)。
          它不是一件独立作品,故分子分母都扣。
        - not_in_female_subset = 语料里**真实存在的独立作品记录**,只是当前不纳入女性子集。
          ⚠️**该名称只表示「不计入女性口径」,不表示「已证实非女性所作」**——这一类里既有
          已有优势证据指向男性作者的误系作品,也有归属未定而保守挂起、以及超出本项目收录
          范围者(如传奇文本中系于人物名下之诗)。它**必须留在全库分母里**,只从女性分子与
          女性子集移出——否则等于假装这首诗不存在,把分母做小、把占比做大。
          (若一律 continue,会连分母一起扣。)
        """
        k = (self._t2s((author or "").strip()), self._t2s((title or "").strip()))
        cand = self.keys.get(k)
        if not cand:
            return None
        body = _body(self._t2s(_body(text))) if text is not None else ""
        # 先判带 text_head 的(更具体),再回落到留空的通配行。
        for i in cand:
            h = self.head[i]
            hit = h and body and (body == h if self.mode[i] == "exact" else body.startswith(h))
            if hit:
                self.hits[i] += 1
                self.texts[i].add(body)
                return self.kind[i]
        for i in cand:
            if self.head[i] is None:
                self.hits[i] += 1
                self.texts[i].add(body)
                return self.kind[i]
        return None

    def assert_all_hit(self):
        stale = [k for k, idxs in self.keys.items() for i in idxs if self.hits[i] == 0]
        if stale:
            raise SystemExit(f"❌ poem_exclusions 校验失败:{stale} 在语料 0 命中"
                             f"(corpus_author/corpus_title/corpus_text_head 与语料不符,或上游已删该诗);"
                             f"请核对或删除该排除。")
        # ── 「恰好命中」护栏 ──────────────
        # 旧闸只查「非零命中」:head 太短而同时匹配同键多条时**全被删而断言照过**。
        # 判据不用「命中次数」(同一首诗在 A/B 两层各一条,次数天然是 2),
        # 而用**匹配到的不同正文种类数**——一条规则本该只指向一首诗。
        # 各行预期值由 CSV `expected_texts` 自校准锁定(缺省 1),无魔数。
        drift = [(k, i, len(self.texts[i]), self.expected[i])
                 for k, idxs in self.keys.items() for i in idxs
                 if len(self.texts[i]) != self.expected[i]]
        if drift:
            lines = "\n".join(
                f"    {k} → 实际匹配 {n} 种不同正文,预期 {e}" for k, i, n, e in drift)
            raise SystemExit(
                "❌ poem_exclusions「恰好命中」校验失败——某条排除规则匹配到的正文种类数变了:\n"
                f"{lines}\n"
                "  多于预期 = 该规则很可能**连别的诗一起删了**(典型:corpus_text_head 太短,\n"
                "  与同题同首句的另一条同时匹配,如《绿窗诗十八首 其三》与其拼接条);\n"
                "  少于预期 = 上游文本变了、该条已不存在,**或当初写进 expected_texts 的预期值本身就录错了**。\n"
                "  ⚠️本闸锁的是「相对当前状态的漂移」,不证明当前状态本身正确——\n"
                "  首次登记某条排除时仍须人工目验它到底命中了哪几首。\n"
                "  → 先目验确认该删哪条,再把 head 写长到足以区分,并更新 expected_texts 列。")


# 进程内单例:同一次 build 里 load_corpus 与 main 共用同一实例(便于统计命中并统一 assert)
_INSTANCE = {}


def get_excluder(t2s):
    if "e" not in _INSTANCE:
        _INSTANCE["e"] = Excluder(t2s)
    return _INSTANCE["e"]
