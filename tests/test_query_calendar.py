from __future__ import annotations

import datetime as dt
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT_PATH = SKILL_DIR / "scripts" / "query_calendar.py"
SPEC = importlib.util.spec_from_file_location("query_calendar", SCRIPT_PATH)
assert SPEC and SPEC.loader
query_calendar = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(query_calendar)


def source(
    engine: str,
    lunar: tuple[int, int, int, bool] = (2024, 1, 1, False),
    day_ganzhi: str = "甲辰",
    term: str | None = None,
    yi: list[str] | None = None,
    ji: list[str] | None = None,
) -> dict:
    year, month, day, is_leap = lunar
    return {
        "engine": engine,
        "lunar_date": {
            "year": year,
            "month": month,
            "day": day,
            "is_leap_month": is_leap,
        },
        "ganzhi": {"day": day_ganzhi},
        "jieqi": {"date_label": term},
        "almanac": {"yi": yi or [], "ji": ji or []},
    }


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        check=False,
        capture_output=True,
        text=True,
    )


class TestInputValidation:
    def test_parse_datetime_accepts_documented_formats(self):
        assert query_calendar.parse_datetime("2024-02-10", "01:02") == dt.datetime(
            2024, 2, 10, 1, 2
        )
        assert query_calendar.parse_datetime("2024-02-10", "01:02:03") == dt.datetime(
            2024, 2, 10, 1, 2, 3
        )

    @pytest.mark.parametrize("value", ["1:02", "+1:02", "01:+2", "01:02.5", "24:00"])
    def test_parse_datetime_rejects_undocumented_or_invalid_times(self, value: str):
        with pytest.raises(SystemExit):
            query_calendar.parse_datetime("2024-02-10", value)

    @pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "abc"])
    def test_timeout_must_be_positive_and_finite(self, value: str):
        with pytest.raises(Exception) as error:
            query_calendar.positive_finite_float(value)
        assert "positive finite" in str(error.value)

    def test_cli_rejects_bad_timeout_without_traceback(self):
        result = run_cli("--date", "2024-02-10", "--online-timeout", "-1")
        assert result.returncode == 2
        assert "positive finite" in result.stderr
        assert "Traceback" not in result.stderr

    def test_cli_rejects_bad_datetime_without_traceback(self):
        result = run_cli(
            "--date", "2024-2-10", "--time", "1:02", "--online-mode", "never"
        )
        assert result.returncode == 2
        assert "expected YYYY-MM-DD" in result.stderr
        assert "Traceback" not in result.stderr


class TestLocalCalendarSelection:
    def test_three_engine_agreement_is_reported(self):
        result = query_calendar.compare_sources(
            source("lp"), source("cn"), source("sx")
        )
        assert result["selected_lunar_source"] == "lunar_python+cnlunar+sxtwl agreement"
        assert not result["warnings"]

    def test_lunar_python_and_cnlunar_agreement_works_without_sxtwl(self):
        result = query_calendar.compare_sources(source("lp"), source("cn"), None)
        assert result["selected_lunar_source"] == "lunar_python+cnlunar agreement"
        assert not result["warnings"]

    def test_disagreement_is_explicit(self):
        result = query_calendar.compare_sources(
            source("lp", lunar=(2057, 8, 30, False)),
            source("cn", lunar=(2057, 9, 1, False)),
            source("sx", lunar=(2057, 9, 1, False)),
        )
        assert result["selected_lunar_source"] == "cnlunar+sxtwl agreement"
        assert any(
            "Local engine disagreement" in warning for warning in result["warnings"]
        )

    def test_new_moon_edge_disagreement_remains_explicit_later_in_affected_month(self):
        result = run_cli(
            "--date", "2057-10-15", "--time", "12:00", "--online-mode", "never"
        )
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        assert data["recommended"]["lunar_date_source"] == "cnlunar+sxtwl agreement"
        assert any(
            "Local engine disagreement" in warning
            for warning in data["analysis"]["warnings"]
        )

    def test_known_new_year_and_bazi(self):
        result = run_cli(
            "--date", "2024-02-10", "--time", "12:00", "--online-mode", "never"
        )
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        lunar = data["recommended"]["lunar_date"]
        assert (
            lunar["year"],
            lunar["month"],
            lunar["day"],
            lunar["is_leap_month"],
        ) == (
            2024,
            1,
            1,
            False,
        )
        assert (
            data["recommended"]["lunar_date_source"]
            == "lunar_python+cnlunar+sxtwl agreement"
        )
        assert data["recommended"]["bazi_exact"]["text"] == "甲辰 丙寅 甲辰 庚午"

    def test_known_leap_month(self):
        result = run_cli(
            "--date", "2023-03-22", "--time", "12:00", "--online-mode", "never"
        )
        assert result.returncode == 0, result.stderr
        lunar = json.loads(result.stdout)["recommended"]["lunar_date"]
        assert (
            lunar["year"],
            lunar["month"],
            lunar["day"],
            lunar["is_leap_month"],
        ) == (
            2023,
            2,
            1,
            True,
        )

    def test_lichun_switches_bazi_at_exact_engine_timestamp(self):
        before, error = query_calendar.lunar_python_result(
            dt.datetime(2024, 2, 4, 16, 27, 6)
        )
        at_term, term_error = query_calendar.lunar_python_result(
            dt.datetime(2024, 2, 4, 16, 27, 7)
        )
        assert error is None and term_error is None
        assert (before["bazi_exact"]["year"], before["bazi_exact"]["month"]) == (
            "癸卯",
            "乙丑",
        )
        assert (at_term["bazi_exact"]["year"], at_term["bazi_exact"]["month"]) == (
            "甲辰",
            "丙寅",
        )


class TestOnlineCorroboration:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("六月初六", {"month": 6, "day": 6, "is_leap_month": False}),
            ("閏二月廿一", {"month": 2, "day": 21, "is_leap_month": True}),
            ("十二月三十", {"month": 12, "day": 30, "is_leap_month": False}),
        ],
    )
    def test_hko_lunar_date_parser(self, text: str, expected: dict):
        assert query_calendar.parse_hko_lunar_date(text) == expected

    @pytest.mark.parametrize(
        "text", ["六月初十一", "六月二十未知", "十三月初一", "六月三十一"]
    )
    def test_hko_lunar_date_parser_rejects_malformed_values(self, text: str):
        assert query_calendar.parse_hko_lunar_date(text) is None

    def test_online_sources_are_machine_compared(self):
        lp = source("lp", lunar=(2026, 6, 6, False), day_ganzhi="甲午")
        cn = source("cn", lunar=(2026, 6, 6, False), day_ganzhi="甲午")
        sx = source("sx", lunar=(2026, 6, 6, False), day_ganzhi="甲午")
        analysis = query_calendar.compare_sources(lp, cn, sx)
        online = {
            "hko_lunar": {
                "status": "ok",
                "data": {"LunarYear": "丙午年，馬", "LunarDate": "六月初六"},
            },
            "toolbox_huangli": {
                "status": "ok",
                "lunar": {"year": 2026, "month": 6, "day": 6, "is_leap_month": False},
                "ganzhi": {"day": "甲午"},
            },
        }
        query_calendar.add_online_comparisons(analysis, online, lp, cn, sx)
        comparisons = analysis["comparisons"]
        assert comparisons["selected_lunar_vs_hko_lunar_date"] is True
        assert comparisons["selected_lunar_year_vs_hko_ganzhi_year"] is True
        assert comparisons["selected_lunar_vs_toolbox_lunar_date"] is True
        assert comparisons["local_consensus_vs_toolbox_day_ganzhi"] is True

    def test_online_disagreement_adds_warning(self):
        lp = source("lp", lunar=(2026, 6, 6, False), day_ganzhi="甲午")
        analysis = query_calendar.compare_sources(lp, None, None)
        online = {
            "hko_lunar": {
                "status": "ok",
                "data": {"LunarYear": "丙午年，馬", "LunarDate": "六月初七"},
            },
            "toolbox_huangli": {"status": "skipped"},
        }
        query_calendar.add_online_comparisons(analysis, online, lp, None, None)
        assert analysis["comparisons"]["selected_lunar_vs_hko_lunar_date"] is False
        assert any(
            "HKO lunar data disagrees" in warning for warning in analysis["warnings"]
        )

    def test_auto_mode_marks_normal_coverage_gaps_without_failure_warning(self):
        when = dt.datetime(1901, 1, 1, 12)

        def fake_fetch(url: str, _timeout: float):
            if url.endswith("latest.json"):
                return {"months": ["2026-06", "2026-07"]}, None
            return None, "HTTPError: HTTP Error 404: Not Found"

        with mock.patch.object(
            query_calendar, "fetch_json", side_effect=fake_fetch
        ) as fetch:
            online, warnings = query_calendar.online_sources_result(
                when, "auto", 1.0, False
            )
        assert online["hko_lunar"]["status"] == "not_in_coverage"
        assert online["toolbox_huangli"]["status"] == "not_in_coverage"
        assert warnings == []
        assert not any("lunardate.php" in call.args[0] for call in fetch.call_args_list)

    def test_never_mode_performs_no_network_calls(self):
        with mock.patch.object(query_calendar, "fetch_json") as fetch_json:
            with mock.patch.object(query_calendar, "fetch_text") as fetch_text:
                online, warnings = query_calendar.online_sources_result(
                    dt.datetime(2026, 7, 19, 12), "never", 1.0, True
                )
        assert online["hko_lunar"]["status"] == "skipped"
        assert online["toolbox_huangli"]["status"] == "skipped"
        assert warnings == []
        fetch_json.assert_not_called()
        fetch_text.assert_not_called()


class TestYiJiAndPublicParsers:
    def test_direct_yiji_conflict_is_retained(self):
        lp = source("lp", yi=["嫁娶", "祭祀"], ji=["安葬"])
        cn = source("cn", yi=["安葬"], ji=["嫁娶"])
        comparison = query_calendar.build_yiji_comparison(
            lp, cn, {"public_huangli_pages": []}
        )
        pair = comparison["conflicts"]["pairwise"][
            "six_tail_common_almanac_table__vs__cnlunar_xieji_style"
        ]
        assert pair["six_tail_common_almanac_table_yi_but_cnlunar_xieji_style_ji"] == [
            "嫁娶"
        ]
        assert pair["six_tail_common_almanac_table_ji_but_cnlunar_xieji_style_yi"] == [
            "安葬"
        ]

    def test_wannianli_parser(self):
        page = """
        <div class="yiji">
          <div class="field"><div class="field-value"><span>祭祀</span><span>经络</span></div></div>
          <div class="field"><div class="field-value"><span>嫁娶</span></div></div>
        </div><div class="items"></div>
        """
        parsed, error = query_calendar.parse_wannianli123(page)
        assert error is None
        assert parsed["almanac"] == {"yi": ["祭祀", "经络"], "ji": ["嫁娶"]}

    def test_yunmeiming_parser(self):
        page = "<p><b>宜：</b>祭祀、经络</p><p><b>忌：</b>嫁娶</p>"
        parsed, error = query_calendar.parse_yunmeiming(page)
        assert error is None
        assert parsed["almanac"] == {"yi": ["祭祀", "经络"], "ji": ["嫁娶"]}
