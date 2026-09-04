# data/

原始与中间数据落这里,不进 git 的大文件用 .gitignore 排除。

获取原始数据(复现用,共约 1.5GB):
```bash
mkdir -p raw/cbdb
# CBDB SQLite(下载地址由 latest.json 提供,解压得 cbdb_YYYYMMDD.sqlite3)
curl -sL -o raw/cbdb/latest.zip "https://huggingface.co/datasets/cbdb/cbdb-sqlite/resolve/main/latest.zip" && unzip -d raw/cbdb raw/cbdb/latest.zip
git clone --depth 1 https://github.com/chinese-poetry/chinese-poetry.git raw/chinese-poetry
git clone --depth 1 https://github.com/Werneror/Poetry.git raw/werneror-poetry
```
注意:脚本内数据库文件名按版本更新(scripts/*.py 顶部 DB 常量)。

建议布局(第一个工作 session 按需调整):
- `raw/chinese-poetry/` — clone 或按需拉取的上游 JSON
- `raw/cbdb/` — CBDB SQLite 离线库(下载方式见下方命令与 docs/methodology.md 数据源表)
- `interim/` — 匹配中间产物(alias 映射表/同名记录匹配对/人工核对清单)
- `out/` — 最终标注子集(发布物)

## curated 人工表(12 张;2026-09-04 起按「出处字段模型 v2」字段化)

- `curated/sources.csv` — 书目表:本项目据以立论的文献,一书一行。`source_id` 为 S+4 位无义码、永不复用;`work_key` 规范书名(只用于聚合);`title / compiler / edition / holder / kind`(总集 / 别集 / 方志 / 正史经部 / 诗话笔记 / 石刻 / 今人著作 / 小说传奇 / 数据库);`id_scheme / id_value` 为 archive.org、维基文库等永久标识;`replaced_by` 废弃重定向;`note` ≤40 汉字。
- `curated/people_sources.csv` — 人物主张—来源关系表,一行=一人一主张一来源:`claim` ∈ name / alias / dynasty / dates / place / status / identity / bio / works_extent;`source_id` → sources;`locator_type` ∈ juan / folio / page / entry / section,配 `locator_value` / `locator_end`;`role` ∈ primary / corroborating / contradicting / secondary_research / exclusion_target / cross_reference(来源在**这条主张**里的角色);`main`=1 标每 (person, claim) 的主源;`status` ∈ accepted / disputed / open 是**本项目的结论**;`qualification` ∈ stated / alt_reading / traditionally / doubtful / circa / according_to 是**原书自己的措辞**;`named_as` 源里写的名;`accessed` 看数字化本的日期;`note` ≤40 汉字。每位补录人(supplement_people)恰有一个 `works_extent` 主源行,答「诗从哪里来」。
- 其余表内联同一组列(`source_id / locator_* / role / status / qualification / named_as / accessed / note`),并各带主键(`sp_id / pe_id / fo_id / tc_id / cp_id / ov_id / al_id`):
  - `supplement_poems.csv` — 语料外补录的诗;`license_basis` ∈ public_domain_text / pd_text_via_modern_edition(后者=正文经今人整理本转录,过渡标记)。
  - `poem_exclusions.csv` — 诗级排除;`exclusion_kind` ∈ duplicate / fiction_character / misattributed / attribution_open / insufficient_evidence / editorial_note_in_text / below_threshold / other;小说传奇作 `role=exclusion_target`;语料内部去重行 `source_id` 留空。
  - `curated_people.csv` / `supplement_people.csv` — 人物表;`cbdb_match` ∈ kin / name_alias_place / name_only / synthetic;`cbdb_rejected_ids` 形如 `568860:other_place;93242:other_dynasty`;`date_precision` ∈ exact / circa / range / unknown;`date_basis` ∈ stated / inferred;`date_research` ∈ not_checked / partial / checked。人物表不再有 `source_note`,所有主张与依据在 `people_sources.csv`。
  - `curated_poems.csv`(诗级归属)、`overrides.csv`(`gender` 补/订性别,`identity` 同名多档时指定归属)、`aliases.csv`(`signature` 语料署名归并,参与匹配并改变统计口径;`search` 大众检索别称,不参与匹配和统计;`display` 展示名;`feature` 字号位)、`field_overrides.csv`(据文献补/覆盖 CBDB 字段,`basis` / `note` 亦 ≤40)、`text_corrections.csv`(数字语料讹字订正)、`absent_works.csv`(传为其作而不收者)。

- **`dynasty` 列的两个特殊值**(2026-09-02 立):`明末清初`/`宋末元初` 出现在 `dynasty` 列时,表示该人**生卒俱无确切年、而文献可证其生活于两朝之际**(如生于前朝可证、卒年不可证),是「不作跨代断言」的标签,不是「已证其跨过 1644/1279」;有确切生卒者仍写 CBDB 原朝代值,跨代与否由生卒年自行判定。依据写在 `field_overrides.csv` 该行 basis。
- **公开自由文本列的规格(2026-09-04 起)**:curated 各表的自由文本列(`note` / `basis` / `reason`)一律写成**指针或结论级边界**,**不超过 40 个汉字**:①书名与卷、叶、栏目的定位补充;②CBDB 编号;③一句读者用数据时必须知道的不确定性(归属未作结论 / 朝代存异说 / 仅据排印本 / 题为本站所加)。样板:`「闺媛」;《柳絮集校补》卷一第一〇页同收,文字同`。

验证锚点(手工确认这批人再跑管线):李清照 · 朱淑真 · 薛涛 · 鱼玄机 · 李冶 · 花蕊夫人 · 班婕妤 · 蔡琰 · 上官婉儿 · 管道升

## 管线运行顺序(2026-07-11 踩坑后固化)

```bash
.venv/bin/python scripts/build_match.py          # 匹配(读 curated/overrides.csv)
.venv/bin/python scripts/build_release.py        # → out/women_poems.csv + stats.json
.venv/bin/python scripts/build_profiles.py       # → out/women_profiles.*(去重计数依赖上一步的 women_poems.csv,顺序错则 n_poems 回退未去重值)
```

## License map

许可总说明见仓库根 [LICENSE](../LICENSE)(§1–§5);本表把它落到文件/表/列。机器可读结构(字段/枚举/主键/外键)见 [`datapackage.json`](datapackage.json);许可分层以本表为准。

### out/

| file · column/rows | license | note |
|---|---|---|
| women_poems.csv · `text` | public domain (§2) | 古诗原文,经上游 MIT 语料数字化 |
| women_poems.csv · `corpus_author`, `title` | 上游语料(MIT 文件) | 依上游数字化原样 |
| women_poems.csv · `dynasty`, `person_id`, `name` | CC BY-NC-SA 4.0 (§3, CBDB) | 匹配/派生列 |
| women_poems.csv · `layer` | CC BY 4.0 (§4, SheWrote) | 本项目分层字段 |
| women_profiles.csv / .json · `supplement` 为空的行 | CC BY-NC-SA 4.0 (§3, CBDB) | 传记字段 |
| women_profiles.csv / .json · `supplement`=1 的行 | CC BY 4.0 (§4),其中源于 CBDB 的字段仍属 §3 | 字段级溯源拟于后续版本补充 |
| stats.json | CC BY 4.0 (§4) | 仅聚合计数,不含 CBDB 记录本身 |

### curated/(12 张表,均 §4 CC BY 4.0,除以下 carve-out)

表内的简短依据类字段(note / basis / reason)随结构化数据同属 §4。**读者向叙事文字(诗注、小传)**见网站,© 她写过,保留所有权利。

| carve-out | license |
|---|---|
| supplement_poems.csv · `text` | public domain (§2) |
| text_corrections.csv 的新旧文本值 | public domain (§2) |
| cbdb_id 非空的 supplement_people 行中源于 CBDB 的字段 | CC BY-NC-SA 4.0 (§3) |

### 其他

| path | license |
|---|---|
| README.md / README.zh.md / llms.txt / docs/ | CC BY-NC-SA 4.0 (§5) |
| article/figs/(项目原创配图) | CC BY-NC-SA 4.0 (§5);品牌元素与商标不随任何许可 |
| scripts/ | MIT |

### `license_basis` 列的语义

`supplement_poems.csv` 的 `license_basis` 描述**该行原始诗文内容**的权利基础(如 `public_domain_text` = 原文为公有领域古籍文字),不是整行或整个文件的仓库许可;行内其余结构化字段按上表归层。

### 朝代推定的表达(2026-09-04 起)

推定朝代不再写在自由文本里:`people_sources.csv` 中 `claim=dynasty` 的行以 `status`(open / disputed)与 `qualification` 表达不确定性;人物表 `dynasty` 列本身仍是单一朝代,或上文所述的「明末清初 / 宋末元初」标签。此前 `source_note` 末尾的「朝代据该书卷内编次」一类句子已随该列一并迁出。
