# data/

原始与中间数据落这里,不进 git 的大文件用 .gitignore 排除。

获取原始数据(复现用,共约 1.5GB):
```bash
# CBDB SQLite(下载地址由 latest.json 提供,解压得 cbdb_YYYYMMDD.sqlite3)
curl -sL -o raw/cbdb/latest.zip "https://huggingface.co/datasets/cbdb/cbdb-sqlite/resolve/main/latest.zip" && unzip -d raw/cbdb raw/cbdb/latest.zip
git clone --depth 1 https://github.com/chinese-poetry/chinese-poetry.git raw/chinese-poetry
git clone --depth 1 https://github.com/Werneror/Poetry.git raw/werneror-poetry
```
注意:脚本内数据库文件名按版本更新(scripts/*.py 顶部 DB 常量)。

建议布局(第一个工作 session 按需调整):
- `raw/chinese-poetry/` — clone 或按需拉取的上游 JSON
- `raw/cbdb/` — CBDB SQLite 离线库(下载方式见下方命令与 docs/methodology.md 数据源表)
- `interim/` — 匹配中间产物(alias 映射表/候选匹配对/人工复核清单)
- `out/` — 最终标注子集(发布物)

## curated 人工表

- `curated/overrides.csv` — CBDB 档案纠错/补注：`gender` 补性别，`identity` 处理同名多候选或重复条目归人。
- `curated/aliases.csv` — 同一人的人工别名补充：`signature` 是语料署名归并，参与匹配并改变统计口径；`search` 是大众检索别称，只进入才女档案别名列表，不参与匹配和统计。

- **`dynasty` 列的两个特殊值**(2026-09-02 立):`明末清初`/`宋末元初` 出现在 `dynasty` 列时,表示该人**生卒俱无确切年、而文献可证其生活于两朝之际**(如生于前朝可证、卒年不可证),是「不作跨代断言」的标签,不是「已证其跨过 1644/1279」;有确切生卒者仍写 CBDB 原朝代值,跨代与否由生卒年自行判定。依据写在 `field_overrides.csv` 该行 basis。
- **依据列(basis / source_note / note)只写四类内容**(2026-09-02 立):①书名、卷次、页码或 imageId/metadataId;②原文字句与本站文本的对照;③CBDB 编号与字段;④校勘异文与不确定性声明。**不写**:谁决定的、用了什么工具、读者或渠道、内部路径、复核过程。这些列随数据集公开,是 CC BY 那层的依据本身;过程留痕一律进内部工作记录,不入本仓。提交前有闸按此拦。

验证锚点(手工确认这批人再跑管线):李清照 · 朱淑真 · 薛涛 · 鱼玄机 · 李冶 · 花蕊夫人 · 班婕妤 · 蔡琰 · 上官婉儿 · 管道升

## 管线运行顺序(2026-07-11 踩坑后固化)

```bash
.venv/bin/python scripts/build_match.py          # 匹配(读 curated/overrides.csv)
.venv/bin/python scripts/build_release.py        # → out/women_poems.csv + stats.json
.venv/bin/python scripts/build_profiles.py       # → out/women_profiles.*(去重计数依赖上一步的 women_poems.csv,顺序错则 n_poems 回退未去重值)
.venv/bin/python scripts/build_starmap_data.py   # → web/starmap_data.js(代表句)
.venv/bin/python scripts/build_site_data.py      # → out/site/(简体导出;末行须见「✅ 全部 N 人诗数与 n_poems 精确一致」)
```

## License map

许可总说明见仓库根 [LICENSE](../LICENSE)(§1–§5);本表把它落到文件/表/列。机器可读版拟于后续版本提供;本表为人类可读版。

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

### curated/(15 张表,均 §4 CC BY 4.0,除以下 carve-out)

表内的简短依据类字段(source_note / basis)随结构化数据同属 §4。**读者向叙事文字(诗注、小传)不随数据集分发**:poem_annotations.csv 与 person_notes.csv 在公开导出中只含结构与依据字段;该类文字仅见于网站,© 她写过,保留所有权利。

| carve-out | license |
|---|---|
| supplement_poems.csv · `text` | public domain (§2) |
| curated_lines.csv · `line`;text_corrections.csv 的新旧文本值 | public domain (§2) |
| cbdb_id 非空的 supplement_people 行中源于 CBDB 的字段 | CC BY-NC-SA 4.0 (§3) |

### 其他

| path | license |
|---|---|
| README.md / README.zh.md / llms.txt / docs/ | CC BY-NC-SA 4.0 (§5) |
| article/figs/(项目原创配图) | CC BY-NC-SA 4.0 (§5);品牌元素与商标不随任何许可 |
| scripts/ | MIT |

### `license_basis` 列的语义

`supplement_poems.csv` 的 `license_basis` 描述**该行原始诗文内容**的权利基础(如 `public_domain_text` = 原文为公有领域古籍文字),不是整行或整个文件的仓库许可;行内其余结构化字段按上表归层。

### `source_note` 的机器可读前缀(2026-09-01 起)

`supplement_people.csv` 的 `source_note` 若以方括号前缀开头,该前缀为**可机械识别的限定标记**,
用于表达 schema 列本身承载不了的不确定性。现有一种:

| 前缀 | 含义 |
|---|---|
| `[朝代=间接推定]` | 该行 `dynasty` 列的值**不是原书直接著录**,而是据卷内编次、总集收录范围或条内可系年之事推出;推定过程见同段正文。 |

⚠️ **`dynasty` 列本身仍是确定值**(如 `明`),便于筛选与统计;要区分「直接著录」与「间接推定」请按本前缀过滤。
当前带此前缀者 3 行 / 共 26 行。
