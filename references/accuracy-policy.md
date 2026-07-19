# Accuracy Policy

## Tested Candidates

This skill was designed after comparing these open-source candidates:

- `6tail/lunar-python`: local Python calendar engine using ShouXing-style astronomical calculations and almanac tables.
- `OPN48/cnlunar`: local Python library using 1901-2100 compressed lunar/solar-term tables, documented as based on Hong Kong Observatory conversion data plus Huangli rule tables.
- `cantian-ai/bazi-persona-skill`: Agent skill that calls `cantian-tymext`/`tyme4ts` for local Chinese calendar and BaZi calculations.
- `ShousenZHANG/chinese-fortune`: broad fortune-telling skill; its Huangli and BaZi scripts primarily wrap `lunar_python`.
- `clllb/luck-skill`: Huangli card skill that fetches Toolbox JSON generated from `cnlunar`, with 日录日历 as fallback.

## Observed Accuracy Boundaries

Current full-range regression validation compares `lunar_python`, `cnlunar`, and `sxtwl` on every Gregorian date from 1901-01-01 through 2100-12-31: 73,049 dates. Run `tests/validate_engine_matrix.py` to reproduce it.

Observed results:

- `lunar_python` matched `sxtwl` on all 73,049 solar-term-day labels and day Ganzhi values.
- `lunar_python` differed from `sxtwl`/`cnlunar` on 30 consecutive lunar-date labels from 2057-09-28 through 2057-10-27. This is the lunar-month-long consequence of the 2057-09-28 new-moon edge that HKO explicitly warns may differ by one day; the engines converge again at the following new moon.
- `cnlunar` matched `sxtwl` for every successful lunar-date and day-Ganzhi query, but had 12 solar-term-label mismatches across six early/late-20th-century term boundaries and raised `IndexError` on all 326 dates from 2100-02-09 onward.
- Around exact solar-term timestamps from 2020-2030, `cnlunar` frequently switched month pillars at the civil date rather than exact term time. Use `lunar_python` or `tyme4ts` exact BaZi for birth charts.
- `lunar_python`/`tyme4ts` and `cnlunar` can directly contradict each other on Yi/Ji. Example: 2024-02-10 has `嫁娶` as Yi in `lunar_python`/`tyme4ts` but Ji in `cnlunar`.

## HKO Edge Warnings

Hong Kong Observatory states that when future new moons or solar terms are close to midnight, conversion-table dates may differ by one day. Dates called out by HKO include:

- New moons: 2057-09-28, 2089-09-04, 2097-08-07.
- Solar terms: 2021 winter solstice, 2051 spring equinox, 2083 Li Chun, 2084 spring equinox.

When answering near these dates, include the exact source basis and avoid presenting a single unquestioned result.

## Recommended Engine Selection

Use this order:

1. Exact BaZi / 四柱: `lunar_python.getEightChar()` or `tyme4ts`, with the user's local time and timezone context.
2. Public lunar calendar date: cross-check `sxtwl` and `cnlunar`; prefer their agreement over `lunar_python` when the date is an HKO-noted new-moon edge.
3. Solar terms: use exact timestamps from `lunar_python`; use `sxtwl`/`cnlunar` only for date-level cross-checks.
4. Yi/Ji / Huangli: output both the 6tail common almanac-table view and the `cnlunar`/协纪-style view if they disagree; for rule explanation, treat `cnlunar`/协纪-style as the preferred authority-backed reference because it is explicitly tied to 《钦定协纪辨方书》. Do not collapse disagreements into a fake consensus.
5. Online data: in `--online-mode auto` or `required`, fetch HKO lunar API and Toolbox JSON only when the requested date is in their advertised coverage. Machine-compare successful online results with the selected local lunar date and day Ganzhi. Add `--include-public-pages` only when public-web corroboration is requested or useful. Label remote results with their URL/source. Missing HKO/Toolbox coverage is a warning in `required` mode, not a direct failure.

## Output Layers

For fields with strict or convention-strict accuracy, always provide the source position:

| Field | Accuracy type | Position to provide |
| --- | --- | --- |
| 公历输入 | strict | user input plus `scripts/query_calendar.py:parse_datetime` |
| 农历日期/闰月 | strict within source coverage, ambiguous on HKO edge dates | HKO API URL when available; `sxtwl.fromSolar`; `cnlunar.Lunar`; `lunar_python.Solar.fromYmdHms(...).getLunar()` |
| 节气日 | strict date-level | `sxtwl.fromSolar(...).hasJieQi()/getJieQi()` and `lunar_python.getJieQi()` |
| 节气精确时刻 | convention-strict astronomical calculation | `lunar_python.getPrevJieQi()/getNextJieQi()` |
| 日干支 | strict under civil-day convention | `sxtwl.getDayGZ()` and `lunar_python.getDayInGanZhi()` |
| 八字/四柱 | convention-strict; requires local time and sect convention | `lunar_python.getEightChar()` or `tyme4ts` equivalent |

For fields without a single strict answer, provide multiple aspects:

| Field | Required aspects |
| --- | --- |
| 宜忌 | 6tail 通用老黄历表口径; `cnlunar`/协纪-style view; Toolbox online JSON if fetched; public Huangli pages if fetched; same/agreed items; conflict list; source-specific items |
| 黄道黑道/值神 | source-system label and whether it conflicts with Yi/Ji |
| 彭祖百忌 | source text plus modern interpretation, clearly marked as interpretation |
| 方位/财神/喜神 | local library view; dedicated online page if fetched; note discrepancies |
| Practical advice | symbolic/cultural note plus practical risk framing; never present as deterministic instruction |

HKO Open Data API position for lunar lookup. Its documentation currently accepts dates from 2023-01-01 through the end of the current year plus two; this is narrower than HKO's separate 1901-2100 conversion tables:

```text
https://data.weather.gov.hk/weatherAPI/opendata/lunardate.php?date=YYYY-MM-DD
```

Toolbox Huangli JSON position when using `luck-skill` style online cnlunar data:

```text
https://toolguide.top/huangli/data/YYYY-MM.json
```

The script stores fetched online data under `sources.online` and mirrors it into:

- `output_layers.strictly_verifiable.lunar_date.position.hko_online_result`
- `output_layers.interpretive_multi_view.yiji.source_policy`
- `output_layers.interpretive_multi_view.yiji.reasoning_sources`
- `output_layers.interpretive_multi_view.yiji.views.online_toolbox_cnlunar_generated`
- `output_layers.interpretive_multi_view.yiji.views.online_public_huangli_pages`
- `output_layers.interpretive_multi_view.yiji.comparison.same`
- `output_layers.interpretive_multi_view.yiji.comparison.conflicts`

It also records machine checks under `analysis.comparisons`, including `selected_lunar_vs_hko_lunar_date`, `selected_lunar_year_vs_hko_ganzhi_year`, `selected_lunar_vs_toolbox_lunar_date`, and `local_consensus_vs_toolbox_day_ganzhi` when the corresponding data is available. Do not call an online result corroborating if its comparison is false or absent because parsing failed.

Use `--online-mode never` when deterministic offline output is required. Use `--online-mode required` when the user explicitly wants online attempts included in the output; unavailable online sources are reported in `analysis.warnings` and `sources.online`, but local calendar output continues.

## Yi/Ji Reasoning Sources

Every Yi/Ji answer must include reasoning sources for each口径:

- 6tail 通用老黄历表口径 (`lunar_python`):
  - Rule source type: encoded old-almanac lookup tables.
  - Source level: implementation reference only; do not mark it as authoritative unless a concrete upstream classical basis is found.
  - Code position: `lunar_python.Lunar.getDayYi()`, `lunar_python.Lunar.getDayJi()`, `lunar_python.util.LunarUtil.__DAY_YI_JI`, `LunarUtil.getDayYi()`, `LunarUtil.getDayJi()`.
  - Related source: `https://github.com/6tail/lunar-python` and `https://github.com/6tail/lunar-python/blob/master/lunar_python/util/LunarUtil.py`.
  - Authority note: stable, common, reproducible open-source lookup-table output; useful as a widely seen almanac-display view.
  - Caveat: the library returns a common almanac table result but does not expose a per-item classical-text derivation for every Yi/Ji item.
- `cnlunar` / 协纪-style:
  - Rule source type: structured translation of classical ShenSha/YiJi rules.
  - Source level: classical authority-backed implementation.
  - Text source: 《钦定协纪辨方书》, especially 卷九至卷十一 and 宜忌等第表 logic.
  - Authoritative reference: 《钦定协纪辨方书》, 清乾隆年间奉敕编成，收入《钦定四库全书》；use `https://ctext.org/wiki.pl?if=gb&remap=gb&res=595276` as overview, `https://zh.wikisource.org/wiki/欽定協紀辨方書_(四庫全書本)/卷10` for 宜忌, and `https://zh.wikisource.org/wiki/欽定協紀辨方書_(四庫全書本)/卷11` for 用事.
  - Version/source clue: Google Books metadata for a 1741 scan: `https://books.google.com/books?id=OhKmveGMNzoC`.
  - Code position: `cnlunar.lunar.Lunar.get_AngelDemon()`, `getTodayThingLevel()`, `goodThing`, `badThing`, and README sections describing the 《钦定协纪辨方书》 basis.
  - Caveat: `cnlunar` itself notes the classical material is not completely translated and some traditional-cultural interpretation may be imperfect.
- Online public Huangli pages:
  - Rule source type: external site's published almanac output.
  - Source level: public web reference only, unless the page explicitly names and exposes an authoritative source basis.
  - Position: concrete page URL and fields scraped/read, for example `https://www.wannianli123.com/YYYY-MM-DD.html` and `https://www.yunmeiming.com/huangli/YYYY-MM-DD.html`.
  - Fetch policy: opt in with `--include-public-pages`; do not mass-download or cache large page sets.
  - Caveat: most public sites do not disclose full rule derivations.
- Toolbox online JSON:
  - Rule source type: hosted Huangli JSON generated from `cnlunar`.
  - Source level: derived online reference.
  - Position: `https://toolguide.top/huangli/data/YYYY-MM.json`, day record `days[YYYY-MM-DD]`.
  - Caveat: this is an online mirror/reference of the `cnlunar` rule family, not an independent classical authority.

When one action appears in Yi under one source and Ji under another, explain the conflict as a source-system disagreement. Example wording: "`嫁娶` is Yi under the 6tail 通用老黄历表口径, but Ji under the cnlunar/《钦定协纪辨方书》等第表 implementation; therefore the answer should be multi-view rather than a single ruling."

In user-facing Yi/Ji answers, order the multi-view section as:

1. Same/agreed Yi items across all available sources, then same/agreed Ji items.
2. Pairwise same items when all-source consensus is empty but two sources agree.
3. Direct conflicts where one source marks an action Yi and another marks it Ji.
4. Source-specific items that are not directly contradicted, only if relevant to the user's question.
