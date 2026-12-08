"""Unit tests for stooklijn (heating curve) analysis."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from datetime import datetime, timedelta

from custom_components.quatt_stooklijn.analysis.stooklijn import (
    StooklijnResult,
    _find_knee_by_grid_search,
    apply_throttle_mask,
    calculate_stooklijn,
    coalesce_series,
    states_to_minute_series,
)


class _State:
    """Minimale nabootsing van een recorder-state."""

    def __init__(self, state, last_changed):
        self.state = state
        self.last_changed = last_changed


def _minutes(start: str, values: list[float]) -> pd.Series:
    """Minuut-geïndexeerde reeks vanaf ``start``, één waarde per minuut."""
    index = pd.date_range(start=start, periods=len(values), freq="min")
    return pd.Series(values, index=index, name="temp")


class TestStatesToMinuteSeries:
    def test_condenseert_naar_minuten(self):
        base = datetime(2026, 8, 1, 12, 0, 0)
        states = [
            _State("10.0", base),
            _State("12.0", base + timedelta(seconds=30)),  # zelfde minuut
            _State("20.0", base + timedelta(minutes=1)),
        ]
        got = states_to_minute_series(states, "temp")
        assert len(got) == 2
        assert got.iloc[0] == 11.0  # mediaan van 10 en 12
        assert got.iloc[1] == 20.0

    def test_niet_numerieke_states_vallen_weg(self):
        """unknown/unavailable moeten een gat blijven, geen ingevulde waarde."""
        base = datetime(2026, 8, 1, 12, 0, 0)
        states = [
            _State("10.0", base),
            _State("unavailable", base + timedelta(minutes=1)),
            _State("unknown", base + timedelta(minutes=2)),
            _State("13.0", base + timedelta(minutes=3)),
        ]
        got = states_to_minute_series(states, "temp")
        assert len(got) == 2
        assert list(got.values) == [10.0, 13.0]

    def test_niets_numeriek_geeft_none(self):
        base = datetime(2026, 8, 1, 12, 0, 0)
        states = [_State("unavailable", base)]
        assert states_to_minute_series(states, "temp") is None

    def test_lege_invoer_geeft_none(self):
        assert states_to_minute_series([], "temp") is None
        assert states_to_minute_series(None, "temp") is None


class TestCoalesceSeries:
    def test_primaire_bron_wint_bij_overlap(self):
        primary = _minutes("2026-08-01 12:00", [1.0, 2.0, 3.0])
        secondary = _minutes("2026-08-01 12:00", [9.0, 9.0, 9.0])
        got, _ = coalesce_series([("a", primary), ("b", secondary)])
        assert list(got.values) == [1.0, 2.0, 3.0]

    def test_tweede_bron_vult_het_gat(self):
        """Het scenario waar dit voor gebouwd is: bron valt weg, andere loopt door."""
        primary = _minutes("2026-08-01 12:00", [1.0, 2.0])
        secondary = _minutes("2026-08-01 12:02", [3.0, 4.0])
        got, stats = coalesce_series([("quatt", primary), ("openquatt", secondary)])

        assert list(got.values) == [1.0, 2.0, 3.0, 4.0]
        assert stats["sources"] == {"quatt": 2, "openquatt": 2}

    def test_bron_zonder_bijdrage_komt_niet_in_sources(self):
        primary = _minutes("2026-08-01 12:00", [1.0, 2.0, 3.0])
        secondary = _minutes("2026-08-01 12:00", [1.1, 2.1, 3.1])
        _, stats = coalesce_series([("a", primary), ("b", secondary)])
        assert stats["sources"] == {"a": 3}

    def test_offset_ook_zonder_bijdrage(self):
        """Twee bronnen die volledig overlappen zijn juist de beste ijkcheck."""
        primary = _minutes("2026-08-01 12:00", [10.0, 10.0, 10.0])
        secondary = _minutes("2026-08-01 12:00", [12.0, 12.0, 12.0])
        _, stats = coalesce_series([("a", primary), ("b", secondary)])
        assert stats["sources"] == {"a": 3}
        assert stats["offsets"] == {"b": 2.0}

    def test_geen_overlap_geeft_geen_offset(self):
        primary = _minutes("2026-08-01 12:00", [1.0])
        secondary = _minutes("2026-08-01 13:00", [50.0])
        _, stats = coalesce_series([("a", primary), ("b", secondary)])
        assert stats["offsets"] == {}

    def test_lege_en_none_bronnen_worden_overgeslagen(self):
        primary = _minutes("2026-08-01 12:00", [1.0, 2.0])
        got, stats = coalesce_series(
            [("leeg", None), ("ook_leeg", pd.Series(dtype=float)), ("a", primary)]
        )
        assert list(got.values) == [1.0, 2.0]
        assert stats["sources"] == {"a": 2}

    def test_eerste_niet_lege_bron_is_de_primaire(self):
        """Een lege eerste kandidaat mag de voorkeursvolgorde niet verschuiven."""
        secondary = _minutes("2026-08-01 12:00", [5.0])
        tertiary = _minutes("2026-08-01 12:00", [7.0])
        _, stats = coalesce_series([("leeg", None), ("b", secondary), ("c", tertiary)])
        assert stats["offsets"] == {"c": 2.0}

    def test_alles_leeg_geeft_none(self):
        got, stats = coalesce_series([("a", None), ("b", None)])
        assert got is None
        assert stats == {"sources": {}, "offsets": {}}

    def test_zonder_bronnen(self):
        got, stats = coalesce_series([])
        assert got is None
        assert stats == {"sources": {}, "offsets": {}}

    def test_derde_bron_vult_wat_de_tweede_overlaat(self):
        primary = _minutes("2026-08-01 12:00", [1.0])
        secondary = _minutes("2026-08-01 12:01", [2.0])
        tertiary = _minutes("2026-08-01 12:02", [3.0])
        got, stats = coalesce_series([("a", primary), ("b", secondary), ("c", tertiary)])
        assert list(got.values) == [1.0, 2.0, 3.0]
        assert stats["sources"] == {"a": 1, "b": 1, "c": 1}


class TestFindKneeByGridSearch:
    """Tests for the grid-search knee detection helper."""

    def _make_knee_data(self, knee_temp: float, n: int = 30):
        """Synthetic data with a clear knee at knee_temp.

        Left of knee: flat (slope ~0), right of knee: decreasing (slope -400 W/°C).
        """
        temps = np.linspace(-4, 8, n)
        power = np.where(
            temps < knee_temp,
            6000.0,  # flat on the cold side (at max capacity)
            6000.0 - 400.0 * (temps - knee_temp),  # decreasing on the warm side
        )
        return temps, power

    def test_finds_correct_knee(self):
        """Grid search should find the knee at the correct temperature."""
        x, y = self._make_knee_data(knee_temp=1.0)
        knee_t, knee_p = _find_knee_by_grid_search(x, y)

        assert knee_t is not None
        assert knee_t == pytest.approx(1.0, abs=0.5)  # within one step
        assert knee_p is not None
        assert knee_p == pytest.approx(6000.0, rel=0.05)

    def test_returns_none_when_right_slope_positive(self):
        """If the warm side has a positive slope, no valid knee exists."""
        # Power increases with temperature everywhere — no physical knee
        x = np.linspace(-4, 8, 30)
        y = 3000.0 + 200.0 * x  # always increasing
        knee_t, knee_p = _find_knee_by_grid_search(x, y)
        assert knee_t is None
        assert knee_p is None

    def test_returns_none_with_too_few_points(self):
        """Fewer points than min_points_per_segment on one side → None."""
        x = np.array([-1.0, 0.0, 1.0])
        y = np.array([6000.0, 5800.0, 5200.0])
        knee_t, _ = _find_knee_by_grid_search(x, y, min_points_per_segment=5)
        assert knee_t is None

    def test_knee_at_negative_temp(self):
        """Should correctly detect a knee below 0°C."""
        x, y = self._make_knee_data(knee_temp=-2.0)
        knee_t, _ = _find_knee_by_grid_search(x, y)
        assert knee_t is not None
        assert knee_t == pytest.approx(-2.0, abs=0.5)


class TestCalculateStooklijn:
    """Tests for calculate_stooklijn()."""

    def test_all_none_inputs(self):
        """All None inputs should return empty result."""
        result = calculate_stooklijn(None, None, None)

        assert result.knee_temperature is None
        assert result.slope_api is None
        assert result.slope_local is None
        assert result.slope_optimal is None

    def test_empty_dataframes(self):
        """Empty DataFrames should return empty result."""
        result = calculate_stooklijn(
            pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
        )

        assert result.knee_temperature is None
        assert result.slope_local is None
        assert result.slope_optimal is None

    def test_knee_detection(self, live_history_df):
        """Knee should be detected near 2°C with synthetic data."""
        result = calculate_stooklijn(live_history_df, None, None)

        assert result.knee_temperature is not None
        # Knee should be roughly around 2°C (within bounds [-3, 4])
        assert -3 <= result.knee_temperature <= 4
        assert result.knee_power is not None
        assert result.knee_power > 0

    def test_api_stooklijn_slope(self, live_history_df):
        """API stooklijn (right of knee) should have negative slope."""
        result = calculate_stooklijn(live_history_df, None, None)

        if result.slope_api is not None:
            # Slope should be negative (power decreases as temp increases)
            assert result.slope_api < 0
            assert result.intercept_api is not None

    def test_envelope_analysis(self, live_history_df, hourly_quatt_df):
        """Max-envelope analysis should produce local slope for freezing temps."""
        result = calculate_stooklijn(live_history_df, hourly_quatt_df, None)

        # Local slope (freezing performance) depends on data below knee temp
        if result.slope_local is not None:
            assert result.intercept_local is not None
            assert result.r2_local is not None
            assert 0 <= result.r2_local <= 1

    def test_optimal_stooklijn(self, daily_quatt_df):
        """Optimal stooklijn from daily data should have negative slope."""
        result = calculate_stooklijn(None, None, daily_quatt_df)

        assert result.slope_optimal is not None
        assert result.slope_optimal < 0  # power decreases as temp increases
        assert result.intercept_optimal is not None
        assert result.r2_optimal is not None
        assert result.r2_optimal > 0.8  # should be a good fit with our synthetic data
        assert result.balance_temp_optimal is not None

    def test_optimal_scatter_data(self, daily_quatt_df):
        """Scatter data should be populated from daily data."""
        result = calculate_stooklijn(None, None, daily_quatt_df)

        assert result.scatter_data is not None
        assert len(result.scatter_data) > 0
        first = result.scatter_data[0]
        assert "temp" in first
        assert "heat" in first
        assert "cop" in first

    def test_cop_scatter_data(self, daily_quatt_df):
        """COP scatter data should be populated when averageCOP column exists."""
        result = calculate_stooklijn(None, None, daily_quatt_df)

        assert result.cop_scatter_data is not None
        assert len(result.cop_scatter_data) > 0
        first = result.cop_scatter_data[0]
        assert "temp" in first
        assert "cop" in first

    def test_cop_scatter_data_heeft_datum(self, daily_quatt_df):
        """Elk punt draagt zijn dag, ook de koudste: de oranje reeks "laatste
        3 dagen" kiest hierop (Tweakers 07-12-2026, dagen onder de norm vielen
        weg toen die reeks nog uit cop_prestatie.stookdagen kwam)."""
        result = calculate_stooklijn(None, None, daily_quatt_df)

        datums = [p["date"] for p in result.cop_scatter_data]
        assert all(isinstance(d, str) and len(d) == 10 for d in datums)
        assert datums == sorted(datums)
        assert datums[0] == "2024-01-01"
        koudste = min(result.cop_scatter_data, key=lambda p: p["temp"])
        assert koudste["date"] == "2024-01-01"

    def test_full_pipeline(self, live_history_df, hourly_quatt_df, daily_quatt_df):
        """Full pipeline with all three data sources."""
        result = calculate_stooklijn(live_history_df, hourly_quatt_df, daily_quatt_df)

        # Knee detection should work
        assert result.knee_temperature is not None
        # Optimal stooklijn should work
        assert result.slope_optimal is not None

    def test_insufficient_live_data(self):
        """Fewer than 10 points above MIN_POWER_FILTER → no knee detection."""
        df = pd.DataFrame({
            "temp": [5, 6, 7],
            "power": [3000, 2800, 2600],
        })
        df.index = pd.date_range("2024-01-01", periods=3, freq="h")

        result = calculate_stooklijn(df, None, None)
        assert result.knee_temperature is None

    def test_hourly_missing_columns(self):
        """Hourly data without required columns → no envelope analysis."""
        df = pd.DataFrame({"some_col": [1, 2, 3, 4, 5, 6]})
        df.index = pd.date_range("2024-01-01", periods=6, freq="h")

        result = calculate_stooklijn(None, df, None)
        assert result.slope_local is None

    def test_daily_missing_columns(self):
        """Daily data without required columns → no optimal stooklijn."""
        df = pd.DataFrame({"some_col": [1, 2, 3, 4, 5, 6, 7]})
        df.index = pd.date_range("2024-01-01", periods=7, freq="D")

        result = calculate_stooklijn(None, None, df)
        assert result.slope_optimal is None

    def test_too_few_daily_points(self):
        """Fewer than 5 valid daily points → no optimal stooklijn."""
        df = pd.DataFrame({
            "avg_temperatureOutside": [5, 10, 15],
            "totalHeatPerHour": [3000, 2000, 1000],
        })
        df.index = pd.date_range("2024-01-01", periods=3, freq="D")

        result = calculate_stooklijn(None, None, df)
        assert result.slope_optimal is None


class TestApplyThrottleMask:
    """Tests voor de throttle-masking (energy-os datahygiëne)."""

    @staticmethod
    def _minute_df(n: int, start: datetime | None = None) -> pd.DataFrame:
        start = start or datetime(2026, 1, 1, 0, 0)
        idx = pd.date_range(start, periods=n, freq="min")
        return pd.DataFrame(
            {"temp": range(n), "power": [3000] * n}, index=idx
        )

    def test_no_cap_records_returns_unchanged(self):
        """Geen cap-data → niets uitgesloten."""
        df = self._minute_df(10)
        out, excluded = apply_throttle_mask(df, [])
        assert excluded == 0
        assert len(out) == 10

    def test_no_throttling_keeps_all(self):
        """Cap altijd vrij (20) → niets uitgesloten."""
        df = self._minute_df(10)
        start = df.index[0]
        records = [{"timestamp": start, "cap": 20.0}]
        out, excluded = apply_throttle_mask(df, records)
        assert excluded == 0
        assert len(out) == 10

    def test_throttled_window_dropped(self):
        """Geknepen venster (cap 10) wordt uitgesloten, rest blijft."""
        df = self._minute_df(10)
        start = df.index[0]
        records = [
            {"timestamp": start, "cap": 20.0},                       # vrij
            {"timestamp": start + timedelta(minutes=3), "cap": 10.0},  # throttle vanaf min 3
            {"timestamp": start + timedelta(minutes=7), "cap": 20.0},  # weer vrij vanaf min 7
        ]
        out, excluded = apply_throttle_mask(df, records)
        assert excluded == 4  # minuten 3,4,5,6
        assert len(out) == 6

    def test_cap_persists_forward_fill(self):
        """Cap blijft gelden tot de volgende wijziging (forward-fill)."""
        df = self._minute_df(10)
        start = df.index[0]
        records = [{"timestamp": start + timedelta(minutes=3), "cap": 8.0}]
        out, excluded = apply_throttle_mask(df, records)
        assert excluded == 7  # minuten 3..9
        assert len(out) == 3

    def test_minutes_before_first_cap_kept(self):
        """Minuten vóór de eerste bekende cap-waarde gelden als vrij."""
        df = self._minute_df(10)
        start = df.index[0]
        records = [{"timestamp": start + timedelta(minutes=5), "cap": 10.0}]
        out, excluded = apply_throttle_mask(df, records)
        assert excluded == 5  # minuten 5..9; 0..4 behouden
        assert len(out) == 5
