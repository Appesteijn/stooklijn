"""Stooklijn / heating curve analysis (from notebook Cell 4).

Performs knee detection (piecewise linear fit) and max-envelope filtering
to determine heat pump performance at freezing temperatures.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.history import state_changes_during_period
from homeassistant.core import HomeAssistant

from ..const import (
    BIN_SIZE,
    DAYS_HISTORY,
    THROTTLE_CAP_FREE,
    KEEP_THRESHOLD,
    MIN_MODULATION_WATTS,
    MIN_POWER_FILTER,
    OUTLIER_STD_THRESHOLD,
)
from ..helpers import power_unit_factor
from .utils import (
    _date_label,
    MODE_HEATING,
    calc_r2,
    classify_heat_mode,
    robust_linear_fit,
    select_heating,
)

_LOGGER = logging.getLogger(__name__)

# Twee sensoren die dezelfde grootheid meten horen het eens te zijn. Wijkt een
# aanvullende bron gemiddeld meer dan dit af van de primaire bron op de minuten
# die ze delen, dan zit er een sprong in de samengevoegde reeks en zijn de fits
# die erop gebouwd worden verdacht. Per grootheid, want een afwijking van 1,0
# is groot in °C en verwaarloosbaar in W.
SOURCE_OFFSET_WARN_TEMP = 1.0    # °C
SOURCE_OFFSET_WARN_POWER = 250.0  # W

# Bovengrens op de vriescurve bij zacht weer; zie capacity_ceiling().
CEILING_MIN_HOURS = 10
CEILING_BAND = 0.10
CEILING_MARGIN = 1.25


@dataclass
class StooklijnResult:
    """Results from stooklijn analysis."""

    # Knee detection
    knee_temperature: float | None = None
    knee_power: float | None = None

    # Quatt stooklijn (right of knee, from recorder minute data)
    # This is the best estimate of what Quatt is currently doing.
    slope_api: float | None = None
    intercept_api: float | None = None
    balance_temp_api: float | None = None  # = -intercept_api / slope_api

    # Daily-based stooklijn (warm side, from daily API data — like notebook)
    slope_api_daily: float | None = None
    intercept_api_daily: float | None = None
    balance_temp_api_daily: float | None = None

    # Local stooklijn (left of knee, freezing performance)
    slope_local: float | None = None
    intercept_local: float | None = None
    r2_local: float | None = None
    # Wat de vriescurve als capaciteit mag zeggen: niet kouder dan het koudste
    # gemeten uur, en nooit minder dan de pomp daar aantoonbaar leverde. Zie
    # freezing_capacity().
    capacity_min_temp: float | None = None
    capacity_measured: list[list[float]] | None = None
    # Bovengrens voor de doorgetrokken lijn; zie capacity_ceiling().
    capacity_ceiling: float | None = None

    # Optimal stooklijn (from daily usage data)
    slope_optimal: float | None = None
    intercept_optimal: float | None = None
    r2_optimal: float | None = None
    balance_temp_optimal: float | None = None

    # Scatter data for dashboard (daily points)
    scatter_data: list[dict] | None = None

    # Hourly COP data for dashboard
    cop_scatter_data: list[dict] | None = None


def measured_capacity_steps(temps, powers) -> list[list[float]]:
    """De ondergrens die de gemeten uren aan de capaciteit opleggen.

    Een uur waarin de pomp bij T' gemiddeld P leverde, bewijst dat hij bij elke
    buitentemperatuur T >= T' minstens P kan (een lucht-waterpomp levert bij
    kouder weer niet meer). Een uur dat minder leverde, door ontdooien, stille
    modus, de ketel die meedeed of ons eigen waterplafond, bewijst niets en
    trekt de grens dus ook niet omlaag.

    Geeft een trap ``[[T, P], ...]`` oplopend in T en in P: alleen de punten
    waar het hoogste tot dan toe gemeten vermogen stijgt.
    """
    steps: list[list[float]] = []
    best = 0.0
    for t, p in sorted(zip(temps, powers)):
        if not (math.isfinite(t) and math.isfinite(p)):
            continue
        if p > best:
            best = float(p)
            steps.append([round(float(t), 2), round(best, 0)])
    return steps


def capacity_ceiling(powers) -> float | None:
    """Hoe ver de vriescurve bij zacht weer mag doorlopen (W), of None.

    De curve is een lijn door uren onder de knik. Doorgetrokken naar zacht weer
    groeit hij onbeperkt: op het testhuis 12 kW bij 9,6 °C, voor een Duo van
    ongeveer 9 kW (24-12-2026).

    Het hoogste gemeten uur is geen bruikbare grens. De uurdata bevat meetpieken
    (25 kW op hetzelfde huis), dus een vermogen telt pas als
    ``CEILING_MIN_HOURS`` uren er hooguit ``CEILING_BAND`` onder liggen. En
    gemeten is wat de pomp leverde, niet wat hij kan: zonder ruimte erboven
    leert het advies van zijn eigen plafond (zie ``cap_demand``). Daarom
    ``CEILING_MARGIN`` erbovenop; levert de pomp meer, dan schuift de grens mee.
    """
    p = np.asarray(powers, dtype=float)
    p = np.sort(p[np.isfinite(p) & (p > 0)])
    if len(p) < CEILING_MIN_HOURS:
        return None
    # Per uur: hoeveel uren liggen in [P·(1−band), P]?
    support = np.arange(1, len(p) + 1) - np.searchsorted(p, p * (1 - CEILING_BAND))
    confirmed = p[support >= CEILING_MIN_HOURS]
    if len(confirmed) == 0:
        return None
    return float(confirmed[-1] * CEILING_MARGIN)


def freezing_capacity(
    t_outdoor: float,
    slope: float | None,
    intercept: float | None,
    min_temp: float | None = None,
    measured: list[list[float]] | None = None,
    ceiling: float | None = None,
) -> float | None:
    """Wat de warmtepomp bij ``t_outdoor`` kan leveren, of None als onbekend.

    De vriescurve (``slope_local``/``intercept_local``) is een lijn door de
    bovenrand van uurgemiddelden onder de knik. Met een maand data zijn dat een
    handvol uren in een paar graden, en een steile lijn daardoor zakte bij vorst
    tot ver onder wat de pomp aantoonbaar deed (Tweakers 24-11-2026: 832 W/K,
    bij −3 °C 1,5 kW, nul bij −4,8 °C). Daarom:

    - een dalende lijn (capaciteit groeit bij kou) is een fit op te weinig data:
      None, liever geen plafond dan een verkeerd;
    - kouder dan het koudste gemeten uur geen lijn doortrekken: None;
    - nooit minder dan wat bij deze of een koudere temperatuur gemeten is
      (``measured_capacity_steps``);
    - bij zacht weer niet verder dan ``ceiling`` (``capacity_ceiling``).
    """
    if not isinstance(slope, (int, float)) or not isinstance(intercept, (int, float)):
        return None
    if slope <= 0:
        return None
    if min_temp is not None and t_outdoor < min_temp:
        return None
    capacity = float(slope * t_outdoor + intercept)
    if ceiling is not None:
        capacity = min(capacity, ceiling)
    for t, p in measured or ():
        if t > t_outdoor:
            break
        capacity = max(capacity, float(p))
    return capacity if capacity > 0 else None


def _filter_stable_hours(df: pd.DataFrame, power_col: str, temp_col: str) -> pd.DataFrame:
    """Filter hours where heat pump ran continuously (not partial hours).

    Removes hours with:
    - Very low power (< MIN_POWER_FILTER)
    - Large power variations (potential defrost cycles or on/off switching)

    Args:
        df: DataFrame with hourly data
        power_col: Name of power column
        temp_col: Name of temperature column

    Returns:
        Filtered DataFrame with stable operation hours
    """
    if df.empty or power_col not in df.columns or temp_col not in df.columns:
        return df

    # Filter minimum power
    df_filtered = df[df[power_col] >= MIN_POWER_FILTER].copy()

    if len(df_filtered) < 10:
        return df_filtered

    # Calculate rolling statistics to identify stable periods
    # Use 3-hour window to detect stability
    df_filtered["power_rolling_std"] = (
        df_filtered[power_col].rolling(window=3, center=True, min_periods=1).std()
    )

    # Keep hours where power is relatively stable
    # Threshold: std dev should be < 20% of mean power
    mean_power = df_filtered[power_col].mean()
    stability_threshold = mean_power * 0.20

    df_stable = df_filtered[
        df_filtered["power_rolling_std"] < stability_threshold
    ].copy()

    # Drop the helper column
    df_stable = df_stable.drop(columns=["power_rolling_std"])

    _LOGGER.debug(
        "Filtered stable hours: %d → %d (removed %d unstable)",
        len(df_filtered),
        len(df_stable),
        len(df_filtered) - len(df_stable),
    )

    return df_stable


def _find_knee_by_grid_search(
    x_data: np.ndarray,
    y_data: np.ndarray,
    temp_min: float = -4.0,
    temp_max: float = 4.0,
    step: float = 0.25,
    min_points_per_segment: int = 5,
) -> tuple[float | None, float | None]:
    """Find knee temperature using exhaustive grid search over candidate splits.

    Evaluates all candidate knee temperatures on a grid and picks the split
    with the lowest total residual. Unlike curve_fit, this avoids local minima
    because every candidate is evaluated — not just a path from one starting point.

    Physical constraints enforced:
    1. Warm-side slope must be negative (power decreases as temp rises above knee).
    2. Cold-side slope must be substantially flatter than the warm-side slope.
       A real knee has a near-flat cold side (HP at max capacity) and a steeply
       falling warm side (HP modulating).  If both sides have similar slopes the
       data is closer to a straight line than a knee.

    Returns:
        Tuple of (knee_temp, knee_power), or (None, None) if no valid knee found.
    """
    candidates = np.arange(temp_min, temp_max + step / 2, step)
    best_temp = None
    best_power = None
    best_mse = np.inf

    for knee_t in candidates:
        left_mask = x_data < knee_t
        right_mask = x_data >= knee_t

        if left_mask.sum() < min_points_per_segment or right_mask.sum() < min_points_per_segment:
            continue

        x_left, y_left = x_data[left_mask], y_data[left_mask]
        x_right, y_right = x_data[right_mask], y_data[right_mask]

        try:
            slope_l, intercept_l = np.polyfit(x_left, y_left, 1)
            slope_r, intercept_r = np.polyfit(x_right, y_right, 1)
        except (np.linalg.LinAlgError, ValueError):
            continue

        # Physical constraint 1: warm-side slope must be negative.
        if slope_r >= 0:
            continue

        # Physical constraint 2: cold-side must be substantially flatter than
        # warm-side.  Reject splits where the cold side is more than 75 % as
        # steep as the warm side — that pattern is a gradual slope, not a knee.
        # (Factor 0.75 is permissive enough for noisy minute-level data while
        # still rejecting near-straight-line splits.)
        if slope_l < 0 and abs(slope_l) > abs(slope_r) * 0.75:
            continue

        pred_left = slope_l * x_left + intercept_l
        pred_right = slope_r * x_right + intercept_r

        # MSE normalised by total points so no segment can dominate by being
        # artificially tiny (a tiny cold-side segment always fits well; using
        # per-segment mean would favour putting the knee at the extreme cold end).
        mse = (
            np.sum((y_left - pred_left) ** 2) + np.sum((y_right - pred_right) ** 2)
        ) / (left_mask.sum() + right_mask.sum())

        if mse < best_mse:
            best_mse = mse
            best_temp = float(knee_t)
            power_at_knee = (
                slope_l * knee_t + intercept_l + slope_r * knee_t + intercept_r
            ) / 2
            best_power = float(power_at_knee)

    return best_temp, best_power


def _perform_knee_detection_quatt(df_hourly: pd.DataFrame) -> tuple[float | None, float | None]:
    """Perform knee detection using Quatt hourly data.

    Uses all available Quatt hourly data (not just last 10 days) for more
    reliable knee detection. Filters out partial hours and defrosts.

    Note: Only returns knee point. The Quatt stooklijn slope is calculated
    separately from HA recorder minute-level data (more accurate than
    hourly averages from the API).

    Args:
        df_hourly: Quatt insights hourly data with hpHeat and temperatureOutside

    Returns:
        Tuple of (knee_temp, knee_power)
    """
    if df_hourly is None or df_hourly.empty:
        return None, None

    if "hpHeat" not in df_hourly.columns or "temperatureOutside" not in df_hourly.columns:
        return None, None

    # Prepare data
    df_prep = df_hourly[
        (df_hourly["hpHeat"].notna()) & (df_hourly["temperatureOutside"].notna())
    ].copy()

    if df_prep.empty:
        return None, None

    # Filter for stable operation hours (removes partial hours and defrosts).
    df_stable = _filter_stable_hours(df_prep, "hpHeat", "temperatureOutside")

    if len(df_stable) < 20:  # Need enough data points
        _LOGGER.warning(
            "Not enough envelope hours for knee detection (%d < 20)", len(df_stable)
        )
        return None, None

    x_data = df_stable["temperatureOutside"].values
    y_data = df_stable["hpHeat"].values

    knee_temp, knee_power = _find_knee_by_grid_search(x_data, y_data)

    if knee_temp is None:
        _LOGGER.warning(
            "Grid search knee detection found no valid knee in range [-4, +4]°C "
            "(%d stable hours, temp range %.1f–%.1f°C)",
            len(df_stable),
            x_data.min(),
            x_data.max(),
        )
        return None, None

    _LOGGER.info(
        "Knee detection (Quatt): %.2f°C, %d W (from %d stable hours)",
        knee_temp,
        knee_power,
        len(df_stable),
    )

    return knee_temp, knee_power


def extract_knee_points_from_hourly(
    df_hourly: pd.DataFrame,
    min_power: float = MIN_POWER_FILTER,
    max_temp: float = 10.0,
) -> dict[str, list[list[float]]]:
    """Extract cold-weather knee points from Quatt API hourly data, grouped by date.

    Equivalent to extract_knee_points_from_recorder but works on df_hourly
    (columns: hpHeat, temperatureOutside, DatetimeIndex).  Used to backfill
    the KneeDataStore for historical cold periods that were never in the
    recorder window.

    Note: hourly API data includes defrost-cycle dilution (unlike recorder
    minute data), but is the only source for cold periods before the
    integration was installed.

    Returns:
        Dict mapping YYYY-MM-DD → list of [temp, power] pairs.
    """
    if df_hourly is None or df_hourly.empty:
        return {}
    if "hpHeat" not in df_hourly.columns or "temperatureOutside" not in df_hourly.columns:
        return {}

    mask = (df_hourly["hpHeat"] >= min_power) & (df_hourly["temperatureOutside"] < max_temp)
    active = df_hourly[mask][["temperatureOutside", "hpHeat"]].copy().dropna()

    if active.empty:
        return {}

    today_str = datetime.now().strftime("%Y-%m-%d")
    result: dict[str, list[list[float]]] = {}
    for ts, row in active.iterrows():
        date_str = ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
        if date_str >= today_str:
            continue
        if date_str not in result:
            result[date_str] = []
        result[date_str].append(
            [round(float(row["temperatureOutside"]), 1), round(float(row["hpHeat"]), 0)]
        )

    return result


def extract_knee_points_from_recorder(
    df_ha_merged: pd.DataFrame,
    min_power: float = MIN_POWER_FILTER,
    max_temp: float = 10.0,
) -> dict[str, list[list[float]]]:
    """Extract hourly-resampled filtered points from recorder data, grouped by date.

    Filters to active HP minutes (power >= min_power) and cold temperatures
    (temp < max_temp), then resamples to 1-hour averages.  This reduces
    storage from ~500 raw minutes to ~8 hourly values per day while keeping
    enough resolution for knee detection.

    Only complete days are returned (today is excluded because the day is still
    in progress and the hourly average may be unrepresentative).

    Returns:
        Dict mapping YYYY-MM-DD → list of [temp, power] pairs (hourly averages).
    """
    if df_ha_merged is None or df_ha_merged.empty:
        return {}

    mask = (df_ha_merged["power"] >= min_power) & (df_ha_merged["temp"] < max_temp)
    active = df_ha_merged[mask].copy()

    if active.empty:
        return {}

    if not isinstance(active.index, pd.DatetimeIndex):
        active.index = pd.to_datetime(active.index)

    hourly = active[["temp", "power"]].resample("1h").mean().dropna()
    if hourly.empty:
        return {}

    today_str = datetime.now().strftime("%Y-%m-%d")
    result: dict[str, list[list[float]]] = {}
    for ts, row in hourly.iterrows():
        date_str = ts.strftime("%Y-%m-%d")
        if date_str >= today_str:
            continue
        if date_str not in result:
            result[date_str] = []
        result[date_str].append(
            [round(float(row["temp"]), 1), round(float(row["power"]), 0)]
        )

    return result


def states_to_minute_series(states, column: str) -> pd.Series | None:
    """Condense recorder states into a minute-indexed series of floats.

    Non-numeric states (``unknown``, ``unavailable``) are dropped rather than
    interpolated: a gap has to stay visible as a gap, otherwise
    :func:`coalesce_series` cannot tell where a second source needs to fill in.

    Power arrives in W whatever the sensor reports (kW, MW): the fits are in
    W, and a heat pump integration other than Quatt may well measure in kW.

    Returns ``None`` when nothing numeric survives.
    """
    records = []
    for s in states or []:
        try:
            ts = s.last_changed
            if ts.tzinfo is not None:
                ts = ts.replace(tzinfo=None)
            attrs = getattr(s, "attributes", None) or {}
            factor = power_unit_factor(attrs.get("unit_of_measurement"))
            records.append({"timestamp": ts, column: float(s.state) * factor})
        except (ValueError, TypeError):
            continue

    if not records:
        return None

    df = pd.DataFrame(records)
    df["timestamp"] = pd.to_datetime(df["timestamp"]).dt.floor("min")
    return df.groupby("timestamp")[column].median()


def coalesce_series(
    sources: list[tuple[str, pd.Series | None]],
) -> tuple[pd.Series | None, dict]:
    """Stitch several recorder series for the same quantity into one.

    The first source is authoritative: later sources only fill minutes the
    earlier ones left empty. That keeps a source switch halfway through the
    analysis window from silently cutting the series in half — the case that
    matters here is a Quatt-cloud sensor going ``unavailable`` while the
    OpenQuatt sensor for the same physical measurement keeps recording.

    Pure helper (no HA dependencies) so it can be unit-tested directly.

    Args:
        sources: ``(entity_id, series)`` pairs, most-preferred first. Minute-
            indexed series as produced by :func:`states_to_minute_series`;
            ``None`` entries are skipped.

    Returns ``(combined_series, stats)`` with two separate maps:

    - ``stats["sources"]``: per entity that actually supplied minutes, how many.
      Only contributors appear here — this is what "was er gestitcht?" answers.
    - ``stats["offsets"]``: per secondary source, the mean difference with the
      primary on the minutes they share. Computed for *every* source that
      overlaps, contributor or not: a source that runs the whole window
      alongside the primary contributes nothing yet is the most informative
      calibration check there is. Two sensors measuring the same thing should
      agree; a large offset means a stitch would introduce a step.
    """
    combined: pd.Series | None = None
    primary: pd.Series | None = None
    stats: dict = {"sources": {}, "offsets": {}}

    for entity_id, series in sources:
        if series is None or series.empty:
            continue

        if combined is None:
            combined = series.copy()
            primary = series
            stats["sources"][entity_id] = int(series.notna().sum())
            continue

        overlap = primary.index.intersection(series.index)
        if len(overlap) > 0:
            delta = (series.loc[overlap] - primary.loc[overlap]).mean()
            if pd.notna(delta):
                stats["offsets"][entity_id] = round(float(delta), 3)

        filled_before = int(combined.notna().sum())
        combined = combined.combine_first(series)
        contributed = int(combined.notna().sum()) - filled_before
        if contributed > 0:
            stats["sources"][entity_id] = contributed

    return combined, stats


async def async_fetch_live_history(
    hass: HomeAssistant,
    temp_entities: list[str],
    power_entities: str | list[str],
    days: int = DAYS_HISTORY,
    throttle_entity: str | None = None,
) -> pd.DataFrame | None:
    """Fetch recent temperature and power history from HA recorder.

    Both ``temp_entities`` and ``power_entities`` are candidate lists in order
    of preference — see :func:`coalesce_series` for how they are stitched. A
    bare string is accepted for ``power_entities`` for backwards compatibility.

    When ``throttle_entity`` is set (any external cap helper, e.g. a tariff-driven one)
    the minutes during which an external controller throttled the heat pump
    (cap < THROTTLE_CAP_FREE) are dropped: while throttled the pump does not
    follow its natural heating curve, so those samples would pollute the knee,
    stooklijn and heat-loss fits. The number of excluded minutes is stored on
    ``df.attrs["throttle_excluded_minutes"]``.

    Which entity supplied how many minutes ends up on
    ``df.attrs["temp_sources"]`` / ``df.attrs["power_sources"]``, with any
    calibration offset between sources on ``df.attrs["source_offsets"]``.
    """
    from homeassistant.util import dt as dt_util

    end_dt = dt_util.utcnow()
    start_dt = end_dt - timedelta(days=days)

    if isinstance(power_entities, str):
        power_entities = [power_entities]

    def _fetch_entity_states(entity_id):
        """Fetch states for a single entity from recorder."""
        return state_changes_during_period(
            hass,
            start_dt,
            end_dt,
            entity_id,
        )

    async def _fetch_series(entity_ids, column: str):
        """Fetch every candidate and stitch them into one series."""
        collected = []
        for entity_id in entity_ids or []:
            if not entity_id:
                continue
            states = await get_instance(hass).async_add_executor_job(
                _fetch_entity_states, entity_id
            )
            collected.append(
                (entity_id, states_to_minute_series(states.get(entity_id, []), column))
            )
        return coalesce_series(collected)

    df_temp, temp_stats = await _fetch_series(temp_entities, "temp")
    df_power, power_stats = await _fetch_series(power_entities, "power")

    if df_temp is None or df_power is None:
        _LOGGER.warning(
            "Could not find temperature or power data (temp=%s, power=%s)",
            df_temp is not None,
            df_power is not None,
        )
        return None

    _LOGGER.info(
        "Live history sources — temperature: %s, power: %s",
        temp_stats["sources"],
        power_stats["sources"],
    )

    source_offsets: dict[str, float] = {}
    for stats, unit, warn_at in (
        (temp_stats, "°C", SOURCE_OFFSET_WARN_TEMP),
        (power_stats, "W", SOURCE_OFFSET_WARN_POWER),
    ):
        for entity_id, offset in stats["offsets"].items():
            source_offsets[entity_id] = offset
            # Alleen waarschuwen als deze bron ook echt minuten heeft geleverd:
            # zonder bijdrage zit er geen sprong in de reeks en is het verschil
            # puur informatief.
            if abs(offset) >= warn_at and entity_id in stats["sources"]:
                _LOGGER.warning(
                    "Source '%s' differs from the primary source by %.2f %s on "
                    "average where they overlap; the stitched series has a step "
                    "in it and the fits built on it may be off",
                    entity_id,
                    offset,
                    unit,
                )

    # Merge on timestamp
    merged = pd.merge(df_temp, df_power, left_index=True, right_index=True, how="inner")
    _LOGGER.info("Merged live history: %d aligned data points", len(merged))

    # Exclude minutes during which an external controller throttled
    # the heat pump — those samples don't reflect the natural heating curve.
    merged.attrs["throttle_excluded_minutes"] = 0
    if throttle_entity:
        cap_states = await get_instance(hass).async_add_executor_job(
            _fetch_entity_states, throttle_entity
        )
        cap_records = []
        for s in cap_states.get(throttle_entity, []):
            try:
                ts = s.last_changed
                if ts.tzinfo is not None:
                    ts = ts.replace(tzinfo=None)
                cap_records.append({"timestamp": ts, "cap": float(s.state)})
            except (ValueError, TypeError):
                continue  # unknown/unavailable → treat as not throttled

        merged, excluded = apply_throttle_mask(merged, cap_records)
        if excluded:
            _LOGGER.info(
                "EOS throttle (%s): excluded %d throttled minutes from analysis",
                throttle_entity, excluded,
            )
        merged.attrs["throttle_excluded_minutes"] = excluded

    # Pas hier zetten, niet vóór de throttle-mask: die geeft een nieuw frame
    # terug en pandas garandeert niet dat ``attrs`` een boolean-index overleeft.
    merged.attrs["temp_sources"] = temp_stats["sources"]
    merged.attrs["power_sources"] = power_stats["sources"]
    merged.attrs["source_offsets"] = source_offsets

    return merged


def apply_throttle_mask(
    merged: pd.DataFrame,
    cap_records: list[dict],
    free_cap: float = THROTTLE_CAP_FREE,
) -> tuple[pd.DataFrame, int]:
    """Drop minutes during which the external HP cap was below ``free_cap``.

    Pure helper (no HA dependencies) so it can be unit-tested directly.

    Args:
        merged: minute-indexed analysis frame (DatetimeIndex).
        cap_records: list of ``{"timestamp": datetime, "cap": float}`` — the
            external cap state changes from the configured throttle entity.
        free_cap: cap value that means "no throttling"; below it = throttled.

    Returns ``(filtered_frame, excluded_minute_count)``. The cap is forward-filled
    onto every analysis minute (it persists until the next change); minutes before
    the first known cap value are treated as free (kept).
    """
    if not cap_records:
        return merged, 0

    df_cap = pd.DataFrame(cap_records)
    df_cap["timestamp"] = pd.to_datetime(df_cap["timestamp"]).dt.floor("min")
    cap_series = df_cap.groupby("timestamp")["cap"].last()
    cap_aligned = (
        cap_series.reindex(cap_series.index.union(merged.index))
        .sort_index()
        .ffill()
        .reindex(merged.index)
    )
    throttled = (cap_aligned < free_cap).fillna(False)
    excluded = int(throttled.sum())
    if excluded:
        merged = merged[~throttled.values]
    return merged, excluded


def calculate_stooklijn(
    df_ha_merged: pd.DataFrame | None,
    df_hourly: pd.DataFrame | None,
    df_daily: pd.DataFrame | None,
    df_knee_history: pd.DataFrame | None = None,
    best_knee_temp: float | None = None,
    min_modulation_w: float = MIN_MODULATION_WATTS,
) -> StooklijnResult:
    """Run the full stooklijn analysis.

    Args:
        df_ha_merged: Live history data (temp + power), for knee detection
        df_hourly: Quatt insights hourly data, for envelope analysis
        df_daily: Quatt insights daily data, for optimal stooklijn
        df_knee_history: Historical knee data from KneeDataStore (optional).
            When provided, combined with df_ha_merged so cold-weather data
            from previous winters strengthens the knee detection.
        best_knee_temp: Coldest knee temperature ever reliably detected.
            When the fresh detection is warmer than this value it is clamped
            back to it — the knee is a physical HP capacity property that can
            only move colder as more data is collected, so warmer detections
            are seasonal drift (mild weather → no cold anchor points).
        min_modulation_w: Lowest heat output of the heat pump (W). Days on
            which the house needs less run at that minimum and are left out
            of the daily regression. 2000 W for a Quatt; set in the options
            for another heat pump.
    """
    result = StooklijnResult()
    dynamic_min_temp = -0.5  # fallback

    # =========================================================
    # STEP 1: Knee detection (piecewise linear fit)
    # =========================================================
    # Priority: HA recorder minute-level data first, Quatt hourly as fallback.
    #
    # Why recorder is preferred:
    #   Quatt hourly averages mix active HP operation with defrost cycles within
    #   the same hour.  At cold temperatures a 15-minute defrost per hour lowers
    #   the average by ~25 %, making the cold-side data look systematically
    #   weaker than the warm side.  This biases the detected knee toward warmer
    #   temperatures (~3 °C instead of ~1.75 °C on real data).
    #
    #   Recorder minute-level data has no such bias: each minute at defrost power
    #   (< MIN_POWER_FILTER) is individually excluded, leaving only true high-power
    #   minutes regardless of temperature.
    #
    # Why Quatt is the fallback:
    #   The recorder only covers the last DAYS_HISTORY days.  During a mild spell
    #   (all days > 4 °C) there may be no data below the knee and detection fails.
    #   Quatt data spans months and always covers at least one cold period.
    knee_detected = False

    # --- Primary: HA recorder minute-level data (+ historical store) ---
    if df_ha_merged is not None and not df_ha_merged.empty:
        _LOGGER.info("Attempting knee detection with recorder minute-level data...")
        valid_mask = (df_ha_merged["power"] >= MIN_POWER_FILTER) & (df_ha_merged["temp"] < 10.0)
        df_fit_current = df_ha_merged[valid_mask][["temp", "power"]].copy()

        # Merge with historical knee data from previous analyses so that
        # cold-weather data from earlier winters is included even when the
        # recent 30-day window happens to be mild.
        # Both datasets are filtered to temp < 10°C so mild-weather modulation
        # data cannot bias the knee toward warmer temperatures.
        df_fit = df_fit_current
        if df_knee_history is not None and not df_knee_history.empty:
            df_fit = pd.concat([df_fit, df_knee_history], ignore_index=True)
            _LOGGER.info(
                "Knee detection: %d recorder + %d KneeDataStore points",
                len(df_fit_current),
                len(df_knee_history),
            )


        if not df_fit.empty and len(df_fit) > 10:
            x_data = df_fit["temp"].values
            y_data = df_fit["power"].values

            knee_temp, knee_power = _find_knee_by_grid_search(x_data, y_data)

            if knee_temp is not None:
                dynamic_min_temp = knee_temp
                result.knee_temperature = knee_temp
                result.knee_power = knee_power

                _LOGGER.info(
                    "Knee detected (recorder+KneeStore+API): %.2f°C, %d W (%d points total)",
                    result.knee_temperature,
                    result.knee_power,
                    len(df_fit),
                )
                knee_detected = True
            else:
                _LOGGER.info(
                    "Recorder knee detection found no valid knee "
                    "(temp range %.1f–%.1f°C, %d active points) — "
                    "will try Quatt hourly data",
                    x_data.min(),
                    x_data.max(),
                    len(df_fit),
                )

    # --- Fallback: Quatt hourly data (longer history, but defrost-diluted) ---
    if not knee_detected and df_hourly is not None and not df_hourly.empty:
        _LOGGER.info(
            "Falling back to Quatt hourly data for knee detection "
            "(recorder data insufficient)..."
        )
        knee_temp, knee_power = _perform_knee_detection_quatt(df_hourly)

        if knee_temp is not None:
            dynamic_min_temp = knee_temp
            result.knee_temperature = knee_temp
            result.knee_power = knee_power
            knee_detected = True

    if not knee_detected:
        _LOGGER.warning(
            "Knee detection failed with both recorder and Quatt data. "
            "Using fallback temperature: %.2f°C",
            dynamic_min_temp,
        )

    # Clamp: the knee can only move colder over time. Any warmer detection is
    # seasonal drift (e.g. April: 30-day recorder window has no cold data, so
    # the grid search settles on a mild-weather elbow). By clamping to the
    # stored best, both the reported knee AND the downstream warm-side
    # regression split (dynamic_min_temp) use the physically correct value.
    if knee_detected and best_knee_temp is not None:
        if result.knee_temperature is not None and result.knee_temperature > best_knee_temp:
            _LOGGER.info(
                "Knee clamp: detected %.2f°C > best %.2f°C — using frozen value",
                result.knee_temperature,
                best_knee_temp,
            )
            result.knee_temperature = float(best_knee_temp)
            dynamic_min_temp = float(best_knee_temp)

    # =========================================================
    # STEP 1b: Quatt stooklijn estimation from recorder data
    # =========================================================
    # Use HA recorder minute-level data (not Quatt hourly averages) to
    # estimate the current Quatt stooklijn. Minute-level data correctly
    # captures instantaneous power, avoiding the problem where hourly
    # averages of partial operation pass the power filter.
    if df_ha_merged is not None and not df_ha_merged.empty:
        valid_mask = df_ha_merged["power"] >= MIN_POWER_FILTER
        df_fit = df_ha_merged[valid_mask].copy()

        df_right = df_fit[df_fit["temp"] >= dynamic_min_temp][["temp", "power"]]

        # Augment the warm-side data with cold-weather points from the
        # KneeDataStore (hourly averages, up to 3 years back).  When the
        # 30-day live window covers only mild weather the regression would
        # otherwise have no cold anchor, causing the slope to collapse.
        # The store already filters to power >= MIN_POWER_FILTER and
        # temp < 10°C so only genuine active-HP, cold-weather hours are added.
        if df_knee_history is not None and not df_knee_history.empty:
            knee_hist_right = df_knee_history[
                df_knee_history["temp"] >= dynamic_min_temp
            ][["temp", "power"]]
            if not knee_hist_right.empty:
                df_right = pd.concat(
                    [df_right, knee_hist_right], ignore_index=True
                )
                _LOGGER.info(
                    "Warm-side regression: augmented with %d historical "
                    "cold-weather points from KneeDataStore",
                    len(knee_hist_right),
                )

        if len(df_right) > 1:
            # Bin by 1°C intervals and take the median per bin so that every
            # temperature degree weighs equally in the regression.  Without
            # binning, thousands of mild-spring minutes swamp the handful of
            # cold-winter KneeDataStore hours and flatten the slope to the
            # point where the balance temperature ends up above 20°C.
            bin_edges = np.arange(
                np.floor(df_right["temp"].min()),
                np.ceil(df_right["temp"].max()) + 1.5,
                1.0,
            )
            df_right["_bin"] = pd.cut(df_right["temp"], bins=bin_edges)
            df_binned = (
                df_right.groupby("_bin", observed=True)[["temp", "power"]]
                .median()
                .dropna()
                .reset_index(drop=True)
            )
            df_right = df_right.drop(columns="_bin")

            x_all = df_binned["temp"].values
            y_all = df_binned["power"].values

            slope, intercept, inlier_mask = robust_linear_fit(x_all, y_all)
            x_fit = x_all[inlier_mask]
            result.slope_api = float(slope)
            result.intercept_api = float(intercept)
            if slope != 0:
                result.balance_temp_api = float(-intercept / slope)
            _LOGGER.info(
                "Quatt stooklijn estimated from recorder: slope=%.1f W/°C, "
                "intercept=%.0f W, zero at %.1f°C (%d bins from %d raw points)",
                slope,
                intercept,
                -intercept / slope if slope != 0 else float("inf"),
                len(x_fit),
                len(df_right),
            )

    # =========================================================
    # STEP 2: Max-envelope analysis (freezing performance)
    # =========================================================
    if df_hourly is not None and not df_hourly.empty:
        if "hpHeat" in df_hourly.columns and "temperatureOutside" in df_hourly.columns:
            df_filtered = df_hourly[
                (df_hourly["hpHeat"] > 100)
                & (df_hourly["temperatureOutside"] < dynamic_min_temp)
                & (df_hourly["temperatureOutside"].notna())
            ].copy()

            if len(df_filtered) > 5:
                x = df_filtered["temperatureOutside"].values
                y = df_filtered["hpHeat"].values

                # Pre-envelope outlier removal (z-score)
                _, _, env_inlier_mask = robust_linear_fit(x, y)
                df_clean = df_filtered[env_inlier_mask].copy()

                # Na de uitbijterfilter: een meetfout van 20 kW mag de
                # ondergrens niet optillen.
                result.capacity_min_temp = float(df_clean["temperatureOutside"].min())
                result.capacity_measured = measured_capacity_steps(
                    df_clean["temperatureOutside"].values, df_clean["hpHeat"].values
                )

                # Over alle uren, ook boven de knik: daar levert de pomp het meest.
                result.capacity_ceiling = capacity_ceiling(df_hourly["hpHeat"].values)

                # Max-envelope filter
                df_clean["temp_bin"] = (
                    df_clean["temperatureOutside"] / BIN_SIZE
                ).round() * BIN_SIZE
                df_clean["max_in_bin"] = df_clean.groupby("temp_bin")[
                    "hpHeat"
                ].transform("max")
                mask_env = df_clean["hpHeat"] >= (
                    df_clean["max_in_bin"] * KEEP_THRESHOLD
                )
                df_envelope = df_clean[mask_env]

                if len(df_envelope) > 1:
                    x_env = df_envelope["temperatureOutside"].values
                    y_env = df_envelope["hpHeat"].values
                    slope, intercept = np.polyfit(x_env, y_env, 1)
                    r2 = calc_r2(y_env, slope * x_env + intercept)

                    result.slope_local = float(slope)
                    result.intercept_local = float(intercept)
                    result.r2_local = float(r2)

    # =========================================================
    # STEP 3: Optimal stooklijn from daily usage pattern
    # =========================================================
    if df_daily is not None and not df_daily.empty:
        cols_needed = ["avg_temperatureOutside", "totalHeatPerHour"]
        if all(c in df_daily.columns for c in cols_needed):
            plot_data = df_daily[cols_needed].replace(
                [np.inf, -np.inf], np.nan
            ).dropna()

            # Filter out non-heating days (summer/cooling) for regression
            heating_data = select_heating(plot_data)

            if len(heating_data) > 5:
                x_all = heating_data["avg_temperatureOutside"].values
                y_all = heating_data["totalHeatPerHour"].values

                # Two-pass outlier removal (same approach as heat_loss.py):
                # first-pass regression identifies anomalous days (e.g. test
                # runs at unusual setpoints) so the final fit is not skewed.
                # Scatter data still shows all valid heating days (not just inliers).
                slope, intercept, inlier_mask = robust_linear_fit(x_all, y_all)

                x = x_all[inlier_mask]
                y = y_all[inlier_mask]
                r2 = calc_r2(y, slope * x + intercept)

                result.slope_optimal = float(slope)
                result.intercept_optimal = float(intercept)
                result.r2_optimal = float(r2)
                if slope != 0:
                    result.balance_temp_optimal = float(-intercept / slope)

                # Build scatter data for dashboard (only heating days)
                scatter = []
                for _, row in heating_data.iterrows():
                    cop_val = None
                    if "averageCOP" in df_daily.columns:
                        idx = row.name if hasattr(row, "name") else None
                        if idx is not None and idx in df_daily.index:
                            cop_val = df_daily.loc[idx, "averageCOP"]
                            if pd.notna(cop_val):
                                cop_val = float(cop_val)
                            else:
                                cop_val = None
                    scatter.append(
                        {
                            "temp": round(float(row["avg_temperatureOutside"]), 1),
                            "heat": round(float(row["totalHeatPerHour"]), 0),
                            "cop": cop_val,
                        }
                    )
                result.scatter_data = scatter

        # =========================================================
        # STEP 3b: Daily-based Quatt stooklijn estimation
        # =========================================================
        # Done after Step 3 so we can use slope_optimal/intercept_optimal to
        # determine the upper temperature cutoff: days where the house heat
        # demand (from the optimal stooklijn) would fall below Quatt's minimum
        # modulation power are excluded, because on those days Quatt runs at
        # minimum and delivers more heat than needed — biasing the regression
        # toward a higher x-intercept (balance temperature).
        cols_needed_daily = ["avg_temperatureOutside", "totalHeatPerHour"]
        if all(c in df_daily.columns for c in cols_needed_daily):
            # Upper cutoff: temperature where house demand < min_modulation_w
            # (the lowest the heat pump can deliver; 2000 W for a Quatt).
            t_max_valid = 19.0  # default: no meaningful cutoff
            if result.slope_optimal and result.intercept_optimal and result.slope_optimal != 0:
                t_cutoff = (min_modulation_w - result.intercept_optimal) / result.slope_optimal
                if t_cutoff < t_max_valid:
                    t_max_valid = float(t_cutoff)
                    _LOGGER.info(
                        "Daily Quatt regression: upper cutoff %.1f°C "
                        "(house demand < %d W above this temp)",
                        t_max_valid,
                        min_modulation_w,
                    )

            df_warm = df_daily[
                (df_daily["avg_temperatureOutside"] >= dynamic_min_temp)
                & (df_daily["avg_temperatureOutside"] <= t_max_valid)
                & (classify_heat_mode(df_daily["totalHeatPerHour"]) == MODE_HEATING)
            ][cols_needed_daily].dropna()
            if len(df_warm) > 1:
                x_d = df_warm["avg_temperatureOutside"].values
                y_d = df_warm["totalHeatPerHour"].values
                slope_d, intercept_d = np.polyfit(x_d, y_d, 1)
                result.slope_api_daily = float(slope_d)
                result.intercept_api_daily = float(intercept_d)
                if slope_d != 0:
                    result.balance_temp_api_daily = float(-intercept_d / slope_d)
                    _LOGGER.info(
                        "Daily-based Quatt stooklijn: slope=%.1f W/°C, "
                        "zero at %.1f°C (%d days, temp %.1f–%.1f°C)",
                        slope_d,
                        result.balance_temp_api_daily,
                        len(df_warm),
                        x_d.min(),
                        x_d.max(),
                    )

        # Build COP scatter data (only heating days with valid COP)
        if "averageCOP" in df_daily.columns and "avg_temperatureOutside" in df_daily.columns:
            cop_data = df_daily[["avg_temperatureOutside", "averageCOP"]].replace(
                [np.inf, -np.inf], np.nan
            ).dropna()
            # Filter: only days with meaningful COP (heating days)
            cop_data = cop_data[cop_data["averageCOP"] > 0]
            if "totalHeatPerHour" in df_daily.columns:
                valid_idx = classify_heat_mode(df_daily["totalHeatPerHour"]) == MODE_HEATING
                cop_data = cop_data[cop_data.index.isin(df_daily[valid_idx].index)]
            # Met datum: de grafiek kleurt de laatste stookdagen hieruit. Niet
            # uit cop_prestatie.stookdagen, want daar staan alleen dagen die de
            # bevroren norm kan scoren; een dag kouder dan de norm valt weg
            # (Tweakers 07-12-2026: oranje bleef op 02–04-12 bij 6,5–7 °C).
            result.cop_scatter_data = [
                {
                    "date": _date_label(idx),
                    "temp": round(float(row["avg_temperatureOutside"]), 1),
                    "cop": round(float(row["averageCOP"]), 2),
                }
                for idx, row in cop_data.iterrows()
            ]

    return result
