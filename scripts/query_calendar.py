#!/usr/bin/env python3
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import html
import importlib
import json
import math
import re
import sys
import urllib.error
import urllib.request
from typing import Any


GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
ZODIAC = ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"]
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
HKO_API_START_DATE = dt.date(2023, 1, 1)
MAX_HTTP_RESPONSE_BYTES = 5 * 1024 * 1024
HKO_SOLAR_TERM_EDGE_NOTES = {
    "2021": "HKO notes a possible one-day discrepancy for the 2021 winter solstice.",
    "2051": "HKO notes a possible one-day discrepancy for the 2051 spring equinox.",
    "2083": "HKO notes a possible one-day discrepancy for 2083 Li Chun.",
    "2084": "HKO notes a possible one-day discrepancy for the 2084 spring equinox.",
}

PUBLIC_HUANGLI_PAGES = (
    {
        "name": "wannianli123",
        "title": "万年历123黄历页",
        "url_template": "https://www.wannianli123.com/{date}.html",
    },
    {
        "name": "yunmeiming",
        "title": "云美名老黄历页",
        "url_template": "https://www.yunmeiming.com/huangli/{date}.html",
    },
)

QINDING_XIEJI_REFERENCES = [
    {
        "title": "《钦定协纪辨方书》总目/说明，中国哲学书电子化计划",
        "position": "https://ctext.org/wiki.pl?if=gb&remap=gb&res=595276",
        "note": "该页说明此书为清乾隆年间奉敕编成，收入《钦定四库全书》；ctext OCR 文本需结合影印核对。",
    },
    {
        "title": "《钦定协纪辨方书》卷十：宜忌，维基文库《四库全书》本",
        "position": "https://zh.wikisource.org/wiki/%E6%AC%BD%E5%AE%9A%E5%8D%94%E7%B4%80%E8%BE%A8%E6%96%B9%E6%9B%B8_%28%E5%9B%9B%E5%BA%AB%E5%85%A8%E6%9B%B8%E6%9C%AC%29/%E5%8D%B710",
        "note": "便于逐条查看神煞所宜/所忌规则；转录文本本身不是官方校勘本。",
    },
    {
        "title": "《钦定协纪辨方书》卷十一：用事，维基文库《四库全书》本",
        "position": "https://zh.wikisource.org/wiki/%E6%AC%BD%E5%AE%9A%E5%8D%94%E7%B4%80%E8%BE%A8%E6%96%B9%E6%9B%B8_%28%E5%9B%9B%E5%BA%AB%E5%85%A8%E6%9B%B8%E6%9C%AC%29/%E5%8D%B711",
        "note": "列出用事项目并按事给出宜/忌条件，是解释具体活动冲突时的主要参考。",
    },
    {
        "title": "Google Books：欽定協紀辨方書 36卷，1741 年刊本元数据",
        "position": "https://books.google.com/books?id=OhKmveGMNzoC",
        "note": "可作为古籍版本/馆藏来源线索；具体页内容仍需按可访问扫描或影印本核验。",
    },
]

LOCAL_SCRIPT = "scripts/query_calendar.py"


def import_optional(name: str):
    try:
        return importlib.import_module(name), None
    except Exception as exc:  # pragma: no cover - diagnostic path
        return None, f"{type(exc).__name__}: {exc}"


def safe_call(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def safe_method(obj: Any, name: str, default=None):
    fn = getattr(obj, name, None)
    if not callable(fn):
        return default
    return safe_call(fn, default)


def solar_to_iso(solar: Any) -> str | None:
    if solar is None:
        return None
    if hasattr(solar, "toYmdHms"):
        return solar.toYmdHms()
    return str(solar)


def jieqi_to_dict(jieqi: Any) -> dict[str, Any] | None:
    if jieqi is None:
        return None
    return {
        "name": safe_method(jieqi, "getName"),
        "solar_time": solar_to_iso(safe_method(jieqi, "getSolar")),
    }


def zodiac_for_lunar_year(year: int) -> str:
    return ZODIAC[(year - 4) % 12]


def ganzhi_for_year(year: int) -> str:
    return GAN[(year - 4) % 10] + ZHI[(year - 4) % 12]


def positive_finite_float(value: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a positive finite number") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive finite number")
    return parsed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Query Chinese lunar calendar, solar terms, BaZi, and Huangli."
    )
    parser.add_argument("--date", required=True, help="Gregorian date, YYYY-MM-DD.")
    parser.add_argument(
        "--time", default="12:00", help="Local time, HH:MM or HH:MM:SS. Default: 12:00."
    )
    parser.add_argument(
        "--online-mode",
        choices=("auto", "never", "required"),
        default="auto",
        help="Fetch online reference data when possible; required records missing coverage as warnings. Default: auto.",
    )
    parser.add_argument(
        "--online-timeout",
        type=positive_finite_float,
        default=4.0,
        help="Positive finite HTTP timeout seconds per request. Default: 4.",
    )
    parser.add_argument(
        "--include-public-pages",
        action="store_true",
        help="Also fetch public Huangli webpages as corroborating references. Default: off.",
    )
    parser.add_argument(
        "--no-cnlunar", action="store_true", help="Skip cnlunar comparison."
    )
    parser.add_argument(
        "--no-sxtwl", action="store_true", help="Skip sxtwl comparison."
    )
    return parser.parse_args()


def parse_datetime(date_text: str, time_text: str) -> dt.datetime:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_text):
        raise SystemExit(f"Invalid --date {date_text!r}; expected YYYY-MM-DD")
    try:
        date = dt.date.fromisoformat(date_text)
    except ValueError as exc:
        raise SystemExit(f"Invalid --date {date_text!r}; expected YYYY-MM-DD") from exc

    if not re.fullmatch(r"\d{2}:\d{2}(?::\d{2})?", time_text):
        raise SystemExit(f"Invalid --time {time_text!r}; expected HH:MM or HH:MM:SS")
    parts = time_text.split(":")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
        second = int(parts[2]) if len(parts) == 3 else 0
        time = dt.time(hour, minute, second)
    except ValueError as exc:
        raise SystemExit(
            f"Invalid --time {time_text!r}; expected valid local time"
        ) from exc
    return dt.datetime.combine(date, time)


def lunar_python_result(when: dt.datetime) -> tuple[dict[str, Any] | None, str | None]:
    module, error = import_optional("lunar_python")
    if error:
        return None, error
    try:
        solar_cls = module.Solar
        solar = solar_cls.fromYmdHms(
            when.year, when.month, when.day, when.hour, when.minute, when.second
        )
        lunar = solar.getLunar()
        month = lunar.getMonth()
        eight = lunar.getEightChar()
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    return {
        "engine": "6tail/lunar-python",
        "almanac_rule_family": "6tail 通用老黄历表口径",
        "lunar_date": {
            "year": lunar.getYear(),
            "month": abs(month),
            "day": lunar.getDay(),
            "is_leap_month": month < 0,
            "text": lunar.toString(),
            "year_text": lunar.getYearInChinese(),
            "month_text": lunar.getMonthInChinese(),
            "day_text": lunar.getDayInChinese(),
            "zodiac": lunar.getYearShengXiao(),
        },
        "ganzhi": {
            "calendar_year": lunar.getYearInGanZhi(),
            "year_by_lichun": safe_method(lunar, "getYearInGanZhiByLiChun"),
            "year_exact": safe_method(lunar, "getYearInGanZhiExact"),
            "month_calendar": lunar.getMonthInGanZhi(),
            "month_exact": safe_method(lunar, "getMonthInGanZhiExact"),
            "day": lunar.getDayInGanZhi(),
            "day_exact": safe_method(lunar, "getDayInGanZhiExact"),
            "time": lunar.getTimeInGanZhi(),
        },
        "bazi_exact": {
            "year": eight.getYear(),
            "month": eight.getMonth(),
            "day": eight.getDay(),
            "time": eight.getTime(),
            "text": " ".join(
                [eight.getYear(), eight.getMonth(), eight.getDay(), eight.getTime()]
            ),
        },
        "jieqi": {
            "date_label": lunar.getJieQi() or None,
            "prev": jieqi_to_dict(safe_method(lunar, "getPrevJieQi")),
            "next": jieqi_to_dict(safe_method(lunar, "getNextJieQi")),
        },
        "almanac": {
            "yi": safe_method(lunar, "getDayYi", []),
            "ji": safe_method(lunar, "getDayJi", []),
            "pengzu": [
                safe_method(lunar, "getPengZuGan"),
                safe_method(lunar, "getPengZuZhi"),
            ],
            "directions": {
                "喜神": safe_method(lunar, "getDayPositionXi"),
                "财神": safe_method(lunar, "getDayPositionCai"),
                "福神": safe_method(lunar, "getDayPositionFu"),
                "阳贵神": safe_method(lunar, "getDayPositionYangGui"),
                "阴贵神": safe_method(lunar, "getDayPositionYinGui"),
            },
            "chong_sha": {
                "chong": safe_method(lunar, "getDayChongDesc"),
                "sha": safe_method(lunar, "getDaySha"),
            },
            "twelve_officer": safe_method(lunar, "getZhiXing"),
            "xiu_28": safe_method(lunar, "getXiu"),
        },
    }, None


def cnlunar_result(when: dt.datetime) -> tuple[dict[str, Any] | None, str | None]:
    module, error = import_optional("cnlunar")
    if error:
        return None, error
    try:
        lunar = module.Lunar(when, godType="8char", year8Char="beginningOfSpring")
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    return {
        "engine": "OPN48/cnlunar",
        "almanac_rule_family": "cnlunar/《钦定协纪辨方书》风格规则口径",
        "lunar_date": {
            "year": lunar.lunarYear,
            "month": lunar.lunarMonth,
            "day": lunar.lunarDay,
            "is_leap_month": bool(lunar.isLunarLeapMonth),
            "text": f"{lunar.lunarYearCn}年{lunar.lunarMonthCn}{lunar.lunarDayCn}",
            "zodiac": zodiac_for_lunar_year(lunar.lunarYear),
            "zodiac_by_lichun_date": lunar.chineseYearZodiac,
        },
        "ganzhi": {
            "year_by_lichun_date": lunar.year8Char,
            "month_by_term_date": lunar.month8Char,
            "day": lunar.day8Char,
            "time": lunar.twohour8Char,
        },
        "jieqi": {
            "date_label": None
            if lunar.todaySolarTerms == "无"
            else lunar.todaySolarTerms,
            "next": {
                "name": lunar.nextSolarTerm,
                "date": f"{lunar.nextSolarTermYear:04d}-{lunar.nextSolarTermDate[0]:02d}-{lunar.nextSolarTermDate[1]:02d}",
            },
        },
        "almanac": {
            "yi": lunar.goodThing,
            "ji": lunar.badThing,
            "pengzu": getattr(lunar, "pengTaboo", None),
            "day_officer": getattr(lunar, "today12DayOfficer", None),
            "xiu_28": getattr(lunar, "today28Star", None),
            "thing_level": getattr(lunar, "todayLevelName", None),
            "thing_level_rule": getattr(lunar, "thingLevelName", None),
        },
    }, None


def sxtwl_result(when: dt.datetime) -> tuple[dict[str, Any] | None, str | None]:
    module, error = import_optional("sxtwl")
    if error:
        return None, error
    try:
        day = module.fromSolar(when.year, when.month, when.day)
        term = SXTWL_JIEQI[day.getJieQi()] if day.hasJieQi() else None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"
    return {
        "engine": "sxtwl",
        "lunar_date": {
            "year": day.getLunarYear(),
            "month": day.getLunarMonth(),
            "day": day.getLunarDay(),
            "is_leap_month": bool(day.isLunarLeap()),
        },
        "ganzhi": {
            "year": GAN[day.getYearGZ().tg] + ZHI[day.getYearGZ().dz],
            "month": GAN[day.getMonthGZ().tg] + ZHI[day.getMonthGZ().dz],
            "day": GAN[day.getDayGZ().tg] + ZHI[day.getDayGZ().dz],
        },
        "jieqi": {"date_label": term},
    }, None


def fetch_json(url: str, timeout: float) -> tuple[dict[str, Any] | None, str | None]:
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "chinese-almanac-skill/1.0"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            charset = resp.headers.get_content_charset() or "utf-8"
            payload = resp.read(MAX_HTTP_RESPONSE_BYTES + 1)
            if len(payload) > MAX_HTTP_RESPONSE_BYTES:
                raise ValueError(f"response exceeds {MAX_HTTP_RESPONSE_BYTES} bytes")
            body = payload.decode(charset, errors="replace")
        return json.loads(body), None
    except (
        urllib.error.URLError,
        TimeoutError,
        json.JSONDecodeError,
        OSError,
        ValueError,
    ) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def fetch_text(url: str, timeout: float) -> tuple[str | None, str | None]:
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0 chinese-almanac-skill/1.0"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            charset = resp.headers.get_content_charset() or "utf-8"
            payload = resp.read(MAX_HTTP_RESPONSE_BYTES + 1)
            if len(payload) > MAX_HTTP_RESPONSE_BYTES:
                raise ValueError(f"response exceeds {MAX_HTTP_RESPONSE_BYTES} bytes")
            return payload.decode(charset, errors="replace"), None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def clean_html_text(fragment: str) -> str:
    fragment = re.sub(r"(?is)<(script|style).*?</\1>", " ", fragment)
    fragment = re.sub(r"(?is)<br\s*/?>", "\n", fragment)
    fragment = re.sub(r"(?is)</(?:p|div|td|tr|span)>", "\n", fragment)
    fragment = re.sub(r"(?is)<[^>]+>", " ", fragment)
    text = html.unescape(fragment)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s+", "\n", text)
    return text.strip()


def split_activities(text: str | None) -> list[str]:
    if not text:
        return []
    text = clean_html_text(text)
    text = re.sub(r"^(?:宜|忌|时宜|时忌)\s*[:：]\s*", "", text)
    text = re.sub(r"\s*(?:宜|忌)\s*[:：].*$", "", text)
    parts = re.split(r"[、,，;；\s]+", text)
    cleaned = []
    for part in parts:
        item = part.strip(" ：:。.；;,.")
        if item and item != "无":
            cleaned.append(item)
    return cleaned


def extract_span_texts(fragment: str) -> list[str]:
    spans = re.findall(r"(?is)<span[^>]*>(.*?)</span>", fragment)
    if spans:
        return [text for text in (clean_html_text(span) for span in spans) if text]
    return split_activities(fragment)


def extract_table_row_span_texts(page_html: str, label: str) -> list[str]:
    match = re.search(
        rf'(?is)<td[^>]*class=["\']th["\'][^>]*>\s*{re.escape(label)}\s*</td>\s*<td[^>]*>(.*?)</td>',
        page_html,
    )
    if not match:
        return []
    return extract_span_texts(match.group(1))


def parse_wannianli123(page_html: str) -> tuple[dict[str, Any] | None, str | None]:
    match = re.search(
        r'(?is)<div[^>]*class=["\']yiji["\'][^>]*>(.*?)<div[^>]*class=["\']items["\']',
        page_html,
    )
    yi: list[str] = []
    ji: list[str] = []
    if match:
        fields = re.findall(
            r'(?is)<div[^>]*class=["\']field["\'][^>]*>.*?<div[^>]*class=["\']field-value["\'][^>]*>(.*?)</div>\s*</div>',
            match.group(1),
        )
        if len(fields) >= 2:
            yi = extract_span_texts(fields[0])
            ji = extract_span_texts(fields[1])

    if not yi or not ji:
        text = clean_html_text(page_html)
        yi_match = re.search(
            r"\d{4}年\d{1,2}月\d{1,2}日宜(.+?)(?:，宜[:：]|。|\n)", text
        )
        ji_match = re.search(
            r"\d{4}年\d{1,2}月\d{1,2}日忌(.+?)(?:，忌[:：]|。|\n)", text
        )
        yi = yi or split_activities(yi_match.group(1) if yi_match else None)
        ji = ji or split_activities(ji_match.group(1) if ji_match else None)

    if not yi and not ji:
        return None, "could not parse Yi/Ji fields from page"

    return {
        "field_names": ["宜", "忌", "彭祖百忌", "吉神宜趋", "凶煞宜忌", "冲煞"],
        "almanac": {"yi": yi, "ji": ji},
        "extra_fields": {
            "pengzu": extract_table_row_span_texts(page_html, "彭祖百忌"),
            "auspicious_gods": extract_table_row_span_texts(page_html, "吉神宜趋"),
            "inauspicious_gods": extract_table_row_span_texts(page_html, "凶煞宜忌"),
            "chong_sha": extract_table_row_span_texts(page_html, "冲煞"),
        },
    }, None


def extract_labeled_paragraph(page_html: str, label: str) -> str | None:
    match = re.search(
        rf"(?is)<p[^>]*>\s*<b[^>]*>\s*{re.escape(label)}\s*[:：]\s*</b>(.*?)</p>",
        page_html,
    )
    if not match:
        return None
    return clean_html_text(match.group(1))


def parse_yunmeiming(page_html: str) -> tuple[dict[str, Any] | None, str | None]:
    yi = split_activities(extract_labeled_paragraph(page_html, "宜"))
    ji = split_activities(extract_labeled_paragraph(page_html, "忌"))
    if not yi and not ji:
        return None, "could not parse Yi/Ji fields from page"
    return {
        "field_names": [
            "宜",
            "忌",
            "财神",
            "福神",
            "喜神",
            "贵神",
            "吉神宜趋",
            "凶煞宜忌",
            "彭祖百忌",
            "日冲",
            "日煞",
        ],
        "almanac": {"yi": yi, "ji": ji},
        "extra_fields": {
            "directions_text": extract_labeled_paragraph(page_html, "财神"),
            "noble_gods_text": extract_labeled_paragraph(page_html, "贵神"),
            "auspicious_gods_text": extract_labeled_paragraph(page_html, "吉神宜趋"),
            "inauspicious_gods_text": extract_labeled_paragraph(page_html, "凶煞宜忌"),
            "pengzu_text": extract_labeled_paragraph(page_html, "彭祖百忌"),
            "day_clash_text": extract_labeled_paragraph(page_html, "日冲"),
        },
    }, None


def parse_public_huangli_page(
    page_name: str, page_html: str
) -> tuple[dict[str, Any] | None, str | None]:
    if page_name == "wannianli123":
        return parse_wannianli123(page_html)
    if page_name == "yunmeiming":
        return parse_yunmeiming(page_html)
    return None, f"unsupported public Huangli parser: {page_name}"


def public_huangli_results(
    iso_date: str, timeout: float
) -> tuple[list[dict[str, Any]], list[str]]:
    def fetch_page(page: dict[str, str]) -> tuple[dict[str, Any], str | None]:
        url = page["url_template"].format(date=iso_date)
        page_text, fetch_error = fetch_text(url, timeout)
        if not page_text:
            result = {
                "name": page["name"],
                "title": page["title"],
                "status": "error",
                "position": url,
                "error": fetch_error or "empty response",
            }
            return result, f"{page['title']} unavailable: {result['error']}"

        parsed, parse_error = parse_public_huangli_page(page["name"], page_text)
        if not parsed:
            result = {
                "name": page["name"],
                "title": page["title"],
                "status": "error",
                "position": url,
                "error": parse_error or "unrecognized page format",
            }
            return result, f"{page['title']} parse failed: {result['error']}"

        return {
            "name": page["name"],
            "title": page["title"],
            "status": "ok",
            "position": url,
            "rule_family": "公共黄历网页发布口径，作为联网旁证，不视为单一权威",
            **parsed,
        }, None

    with concurrent.futures.ThreadPoolExecutor(
        max_workers=len(PUBLIC_HUANGLI_PAGES)
    ) as executor:
        fetched = list(executor.map(fetch_page, PUBLIC_HUANGLI_PAGES))
    results = [result for result, _ in fetched]
    warnings = [warning for _, warning in fetched if warning]
    return results, warnings


def online_sources_result(
    when: dt.datetime,
    mode: str,
    timeout: float,
    include_public_pages: bool,
) -> tuple[dict[str, Any], list[str]]:
    if mode == "never":
        return {
            "mode": mode,
            "hko_lunar": {"status": "skipped"},
            "toolbox_huangli": {"status": "skipped"},
            "public_huangli_pages": [{"status": "skipped"}],
        }, []

    warnings = []
    iso_date = when.date().isoformat()
    month_key = f"{when.year:04d}-{when.month:02d}"
    hko_url = (
        f"https://data.weather.gov.hk/weatherAPI/opendata/lunardate.php?date={iso_date}"
    )
    toolbox_url = f"https://toolguide.top/huangli/data/{month_key}.json"
    latest_url = "https://toolguide.top/huangli/data/latest.json"

    today = dt.date.today()
    hko_end_date = dt.date(today.year + 2, 12, 31)
    hko_in_coverage = HKO_API_START_DATE <= when.date() <= hko_end_date

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        hko_future = (
            executor.submit(fetch_json, hko_url, timeout) if hko_in_coverage else None
        )
        latest_future = executor.submit(fetch_json, latest_url, timeout)
        month_future = executor.submit(fetch_json, toolbox_url, timeout)
        hko_json, hko_error = hko_future.result() if hko_future else (None, None)
        latest_json, latest_error = latest_future.result()
        month_json, month_error = month_future.result()

    if not hko_in_coverage:
        hko = {
            "status": "not_in_coverage",
            "position": hko_url,
            "coverage": f"{HKO_API_START_DATE.isoformat()} through {hko_end_date.isoformat()}",
        }
    elif hko_json and "LunarDate" in hko_json:
        hko = {
            "status": "ok",
            "position": hko_url,
            "coverage": f"{HKO_API_START_DATE.isoformat()} through {hko_end_date.isoformat()}",
            "data": hko_json,
        }
    else:
        hko = {
            "status": "error",
            "position": hko_url,
            "error": hko_error or f"unexpected response: {hko_json}",
        }
        warnings.append(f"HKO lunar API unavailable: {hko['error']}")

    toolbox: dict[str, Any]
    if (
        month_json
        and isinstance(month_json.get("days"), dict)
        and iso_date in month_json["days"]
    ):
        day = month_json["days"][iso_date]
        toolbox = {
            "status": "ok",
            "position": toolbox_url,
            "latest_position": latest_url,
            "latest": latest_json if latest_json else {"error": latest_error},
            "schema_version": month_json.get("schema_version"),
            "source": month_json.get("source"),
            "timezone": month_json.get("timezone"),
            "generated_at": month_json.get("generated_at")
            or (latest_json or {}).get("generated_at"),
            "date": iso_date,
            "lunar": day.get("lunar"),
            "ganzhi": day.get("ganzhi"),
            "almanac": {
                "yi": (day.get("activities") or {}).get("good"),
                "ji": (day.get("activities") or {}).get("bad"),
                "pengzu": (day.get("day_quality") or {}).get("peng_taboo"),
                "day_quality": day.get("day_quality"),
                "directions": day.get("directions"),
                "two_hour": day.get("two_hour"),
            },
        }
    elif latest_json and month_key not in (latest_json.get("months") or []):
        toolbox = {
            "status": "not_in_coverage",
            "position": toolbox_url,
            "latest_position": latest_url,
            "latest": latest_json,
            "available_months": latest_json.get("months") or [],
        }
    else:
        toolbox = {
            "status": "error",
            "position": toolbox_url,
            "latest_position": latest_url,
            "latest": latest_json if latest_json else {"error": latest_error},
            "error": month_error or f"missing day {iso_date}",
        }
        warnings.append(f"Toolbox Huangli JSON unavailable: {toolbox['error']}")

    if include_public_pages:
        public_pages, public_warnings = public_huangli_results(iso_date, timeout)
        warnings.extend(public_warnings)
    else:
        public_pages = [
            {
                "status": "skipped",
                "reason": "enable --include-public-pages to fetch public Huangli webpages",
            }
        ]

    if mode == "required" and (
        hko.get("status") != "ok" or toolbox.get("status") != "ok"
    ):
        warnings.append(
            "Online mode was requested, but HKO/Toolbox coverage is incomplete; output continues with available sources."
        )
    return {
        "mode": mode,
        "hko_lunar": hko,
        "toolbox_huangli": toolbox,
        "public_huangli_pages": public_pages,
    }, warnings


def tuple_lunar(source: dict[str, Any] | None):
    if not source:
        return None
    lunar = source.get("lunar_date") or {}
    return (
        lunar.get("year"),
        lunar.get("month"),
        lunar.get("day"),
        lunar.get("is_leap_month"),
    )


def chinese_number(text: str) -> int | None:
    digit_values = {
        "一": 1,
        "二": 2,
        "三": 3,
        "四": 4,
        "五": 5,
        "六": 6,
        "七": 7,
        "八": 8,
        "九": 9,
    }
    aliases = {"正": 1, "冬": 11, "腊": 12, "臘": 12}
    if text in aliases:
        return aliases[text]
    if text in digit_values:
        return digit_values[text]
    if text == "十":
        return 10
    if text.startswith("十") and text[1:] in digit_values:
        return 10 + digit_values[text[1:]]
    if text.startswith("二十"):
        suffix = text[2:]
        if not suffix:
            return 20
        return 20 + digit_values[suffix] if suffix in digit_values else None
    if text.startswith("廿"):
        suffix = text[1:]
        if not suffix:
            return 20
        return 20 + digit_values[suffix] if suffix in digit_values else None
    if text.startswith("三十"):
        suffix = text[2:]
        if not suffix:
            return 30
        return 30 + digit_values[suffix] if suffix in digit_values else None
    return None


def parse_hko_lunar_date(text: str | None) -> dict[str, Any] | None:
    if not text:
        return None
    normalized = re.sub(r"\s+", "", text).replace("閏", "闰")
    is_leap = normalized.startswith("闰")
    if is_leap:
        normalized = normalized[1:]
    if normalized.count("月") != 1:
        return None
    month_text, day_text = normalized.split("月", 1)
    if day_text.startswith("初"):
        day_suffix = day_text[1:]
        day = chinese_number(day_suffix) if len(day_suffix) == 1 else None
    else:
        day = chinese_number(day_text)
    month = chinese_number(month_text)
    if month is None or not 1 <= month <= 12 or day is None or not 1 <= day <= 30:
        return None
    return {"month": month, "day": day, "is_leap_month": is_leap}


def compare_sources(
    lp: dict[str, Any] | None, cn: dict[str, Any] | None, sx: dict[str, Any] | None
) -> dict[str, Any]:
    warnings = []
    comparisons = {}
    lp_lunar = tuple_lunar(lp)
    cn_lunar = tuple_lunar(cn)
    sx_lunar = tuple_lunar(sx)

    if lp_lunar and sx_lunar:
        comparisons["lunar_python_vs_sxtwl_lunar_date"] = lp_lunar == sx_lunar
    if lp_lunar and cn_lunar:
        comparisons["lunar_python_vs_cnlunar_lunar_date"] = lp_lunar == cn_lunar
    if cn_lunar and sx_lunar:
        comparisons["cnlunar_vs_sxtwl_lunar_date"] = cn_lunar == sx_lunar
    if lp and sx:
        comparisons["lunar_python_vs_sxtwl_day_ganzhi"] = lp["ganzhi"].get("day") == sx[
            "ganzhi"
        ].get("day")
        comparisons["lunar_python_vs_sxtwl_solar_term_day"] = lp["jieqi"].get(
            "date_label"
        ) == sx["jieqi"].get("date_label")
    if cn and sx:
        comparisons["cnlunar_vs_sxtwl_day_ganzhi"] = cn["ganzhi"].get("day") == sx[
            "ganzhi"
        ].get("day")
        comparisons["cnlunar_vs_sxtwl_solar_term_day"] = cn["jieqi"].get(
            "date_label"
        ) == sx["jieqi"].get("date_label")
    if lp and cn:
        comparisons["lunar_python_vs_cnlunar_day_ganzhi"] = lp["ganzhi"].get(
            "day"
        ) == cn["ganzhi"].get("day")
        comparisons["lunar_python_vs_cnlunar_solar_term_day"] = lp["jieqi"].get(
            "date_label"
        ) == cn["jieqi"].get("date_label")

    selected_lunar = None
    selected_source = None
    if lp_lunar and cn_lunar and sx_lunar and lp_lunar == cn_lunar == sx_lunar:
        selected_lunar = cn["lunar_date"]
        selected_source = "lunar_python+cnlunar+sxtwl agreement"
    elif cn_lunar and sx_lunar and cn_lunar == sx_lunar:
        selected_lunar = cn["lunar_date"]
        selected_source = "cnlunar+sxtwl agreement"
    elif lp_lunar and sx_lunar and lp_lunar == sx_lunar:
        selected_lunar = lp["lunar_date"]
        selected_source = "lunar_python+sxtwl agreement"
    elif lp_lunar and cn_lunar and lp_lunar == cn_lunar:
        selected_lunar = lp["lunar_date"]
        selected_source = "lunar_python+cnlunar agreement"
    else:
        available = [("lunar_python", lp), ("cnlunar", cn), ("sxtwl", sx)]
        selected = next(((name, source) for name, source in available if source), None)
        if selected:
            name, source = selected
            selected_lunar = source["lunar_date"]
            selected_source = f"{name} fallback"
        warnings.append(
            "No cross-source agreement for lunar date; treat the date cautiously."
        )

    for key, matches in comparisons.items():
        if matches is False and (
            "lunar_date" in key or "day_ganzhi" in key or "solar_term_day" in key
        ):
            warnings.append(f"Local engine disagreement: {key}.")

    if lp and cn:
        lp_yi = set(lp["almanac"].get("yi") or [])
        lp_ji = set(lp["almanac"].get("ji") or [])
        cn_yi = set(cn["almanac"].get("yi") or [])
        cn_ji = set(cn["almanac"].get("ji") or [])
        conflicts = {
            "six_tail_table_yi_but_cnlunar_ji": sorted(lp_yi & cn_ji),
            "six_tail_table_ji_but_cnlunar_yi": sorted(lp_ji & cn_yi),
        }
    else:
        conflicts = {}

    return {
        "comparisons": comparisons,
        "selected_lunar_date": selected_lunar,
        "selected_lunar_source": selected_source,
        "bazi_source": "lunar_python EightChar exact-time path" if lp else None,
        "yiji_conflicts": conflicts,
        "warnings": warnings,
    }


def add_online_comparisons(
    analysis: dict[str, Any],
    online: dict[str, Any],
    lp: dict[str, Any] | None,
    cn: dict[str, Any] | None,
    sx: dict[str, Any] | None,
) -> None:
    selected = analysis.get("selected_lunar_date") or {}
    selected_tuple = tuple_lunar({"lunar_date": selected}) if selected else None
    comparisons = analysis.setdefault("comparisons", {})
    warnings = analysis.setdefault("warnings", [])

    hko = online.get("hko_lunar") or {}
    if hko.get("status") == "ok" and selected_tuple:
        hko_data = hko.get("data") or {}
        parsed = parse_hko_lunar_date(hko_data.get("LunarDate"))
        hko["parsed_lunar_date"] = parsed
        if parsed:
            hko_tuple = (
                selected.get("year"),
                parsed["month"],
                parsed["day"],
                parsed["is_leap_month"],
            )
            date_matches = selected_tuple == hko_tuple
            year_text = hko_data.get("LunarYear") or ""
            year_matches = year_text.startswith(ganzhi_for_year(selected["year"]))
            comparisons["selected_lunar_vs_hko_lunar_date"] = date_matches
            comparisons["selected_lunar_year_vs_hko_ganzhi_year"] = year_matches
            hko["comparison"] = {
                "selected_lunar_date": selected,
                "lunar_date_matches": date_matches,
                "lunar_year_ganzhi_matches": year_matches,
            }
            if not date_matches or not year_matches:
                warnings.append(
                    "HKO lunar data disagrees with the selected local lunar date."
                )
        else:
            hko["comparison"] = {"status": "unparsed", "selected_lunar_date": selected}
            warnings.append(
                "HKO lunar data was fetched but could not be parsed for machine comparison."
            )

    toolbox = online.get("toolbox_huangli") or {}
    if toolbox.get("status") == "ok" and selected_tuple:
        toolbox_lunar = toolbox.get("lunar") or {}
        toolbox_tuple = (
            toolbox_lunar.get("year"),
            toolbox_lunar.get("month"),
            toolbox_lunar.get("day"),
            toolbox_lunar.get("is_leap_month"),
        )
        lunar_matches = selected_tuple == toolbox_tuple
        comparisons["selected_lunar_vs_toolbox_lunar_date"] = lunar_matches

        local_day_values = {
            value
            for value in [
                (lp or {}).get("ganzhi", {}).get("day"),
                (cn or {}).get("ganzhi", {}).get("day"),
                (sx or {}).get("ganzhi", {}).get("day"),
            ]
            if value
        }
        toolbox_day = (toolbox.get("ganzhi") or {}).get("day")
        day_matches = (
            next(iter(local_day_values)) == toolbox_day
            if len(local_day_values) == 1 and toolbox_day
            else None
        )
        if day_matches is not None:
            comparisons["local_consensus_vs_toolbox_day_ganzhi"] = day_matches
        toolbox["comparison"] = {
            "selected_lunar_date": selected,
            "lunar_date_matches": lunar_matches,
            "local_consensus_day_ganzhi_matches": day_matches,
        }
        if not lunar_matches or day_matches is False:
            warnings.append(
                "Toolbox data disagrees with the selected local calendar result."
            )


def source_yiji_sets(
    name: str, almanac: dict[str, Any] | None
) -> dict[str, Any] | None:
    if not almanac:
        return None
    yi = set(almanac.get("yi") or [])
    ji = set(almanac.get("ji") or [])
    if not yi and not ji:
        return None
    return {"name": name, "yi": yi, "ji": ji}


def build_yiji_comparison(
    lp: dict[str, Any] | None,
    cn: dict[str, Any] | None,
    online: dict[str, Any] | None,
) -> dict[str, Any]:
    sources = []
    lp_source = source_yiji_sets(
        "six_tail_common_almanac_table", (lp or {}).get("almanac")
    )
    cn_source = source_yiji_sets("cnlunar_xieji_style", (cn or {}).get("almanac"))
    toolbox_source = source_yiji_sets(
        "online_toolbox_cnlunar_generated",
        ((online or {}).get("toolbox_huangli") or {}).get("almanac")
        if ((online or {}).get("toolbox_huangli") or {}).get("status") == "ok"
        else None,
    )
    public_sources = []
    for page in (online or {}).get("public_huangli_pages") or []:
        if page.get("status") == "ok":
            public_source = source_yiji_sets(
                f"online_public_{page.get('name')}", page.get("almanac")
            )
            if public_source:
                public_sources.append(public_source)

    for source in [lp_source, cn_source, toolbox_source, *public_sources]:
        if source:
            sources.append(source)

    pairwise_same: dict[str, Any] = {}
    pairwise_conflicts: dict[str, Any] = {}
    for i, left in enumerate(sources):
        for right in sources[i + 1 :]:
            key = f"{left['name']}__vs__{right['name']}"
            pairwise_same[key] = {
                "same_yi": sorted(left["yi"] & right["yi"]),
                "same_ji": sorted(left["ji"] & right["ji"]),
            }
            pairwise_conflicts[key] = {
                f"{left['name']}_yi_but_{right['name']}_ji": sorted(
                    left["yi"] & right["ji"]
                ),
                f"{left['name']}_ji_but_{right['name']}_yi": sorted(
                    left["ji"] & right["yi"]
                ),
            }

    if sources:
        all_yi = sorted(set.intersection(*(source["yi"] for source in sources)))
        all_ji = sorted(set.intersection(*(source["ji"] for source in sources)))
    else:
        all_yi = []
        all_ji = []

    return {
        "available_sources": [source["name"] for source in sources],
        "same": {
            "all_available_sources_yi": all_yi,
            "all_available_sources_ji": all_ji,
            "pairwise": pairwise_same,
        },
        "conflicts": {
            "pairwise": pairwise_conflicts,
        },
    }


def yiji_reasoning_sources(
    when: dt.datetime, online: dict[str, Any] | None = None
) -> dict[str, Any]:
    toolbox_status = ((online or {}).get("toolbox_huangli") or {}).get("status")
    public_pages = [
        {
            "name": page.get("name"),
            "title": page.get("title"),
            "position": page.get("position"),
            "status": page.get("status"),
            "field_names": page.get("field_names"),
            "error": page.get("error"),
        }
        for page in (online or {}).get("public_huangli_pages") or []
    ]
    return {
        "six_tail_common_almanac_table": {
            "rule_family": "6tail 通用老黄历表口径",
            "source_reference_level": "implementation_reference_only",
            "authority_note": "开源库中稳定、常用、可复现的老黄历查表结果；适合作为常见万年历展示口径，但不是逐条古籍原文推导，不标为权威来源。",
            "classical_or_data_basis": "encoded Yi/Ji tables in the library; no per-item classical-text derivation is exposed",
            "related_references": [
                {
                    "title": "6tail/lunar-python README",
                    "position": "https://github.com/6tail/lunar-python",
                    "note": "项目说明其支持老黄历、每日宜忌等字段。",
                },
                {
                    "title": "6tail/lunar-python LunarUtil.py",
                    "position": "https://github.com/6tail/lunar-python/blob/master/lunar_python/util/LunarUtil.py",
                    "note": "实现层查表位置，可核对 getDayYi/getDayJi 与 __DAY_YI_JI。",
                },
            ],
            "code_positions": [
                "lunar_python.Lunar.getDayYi()",
                "lunar_python.Lunar.getDayJi()",
                "lunar_python.util.LunarUtil.__DAY_YI_JI",
                "lunar_python.util.LunarUtil.getDayYi()",
                "lunar_python.util.LunarUtil.getDayJi()",
            ],
        },
        "cnlunar_xieji_style": {
            "rule_family": "《钦定协纪辨方书》神煞宜忌 / 宜忌等第表口径",
            "source_reference_level": "classical_authority_backed_implementation",
            "authority_note": "在现有开源候选中，宜忌解释优先采用此口径作为权威参考，因为其实现明确声明翻译《钦定协纪辨方书》卷九至卷十一规则；输出仍需标明这是 cnlunar 的程序化转译。",
            "classical_text_basis": [
                "《钦定协纪辨方书》卷九至卷十一：神煞宜忌规则",
                "《钦定协纪辨方书》宜忌等第表：较量凶吉轻重后定取舍",
            ],
            "authoritative_references": QINDING_XIEJI_REFERENCES,
            "project_claimed_basis": "OPN48/cnlunar README states that its main traditional content comes from 《钦定协纪辨方书》 and that Lunar().get_AngelDemon() translates rules from volumes 9-11.",
            "implementation_reference": {
                "title": "OPN48/cnlunar README",
                "position": "https://github.com/OPN48/cnlunar",
                "note": "项目 README 声明将《钦定协纪辨方书》卷九至卷十一每日宜忌古文做逻辑算法翻译。",
            },
            "code_positions": [
                "cnlunar.lunar.Lunar.get_AngelDemon()",
                "cnlunar.lunar.Lunar.getTodayThingLevel()",
                "cnlunar.lunar.Lunar.goodThing",
                "cnlunar.lunar.Lunar.badThing",
            ],
        },
        "online_toolbox_if_used": {
            "rule_family": "Toolbox Huangli JSON generated from cnlunar",
            "source_reference_level": "derived_online_reference",
            "position": f"https://toolguide.top/huangli/data/{when.year:04d}-{when.month:02d}.json",
            "status": toolbox_status or "not requested",
            "authority_note": "作为 cnlunar 口径的在线镜像/派生参考，不是独立权威来源。",
        },
        "online_public_pages_if_fetched": {
            "rule_family": "公共黄历网页发布口径",
            "source_reference_level": "public_web_reference_only",
            "pages": public_pages or [{"status": "not requested"}],
            "caveat": "public sites often publish Yi/Ji results without full derivation rules",
            "authority_note": "只作为额外联网旁证；若网页没有公开规则或底本，不标为权威。",
        },
    }


def build_output_layers(
    when: dt.datetime,
    lp: dict[str, Any] | None,
    cn: dict[str, Any] | None,
    sx: dict[str, Any] | None,
    analysis: dict[str, Any],
    online: dict[str, Any],
) -> dict[str, Any]:
    hko_url = f"https://data.weather.gov.hk/weatherAPI/opendata/lunardate.php?date={when.date().isoformat()}"
    hko_online = online.get("hko_lunar") or {}
    toolbox_online = online.get("toolbox_huangli") or {}
    strict = {
        "gregorian_datetime": {
            "value": when.isoformat(sep=" "),
            "accuracy": "strict user input parsing",
            "position": f"{LOCAL_SCRIPT}:parse_datetime",
        },
        "lunar_date": {
            "value": analysis.get("selected_lunar_date"),
            "accuracy": "strict when cross-source agreement exists; warn on HKO-noted edge dates",
            "position": {
                "hko_api_if_in_range": hko_url,
                "hko_online_result": hko_online
                if hko_online.get("status") == "ok"
                else None,
                "local_cross_check": [
                    "sxtwl.fromSolar",
                    "cnlunar.Lunar",
                    "lunar_python.Solar.fromYmdHms(...).getLunar()",
                ],
                "selected_source": analysis.get("selected_lunar_source"),
            },
        },
        "day_ganzhi": {
            "value": {
                "lunar_python": (lp or {}).get("ganzhi", {}).get("day"),
                "sxtwl": (sx or {}).get("ganzhi", {}).get("day"),
                "cnlunar": (cn or {}).get("ganzhi", {}).get("day"),
            },
            "accuracy": "strict under civil-day convention when engines agree",
            "position": [
                "lunar_python.getDayInGanZhi",
                "sxtwl.getDayGZ",
                "cnlunar.day8Char",
            ],
        },
        "solar_terms": {
            "value": (lp or {}).get("jieqi"),
            "accuracy": "strict for local astronomical-engine output; date-level cross-check where available",
            "position": [
                "lunar_python.getPrevJieQi/getNextJieQi",
                "sxtwl.hasJieQi/getJieQi",
                "cnlunar.todaySolarTerms",
            ],
        },
        "bazi": {
            "value": (lp or {}).get("bazi_exact"),
            "accuracy": "convention-strict: exact solar-term switch, supplied local civil time, no timezone conversion",
            "position": "lunar_python.getEightChar",
        },
    }
    multi_view = {
        "yiji": {
            "accuracy": "no single strict authority; rule-system dependent",
            "source_policy": {
                "authority_first": "For Yi/Ji reasoning, prefer cnlunar_xieji_style because it is explicitly backed by 《钦定协纪辨方书》; still label it as an implementation of that text, not the original text itself.",
                "related_reference_rule": "Use 6tail and public Huangli pages as related/common-output references unless they expose an authoritative source basis.",
                "must_report": [
                    "source_reference_level",
                    "source positions",
                    "same/agreed items",
                    "direct conflicts",
                ],
            },
            "reasoning_sources": yiji_reasoning_sources(when, online),
            "views": {
                "six_tail_common_almanac_table": (lp or {}).get("almanac", {}),
                "xieji_style_cnlunar": (cn or {}).get("almanac", {}),
                "online_toolbox_cnlunar_generated": toolbox_online,
                "online_public_huangli_pages": online.get("public_huangli_pages") or [],
            },
            "comparison": build_yiji_comparison(lp, cn, online),
            "conflicts": analysis.get("yiji_conflicts", {}),
        },
        "interpretation_policy": [
            "Label each Yi/Ji source before advising.",
            "If sources conflict, give multiple aspects rather than one hard conclusion.",
            "Treat auspiciousness as cultural/entertainment guidance, not deterministic instruction.",
        ],
    }
    return {"strictly_verifiable": strict, "interpretive_multi_view": multi_view}


def main() -> int:
    args = parse_args()
    try:
        when = parse_datetime(args.date, args.time)
    except SystemExit as exc:
        print(exc, file=sys.stderr)
        return 2

    lp, lp_error = lunar_python_result(when)
    cn, cn_error = (None, "skipped") if args.no_cnlunar else cnlunar_result(when)
    sx, sx_error = (None, "skipped") if args.no_sxtwl else sxtwl_result(when)
    online, online_warnings = online_sources_result(
        when, args.online_mode, args.online_timeout, args.include_public_pages
    )

    warnings = list(online_warnings)
    iso_date = when.date().isoformat()
    if iso_date in HKO_NEW_MOON_EDGE_DATES:
        warnings.append(
            f"{iso_date} is an HKO-noted future new-moon edge; lunar dates may differ by one day."
        )
    if str(when.year) in HKO_SOLAR_TERM_EDGE_NOTES:
        warnings.append(HKO_SOLAR_TERM_EDGE_NOTES[str(when.year)])
    if when.year < 1901 or when.year > 2100:
        warnings.append(
            "Outside the 1901-2100 public conversion-table range; confidence depends on astronomical engine support."
        )
    if lp_error:
        warnings.append(f"lunar_python unavailable for this query: {lp_error}")
    if cn_error and cn_error != "skipped":
        warnings.append(f"cnlunar unavailable for this query: {cn_error}")
    if sx_error and sx_error != "skipped":
        warnings.append(f"sxtwl unavailable for cross-checking: {sx_error}")

    analysis = compare_sources(lp, cn, sx)
    analysis["warnings"] = warnings + analysis["warnings"]
    add_online_comparisons(analysis, online, lp, cn, sx)
    output_layers = build_output_layers(when, lp, cn, sx, analysis, online)

    result = {
        "input": {
            "datetime": when.isoformat(sep=" "),
            "timezone_assumption": "local civil time supplied by user; no timezone conversion performed",
        },
        "recommended": {
            "lunar_date": analysis["selected_lunar_date"],
            "lunar_date_source": analysis["selected_lunar_source"],
            "bazi_exact": lp.get("bazi_exact") if lp else None,
            "bazi_source": analysis["bazi_source"],
            "jieqi": lp.get("jieqi") if lp else None,
        },
        "output_layers": output_layers,
        "analysis": analysis,
        "sources": {
            "lunar_python": lp if lp else {"error": lp_error},
            "cnlunar": cn if cn else {"error": cn_error},
            "sxtwl": sx if sx else {"error": sx_error},
            "online": online,
        },
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if lp else 2


if __name__ == "__main__":
    sys.exit(main())
