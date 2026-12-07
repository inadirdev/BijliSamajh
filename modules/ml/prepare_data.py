"""Load and prepare a single household-consumption time series."""

import re

import numpy as np
import pandas as pd

CONSUMPTION_CANDIDATES = {
    "consumption", "consumption_kw", "consumption_kwh", "usage", "usage_kw",
    "usage_kwh", "energy", "energy_kwh", "units", "units_kwh", "power",
    "power_kw", "usage_kw_mean",
}
TIMESTAMP_CANDIDATES = {"timestamp", "datetime", "date", "time"}
LABEL_CANDIDATES = {"label", "is_anomaly", "outlier", "ground_truth", "anomaly_label", "anomaly"}
FEATURE_COLUMNS = ("consumption", "rolling_mean", "rolling_std")


def _normalized_name(value):
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def _find_column(columns, candidates):
    matches = [column for column in columns if _normalized_name(column) in candidates]
    if len(matches) > 1:
        raise ValueError(f"Multiple candidate columns matched {sorted(candidates)}; select a column explicitly.")
    return matches[0] if matches else None


def load_dataset(dataset_path):
    if not str(dataset_path).lower().endswith(".csv"):
        raise ValueError("The experiment currently accepts a CSV dataset.")
    try:
        frame = pd.read_csv(dataset_path)
    except (OSError, pd.errors.ParserError, UnicodeError) as error:
        raise ValueError(f"Could not read the CSV dataset: {error}") from error
    if frame.empty:
        raise ValueError("The dataset contains no rows.")
    return frame


def inspect_dataset(dataframe):
    """Return a compact schema and data-quality summary for a raw frame."""
    return {
        "source_rows": int(len(dataframe)),
        "columns": [str(column) for column in dataframe.columns],
        "dtypes": {str(column): str(dtype) for column, dtype in dataframe.dtypes.items()},
        "missing_values_by_column": {
            str(column): int(count) for column, count in dataframe.isna().sum().items()
        },
    }


def _as_timedelta(value, name):
    try:
        interval = pd.Timedelta(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be a valid positive time interval.") from error
    if pd.isna(interval) or interval <= pd.Timedelta(0):
        raise ValueError(f"{name} must be a valid positive time interval.")
    return interval


def _gap_summary(timestamps, expected_interval):
    if timestamps is None or len(timestamps) < 2:
        return {"expected_interval_seconds": expected_interval.total_seconds() if expected_interval else None,
                "gap_count": 0, "substantial_gap_count": 0, "missing_intervals": 0, "gaps": []}
    deltas = timestamps.diff()
    gap_positions = np.flatnonzero((deltas > expected_interval).fillna(False).to_numpy())
    gaps = []
    for position in gap_positions:
        duration = deltas.iloc[position]
        intervals_between = int(duration // expected_interval)
        missing_intervals = max(intervals_between - 1, 0)
        off_cadence = duration - expected_interval * intervals_between
        gaps.append({
            "from": timestamps.iloc[position - 1].isoformat(),
            "to": timestamps.iloc[position].isoformat(),
            "duration_seconds": float(duration.total_seconds()),
            "missing_intervals": missing_intervals,
            "off_cadence_seconds": float(off_cadence.total_seconds()),
            "substantial": bool(duration > expected_interval * 2),
        })
    return {
        "expected_interval_seconds": float(expected_interval.total_seconds()),
        "gap_count": len(gaps),
        "substantial_gap_count": sum(gap["substantial"] for gap in gaps),
        "missing_intervals": sum(gap["missing_intervals"] for gap in gaps),
        "gaps": gaps,
    }


def prepare_dataset(
    dataframe,
    consumption_column=None,
    timestamp_column=None,
    label_column=None,
    window=5,
    unit="unspecified",
    sampling_interval=None,
    measurement_meaning="selected numeric consumption measure",
    aggregation_interval=None,
    aggregation=None,
):
    """Clean and build causal features; invalid readings are excluded and counted."""
    if dataframe.empty:
        raise ValueError("The dataset contains no rows.")
    if not isinstance(window, int) or window < 2:
        raise ValueError("window must be an integer of at least 2 observations.")
    consumption_column = consumption_column or _find_column(dataframe.columns, CONSUMPTION_CANDIDATES)
    if consumption_column not in dataframe.columns:
        raise ValueError("Specify a valid --consumption-column; no unique recognized column was found.")
    if timestamp_column is None:
        timestamp_column = _find_column(dataframe.columns, TIMESTAMP_CANDIDATES)
    if timestamp_column is not None and timestamp_column not in dataframe.columns:
        raise ValueError(f"Timestamp column was not found: {timestamp_column}")
    if label_column is None:
        label_column = _find_column(dataframe.columns, LABEL_CANDIDATES)
    if label_column is not None and label_column not in dataframe.columns:
        raise ValueError(f"Label column was not found: {label_column}")
    if not str(unit).strip():
        raise ValueError("unit must be stated; use 'unspecified' only when the source documentation is unavailable.")

    source = dataframe.copy()
    source["__source_row"] = np.arange(len(source))
    raw_values = source[consumption_column]
    numeric = pd.to_numeric(raw_values, errors="coerce").astype(float)
    invalid_numeric = numeric.isna() | ~np.isfinite(numeric.to_numpy())
    negative = numeric < 0
    invalid_reading = invalid_numeric | negative.fillna(False)
    source["__consumption"] = numeric
    timestamp_invalid = pd.Series(False, index=source.index)
    timestamp_timezone = None
    if timestamp_column is not None:
        parsed = pd.to_datetime(source[timestamp_column], format="mixed", errors="coerce")
        timestamp_invalid = parsed.isna()
        source["__timestamp"] = parsed
        timestamp_timezone = (
            str(parsed.dt.tz) if parsed.dt.tz is not None
            else "timezone-naive; source timezone unspecified"
        )
    else:
        source["__timestamp"] = pd.NaT

    dropped_invalid_consumption = int(invalid_reading.sum())
    dropped_invalid_timestamp = int((~invalid_reading & timestamp_invalid).sum())
    source = source.loc[~invalid_reading & ~timestamp_invalid].copy()
    duplicate_count = 0
    if timestamp_column is not None:
        duplicate_mask = source.duplicated("__timestamp", keep="first")
        duplicate_count = int(duplicate_mask.sum())
        source = source.loc[~duplicate_mask].sort_values("__timestamp", kind="stable")
    else:
        source = source.sort_values("__source_row", kind="stable")
    source = source.reset_index(drop=True)

    declared_interval = _as_timedelta(sampling_interval, "sampling_interval") if sampling_interval is not None else None
    if timestamp_column is not None and len(source) > 1:
        source_deltas = source["__timestamp"].diff().dropna()
        inferred_interval = source_deltas.value_counts().index[0]
    else:
        inferred_interval = None
    expected_interval = declared_interval or inferred_interval
    source_gap_metadata = _gap_summary(
        source["__timestamp"] if timestamp_column is not None else None,
        expected_interval,
    )
    if expected_interval is not None and timestamp_column is not None and len(source):
        source["__segment_id"] = source["__timestamp"].diff().gt(expected_interval).fillna(False).cumsum().astype(int)
    else:
        source["__segment_id"] = 0

    if label_column is not None:
        if source[label_column].isna().any():
            raise ValueError("The selected label column contains missing labels after row cleanup.")
        from modules.ml.evaluate import binary_labels
        source["ground_truth"] = binary_labels(source[label_column].tolist())

    if (aggregation_interval is None) != (aggregation is None):
        raise ValueError("Set both aggregation_interval and aggregation, or neither.")
    aggregation_input_rows = int(len(source))
    if aggregation_interval is not None:
        if timestamp_column is None:
            raise ValueError("Aggregation requires a timestamp column.")
        if aggregation not in ("mean", "sum"):
            raise ValueError("Aggregation must be 'mean' for power/rate samples or 'sum' for interval-energy samples.")
        energy_units = {"wh", "kwh", "mwh", "wh_per_interval", "kwh_per_interval", "mwh_per_interval"}
        if aggregation == "sum" and str(unit).strip().lower().replace(" ", "_") not in energy_units:
            raise ValueError("Summing is allowed only for documented interval-energy units (Wh/kWh/MWh per interval).")
        source = source.set_index("__timestamp")
        aggregation_spec = {"__consumption": aggregation, "__source_row": "min"}
        if label_column is not None:
            aggregation_spec["ground_truth"] = "max"
        source = source.resample(aggregation_interval).agg(aggregation_spec).dropna(subset=["__consumption"]).reset_index()
        expected_interval = _as_timedelta(aggregation_interval, "aggregation_interval")
        processing_gap_metadata = _gap_summary(source["__timestamp"], expected_interval)
        source["__segment_id"] = (
            source["__timestamp"].diff().gt(expected_interval).fillna(False).cumsum().astype(int)
        )
    else:
        processing_gap_metadata = source_gap_metadata

    values = source["__consumption"].astype(float)
    segments = source["__segment_id"]
    grouped_values = values.groupby(segments, sort=False)
    rolling_mean = grouped_values.transform(lambda series: series.shift(1).rolling(window=window, min_periods=window).mean())
    rolling_std = grouped_values.transform(lambda series: series.shift(1).rolling(window=window, min_periods=window).std(ddof=1))
    prepared = pd.DataFrame({
        "consumption": values,
        "rolling_mean": rolling_mean,
        "rolling_std": rolling_std,
        "segment_id": segments.astype(int),
    })
    if timestamp_column is not None:
        prepared["timestamp"] = source["__timestamp"].map(
            lambda timestamp: timestamp.isoformat(timespec="seconds")
        )
    else:
        prepared["timestamp"] = source["__source_row"].astype(str)
    if label_column is not None:
        prepared["ground_truth"] = source["ground_truth"].to_numpy(dtype=int)

    observed_interval = None
    if timestamp_column is not None and len(source) > 1:
        deltas = source["__timestamp"].diff().dropna().dt.total_seconds()
        observed_interval = float(deltas.median())
        cadence_note = "irregular; gaps retained as separate rolling segments" if processing_gap_metadata["gap_count"] else "regular"
    else:
        cadence_note = "not available" if timestamp_column is None else "single observation"

    metadata = {
        "source_rows": int(len(dataframe)),
        "prepared_rows": int(len(prepared)),
        "columns": [str(column) for column in dataframe.columns],
        "consumption_column": str(consumption_column),
        "timestamp_column": str(timestamp_column) if timestamp_column else None,
        "label_column": str(label_column) if label_column else None,
        "measurement_meaning": str(measurement_meaning),
        "unit": str(unit),
        "sampling_interval": sampling_interval,
        "effective_expected_interval_seconds": float(expected_interval.total_seconds()) if expected_interval is not None else None,
        "aggregation": aggregation,
        "aggregation_interval": aggregation_interval,
        "aggregation_input_rows": aggregation_input_rows,
        "aggregation_output_rows": int(len(source)),
        "observed_median_interval_seconds": observed_interval,
        "cadence_assessment": cadence_note,
        "timestamp_parse_format": "mixed",
        "timestamp_timezone": timestamp_timezone,
        "segment_boundary_policy": "start a new rolling segment whenever a timestamp interval exceeds the expected sampling interval",
        "substantial_gap_threshold_seconds": float(expected_interval.total_seconds() * 2) if expected_interval is not None else None,
        "time_range": [prepared["timestamp"].iloc[0], prepared["timestamp"].iloc[-1]] if timestamp_column and len(prepared) else None,
        "features": list(FEATURE_COLUMNS),
        "feature_window_observations": window,
        "window_rows": window,
        "warmup_rows_without_history": int(prepared["rolling_mean"].isna().sum()),
        "segment_count": int(prepared["segment_id"].nunique()),
        "source_gaps": source_gap_metadata,
        "processing_gaps": processing_gap_metadata,
        "dropped_invalid_or_negative_consumption_rows": dropped_invalid_consumption,
        "dropped_invalid_timestamp_rows": dropped_invalid_timestamp,
        "timestamp_parse_failures": int(timestamp_invalid.sum()) if timestamp_column is not None else 0,
        "rows_excluded_invalid_timestamp": int((~invalid_reading & timestamp_invalid).sum()),
        "duplicate_timestamps_dropped_keep_first": duplicate_count,
        "dropped_rows_total": int(len(dataframe) - len(prepared)),
        "invalid_reading_policy": "non-numeric, missing, non-finite, and negative values are excluded",
        "duplicate_policy": "keep first source row for a timestamp; report count",
        "timestamp_policy": "invalid timestamps are excluded; valid rows sorted chronologically",
    }
    return prepared, metadata
