---
name: chinese-almanac
description: Local Chinese almanac and perpetual calendar workflow. Use when an AI agent needs to query or explain 公历/农历 conversion, lunar dates, leap months, solar terms/二十四节气, BaZi/八字/四柱, Ganzhi/干支, Chinese almanac 宜忌, 彭祖百忌, 吉凶方位, or to compare calendar/almanac sources for accuracy.
---

# Chinese Almanac

Use deterministic local engines before reasoning in text. Do not hand-calculate lunar dates, solar terms, or BaZi pillars.

## Quick Start

Run the bundled script for concrete date queries:

```bash
python /absolute/path/to/chinese-almanac/scripts/query_calendar.py --date 2026-07-18 --time 12:00
```

Resolve the script path relative to this `SKILL.md`; do not assume the current working directory is the skill directory.

The script defaults to `--online-mode auto`: it checks the documented HKO API and rolling Toolbox coverage, fetches available references with short timeouts, machine-compares them with the local result, and falls back to local engines if network or coverage fails. Use `--online-mode never` for fully offline work. Use `--online-mode required` when the user explicitly wants online attempts recorded; missing HKO/Toolbox coverage is reported as a warning instead of causing a direct failure.

Use `--include-public-pages` only when the user asks for broader public-web Huangli corroboration. Public webpages are ordinary web references, not authoritative data APIs, so they are opt-in for open-source compliance and reliability.

For a birth chart or BaZi question, require a concrete date, time, and timezone/context. If the user omits time, state that the hour pillar and some boundary cases are not reliable; query noon only for date-level context.

If imports fail, install dependencies in an isolated environment:

```bash
python -m pip install -r /absolute/path/to/chinese-almanac/scripts/requirements.txt
```

## Source Policy

Read `references/accuracy-policy.md` before making accuracy claims, resolving source disagreements, or answering dates near 2057-09-28, 2089-09-04, 2097-08-07, 2021 winter solstice, 2051 spring equinox, 2083 Li Chun, or 2084 spring equinox.

Default source choices:

- Use `lunar_python`/6tail for exact BaZi pillars because its `EightChar` path is time-aware around solar-term boundaries.
- For `lunar_python` Yi/Ji, label the source as **6tail 通用老黄历表口径**: a stable, common open-source lookup-table result, not a per-item classical-text derivation.
- For Yi/Ji source authority, prefer the `cnlunar`/协纪-style view when explaining the rule basis because it is explicitly tied to 《钦定协纪辨方书》. Still state that the output is a programmatic implementation of the text, not the text itself.
- Cross-check lunar date, day Ganzhi, and solar-term day with `sxtwl` when available.
- Use `cnlunar` as an HKO-table-compatible cross-check for 1901-2100, but avoid relying on it after 2100-02-08 because it can raise range errors.
- When online access is available, include HKO lunar data within the API's documented range (2023-01-01 through the end of the current year plus two) and Toolbox Huangli JSON within its advertised rolling coverage. Require `analysis.comparisons` to show the machine comparison before describing an online source as corroborating the local result. Add `--include-public-pages` for 1-2 public Huangli pages as extra web corroboration when requested or useful.
- Treat 宜忌 as source-system dependent. Prefer showing the source label, reasoning source, online reference status, and discrepancies instead of claiming one universal answer.

## Answering

Use a two-layer answer:

1. **Strictly verifiable layer**: for 公历、农历日期、闰月、节气日期/时刻、日干支, and exact BaZi under a stated convention, give the concrete source position. A position can be an API URL, a local library function, a bundled script field path, or a source file/function path.
2. **Multi-view layer**: for 宜忌、黄道黑道、吉凶方位、彭祖百忌, and action advice, give multiple viewpoints when sources differ. Include both same/agreed items and conflict items. Do not collapse conflicting almanac systems into one answer.

When sources agree, answer directly with the date, lunar date, solar term context, BaZi pillars, and relevant Yi/Ji fields, while still naming the source position for strict fields.

When sources disagree:

- Say which fields differ.
- For lunar-date disagreements in the HKO-noted future edge cases, cite the ambiguity and use the cross-checked HKO/sxtwl/cnlunar date for public-calendar output.
- For BaZi disagreements near a solar term, use the exact-time BaZi result and include the term timestamp.
- For 宜忌 conflicts, present both systems briefly. For each system include `source_reference_level`, source position, and whether the source is authoritative, implementation-only, derived online, or public web corroboration. Include online reference data when fetched, and avoid a strong auspicious/inauspicious conclusion.
- For 宜忌 multi-view output, list shared Yi/Ji consensus before conflicts. Use `output_layers.interpretive_multi_view.yiji.comparison.same` and `.conflicts` from the script.

Always keep cultural/entertainment framing for fortune, auspiciousness, and Yi/Ji advice. Do not present almanac output as medical, legal, financial, or safety-critical guidance.
