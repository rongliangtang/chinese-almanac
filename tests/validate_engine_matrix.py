#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json

import cnlunar
import sxtwl
from lunar_python import Solar


GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
SXTWL_JIEQI = [
    "冬至",
    "小寒",
    "大寒",
    "立春",
    "雨水",
    "惊蛰",
    "春分",
    "清明",
    "谷雨",
    "立夏",
    "小满",
    "芒种",
    "夏至",
    "小暑",
    "大暑",
    "立秋",
    "处暑",
    "白露",
    "秋分",
    "寒露",
    "霜降",
    "立冬",
    "小雪",
    "大雪",
]
HKO_NEW_MOON_EDGE_DATES = {"2057-09-28", "2089-09-04", "2097-08-07"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Cross-check local calendar engines over a date range."
    )
    parser.add_argument(
        "--start", default="1901-01-01", help="Inclusive Gregorian start date."
    )
    parser.add_argument(
        "--end", default="2100-12-31", help="Inclusive Gregorian end date."
    )
    return parser.parse_args()


def date_range(start: dt.date, end: dt.date):
    current = start
    while current <= end:
        yield current
        current += dt.timedelta(days=1)


def record(summary: dict, key: str, date: dt.date) -> None:
    entry = summary[key]
    entry["count"] += 1
    if len(entry["examples"]) < 20:
        entry["examples"].append(date.isoformat())


def contiguous_ranges(dates: list[dt.date]) -> list[dict[str, object]]:
    if not dates:
        return []
    ranges = []
    start = previous = dates[0]
    for date in dates[1:]:
        if date != previous + dt.timedelta(days=1):
            ranges.append(
                {
                    "start": start.isoformat(),
                    "end": previous.isoformat(),
                    "days": (previous - start).days + 1,
                }
            )
            start = date
        previous = date
    ranges.append(
        {
            "start": start.isoformat(),
            "end": previous.isoformat(),
            "days": (previous - start).days + 1,
        }
    )
    return ranges


def main() -> int:
    args = parse_args()
    start = dt.date.fromisoformat(args.start)
    end = dt.date.fromisoformat(args.end)
    if end < start:
        raise SystemExit("--end must not precede --start")

    keys = [
        "lunar_python_vs_sxtwl_lunar",
        "lunar_python_vs_sxtwl_day_ganzhi",
        "lunar_python_vs_sxtwl_solar_term",
        "cnlunar_vs_sxtwl_lunar",
        "cnlunar_vs_sxtwl_day_ganzhi",
        "cnlunar_vs_sxtwl_solar_term",
        "cnlunar_errors",
    ]
    summary = {key: {"count": 0, "examples": []} for key in keys}
    checked = 0
    lp_lunar_mismatch_dates = []

    for date in date_range(start, end):
        checked += 1
        solar = Solar.fromYmd(date.year, date.month, date.day)
        lunar = solar.getLunar()
        lp_month = lunar.getMonth()
        lp_lunar = (lunar.getYear(), abs(lp_month), lunar.getDay(), lp_month < 0)
        lp_day_ganzhi = lunar.getDayInGanZhi()
        lp_term = lunar.getJieQi() or None

        sx = sxtwl.fromSolar(date.year, date.month, date.day)
        sx_lunar = (
            sx.getLunarYear(),
            sx.getLunarMonth(),
            sx.getLunarDay(),
            bool(sx.isLunarLeap()),
        )
        sx_gz = sx.getDayGZ()
        sx_day_ganzhi = GAN[sx_gz.tg] + ZHI[sx_gz.dz]
        sx_term = SXTWL_JIEQI[sx.getJieQi()] if sx.hasJieQi() else None

        if lp_lunar != sx_lunar:
            record(summary, "lunar_python_vs_sxtwl_lunar", date)
            lp_lunar_mismatch_dates.append(date)
        if lp_day_ganzhi != sx_day_ganzhi:
            record(summary, "lunar_python_vs_sxtwl_day_ganzhi", date)
        if lp_term != sx_term:
            record(summary, "lunar_python_vs_sxtwl_solar_term", date)

        try:
            cn = cnlunar.Lunar(dt.datetime.combine(date, dt.time(12)), godType="8char")
        except Exception:
            record(summary, "cnlunar_errors", date)
            continue
        cn_lunar = (cn.lunarYear, cn.lunarMonth, cn.lunarDay, bool(cn.isLunarLeapMonth))
        cn_term = None if cn.todaySolarTerms == "无" else cn.todaySolarTerms
        if cn_lunar != sx_lunar:
            record(summary, "cnlunar_vs_sxtwl_lunar", date)
        if cn.day8Char != sx_day_ganzhi:
            record(summary, "cnlunar_vs_sxtwl_day_ganzhi", date)
        if cn_term != sx_term:
            record(summary, "cnlunar_vs_sxtwl_solar_term", date)

    unexpected = {}
    lp_lunar_ranges = contiguous_ranges(lp_lunar_mismatch_dates)
    summary["lunar_python_vs_sxtwl_lunar"]["ranges"] = lp_lunar_ranges
    invalid_ranges = [
        date_range
        for date_range in lp_lunar_ranges
        if date_range["start"] not in HKO_NEW_MOON_EDGE_DATES or date_range["days"] > 30
    ]
    if invalid_ranges:
        unexpected["lunar_python_vs_sxtwl_lunar"] = {
            "reason": "mismatch run does not begin on an HKO-noted new-moon edge or exceeds one lunar month",
            "ranges": invalid_ranges,
        }
    for key in [
        "lunar_python_vs_sxtwl_day_ganzhi",
        "lunar_python_vs_sxtwl_solar_term",
        "cnlunar_vs_sxtwl_lunar",
        "cnlunar_vs_sxtwl_day_ganzhi",
    ]:
        if summary[key]["count"]:
            unexpected[key] = "expected zero mismatches"

    output = {
        "range": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "days_checked": checked,
        },
        "mismatches": summary,
        "unexpected": unexpected,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 1 if unexpected else 0


if __name__ == "__main__":
    raise SystemExit(main())
