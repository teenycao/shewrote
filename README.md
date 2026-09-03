# SheWrote 她写过 · 中国古代才女

[![DOI](https://zenodo.org/badge/1287923135.svg)](https://doi.org/10.5281/zenodo.21740481)

**Women Poets of Premodern China: The Visible Women**

[中文说明 → README.zh.md](README.zh.md)

📖 **[Visit the archive → shewrote.teenycao.com](https://shewrote.teenycao.com/)** — every one of the 1,019 women has her own page: names, kinship, and the poems attributed to her that this archive has recorded so far.

**Of 763,508 classical Chinese poems from pre-Qin through Qing, only 1.5% can be attributed to women. In the Tang–Song corpus alone, the figure drops to 0.35%.**

No open dataset could answer this before — the most-starred classical-poetry corpus does not even carry a gender field. This repository is the first gender-annotated open dataset of classical Chinese poetry — built by cross-matching author names in open poetry corpora against the gender field of Harvard's [China Biographical Database (CBDB)](https://cbdb.hsites.harvard.edu/).

![Word cloud of women poets of premodern China](article/figs/en/fig1_cloud.png)

## Why

China has a long and luminous poetic tradition. Lines memorized half-comprehendingly in childhood resurface at countless moments later in life; poetry is how we stay emotionally connected to people who lived a thousand years ago. Then one day I noticed: the feelings I had been stepping into — friendship, love, the sorrow of parting — were almost all written by men. Even the "boudoir lament" (闺怨诗), a genre named after women, is mostly men speaking through an imagined woman. In story after story told from a male point of view, the women themselves are not present. Women need to write their own stories. So — how many women poets did premodern China actually have? What did they care about, what did they express, what made them happy, what did they worry over? I was curious about all of it. I decided to find them. They deserve to be seen.

[chinese-poetry](https://github.com/chinese-poetry/chinese-poetry) (52k+ stars) is the default data source for virtually every Chinese poetry project, with ~14,000 poets — and no gender field. Li Qingzhao and Zhu Shuzhen sit unmarked among them. Meanwhile the academic resources that could answer the question (CBDB, McGill's [Ming Qing Women's Writings](https://digital.library.mcgill.ca/mingqing/)) have no bridge to the corpora developers actually use. This dataset is that bridge.

## The numbers

Across 763,508 poems from pre-Qin through Qing:

- **Poets**: ~11,700 identifiable authors, of whom **977 are women (8.3%)**; with a few more identified in the Tang–Song-only corpus and 32 recovered from public-domain texts, the dataset holds **1,019 women**
- **Poems**: **11,779 attributed to women (1.5%)**
- **Attributed poems per author (in this dataset)**: women ≈ 11 poems, men ≈ 39 — a **~3.4× gap** (⚠️ratio of poems attributed to a person within this dataset, not of their total surviving output)

Per-era shares are in the dynasty chart below (Song's 1.0% is the all-time low). The narrower Tang–Song-only figure (0.35%) and the two-corpus layering method: [methodology](docs/methodology.md).

Three things these numbers say at once:

1. **Women are nearly absent from the record** — not because they didn't write (Ming-Qing China alone produced thousands of published women poets), but because of what was compiled and kept.
2. **The erasure operated twice.** Even the women who made it into the record were preserved at roughly a third of the per-capita volume of men.
3. **Both figures are lower bounds.** 261 poems are signed "X氏" — *the woman of family X*, no personal name recorded. We flag them rather than count them: we refuse to launder an act of erasure into a data point. See [methodology](docs/methodology.md).

![Women's share of poets by era](article/figs/en/fig2_dynasty.png)

![Themes in women's poems](article/figs/en/fig4_theme.png)

![Native places of women poets](article/figs/en/fig3_place.png)

## The data

| File | What it is |
|---|---|
| [`data/out/women_profiles.csv`](data/out/women_profiles.csv) / [`.json`](data/out/women_profiles.json) | **1,019 rows** — 987 corpus women + 32 supplement-recovered from public-domain texts (`supplement` column; no upstream poetry-corpus provenance — some retain CBDB IDs). Fields: canonical name, pinyin, dynasty, birth/death years, all recorded aliases (柳如是 has 29), social status, native place with coordinates, surviving-poem counts, MQWW cross-reference. Filter `supplement != 1` for corpus-only claims |
| [`data/out/women_poems.csv`](data/out/women_poems.csv) | **12,255 rows** of poems by resolved women authors (cross-corpus duplicates retained by design; 10,596 unique after dedup — corpora only, excludes supplement poems), with corpus signature ↔ canonical identity mapping |
| [`data/out/stats.json`](data/out/stats.json) | All headline numbers, machine-readable |
| `data/interim/author_match.csv` (generated) | Full audit table: every author string, its match route and bucket |

78% of the 987 corpus-matched women are independently confirmed by MQWW, the domain-scholar-curated database of Ming-Qing women's writings.

## Method in one paragraph

Author strings from two corpora ([chinese-poetry](https://github.com/chinese-poetry/chinese-poetry), Tang–Song; [Werneror/Poetry](https://github.com/Werneror/Poetry), aggregated, pre-Qin → Qing) are script-normalized (OpenCC), matched against CBDB canonical names, then against CBDB's 207k-row alias table (which resolves palace titles like 上官昭容, studio names, and taboo variants), disambiguated by era and gender-consensus rules, and bucketed with full audit trail — ~89% of poems end up gender-resolvable. Ten canonical women poets serve as a hand-verified anchor set. Full detail, bucket tables, validation, and the five reasons the numbers are lower bounds: [docs/methodology.md](docs/methodology.md).

## Reproduce

```bash
# 1. fetch inputs (not in git; ~1.5GB total) — see data/README.md
# 2. run
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_match.py         # matching pipeline → interim tables
.venv/bin/python scripts/build_release.py       # → women_poems.csv, stats.json
.venv/bin/python scripts/build_profiles.py      # → women_profiles (reads women_poems for dedup counts)
.venv/bin/python scripts/build_starmap_data.py  # → web/starmap_data.js
# figure scripts additionally assume macOS system fonts (Songti SC / Kaiti SC)
```

## Citation

Archived on Zenodo; each release gets a version DOI.

- **Cite this version**: Teeny Cao. (2026). *SheWrote 她写过: Women Poets of Premodern China* (v1.5.21) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.21740482
- **Cite all versions** (concept DOI): https://doi.org/10.5281/zenodo.21740481 — see [CITATION.cff](CITATION.cff) for machine-readable metadata.
- Academic citation does not replace the CC attribution required by [LICENSE](LICENSE); for non-academic reuse, attribute as *SheWrote (她写过), https://shewrote.teenycao.com*.

## License

> **Commercial use?** Start from SheWrote's original layer under `data/curated/` (CC BY 4.0) — but note that CBDB-sourced fields inside those tables (e.g. CBDB-derived years or aliases on rows with a non-empty `cbdb_id`) stay under CBDB's CC BY-NC-SA 4.0, as do the CBDB-derived columns of `women_poems.csv` (dynasty, person_id, name matching) and the biographical fields of non-supplement rows in `women_profiles.csv`. The poem texts themselves are public domain. Field-level detail: [license map](data/README.md#license-map).

- **Code** (`scripts/`): [MIT](LICENSE)
- **Poem texts**: the historical poems are believed to be in the public domain; digitized files redistributed from [chinese-poetry](https://github.com/chinese-poetry/chinese-poetry) and [Werneror/Poetry](https://github.com/Werneror/Poetry) (MIT).
- **CBDB-derived data** (author matching; biographical fields of non-supplement rows; CBDB-sourced fields wherever they appear): [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), per [CBDB](https://cbdb.hsites.harvard.edu/)'s license.
- **SheWrote original data** (the independently verified structured layer in `data/curated/`): [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) — any use including commercial is welcome, with attribution to *SheWrote (她写过)*, a license link, and an indication of changes.
- **SheWrote original prose** (README, `docs/`): [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/); contact us for commercial licensing. Reader-facing annotation prose (poem annotations, biographical sketches) is not part of the dataset — it appears only on the website, all rights reserved.

`women_profiles.csv` mixes components: the `supplement` column plus the [license map](data/README.md#license-map) tell you which license applies to each row and field. We claim no new rights over public-domain texts or unprotectable facts — see the scope-of-rights note in [LICENSE](LICENSE).

## Elsewhere

Short video pieces about women in this archive: [YouTube @teenycao](https://www.youtube.com/@teenycao) · [Bilibili](https://space.bilibili.com/3546845122922822). In Chinese; titles on YouTube are bilingual. Both channels also host other projects.

## Acknowledgements

Built on the work of the [CBDB project](https://cbdb.hsites.harvard.edu/) (Harvard), [Ming Qing Women's Writings](https://digital.library.mcgill.ca/mingqing/) (McGill, ed. Grace S. Fong), [chinese-poetry](https://github.com/chinese-poetry/chinese-poetry) contributors, and [Werneror/Poetry](https://github.com/Werneror/Poetry). Data engineering, fact-checking, and cross-review were assisted by Claude and Codex. Errors are ours; corrections welcome via issues. To contribute materials (scans, transcriptions, corrections), please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

*Part of a series on making erased women visible. 她写过 — she wrote, and the record can show it.*
