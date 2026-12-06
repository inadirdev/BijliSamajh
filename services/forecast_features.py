"""Shared feature engineering for the Experiment 2 hourly forecast model."""

import numpy as np
import pandas as pd


DATETIME = "target_datetime"
CURRENT_USAGE = "current_usage_kw"
SEASONAL_FEATURE = "seasonal_lag_target_hour_kw"
MODEL_FEATURES = [
    CURRENT_USAGE,
    "previous_hour_usage_kw",
    "same_hour_previous_day_kw",
    "rolling_mean_24h_kw",
    SEASONAL_FEATURE,
    "target_hour_sin",
    "target_hour_cos",
    "target_day_of_week_sin",
    "target_day_of_week_cos",
    "target_is_weekend",
    "target_month",
]


def build_forecast_features(frame):
    """Build the exact ordered Experiment 2 feature matrix from prepared rows."""
    required_columns = {
        DATETIME,
        CURRENT_USAGE,
        "previous_hour_usage_kw",
        "same_hour_previous_day_kw",
        "rolling_mean_24h_kw",
    }
    missing_columns = sorted(required_columns.difference(frame.columns))
    if missing_columns:
        raise ValueError(
            "Required feature input columns are missing: "
            + ", ".join(missing_columns)
        )

    target_time = pd.to_datetime(frame[DATETIME], errors="coerce")
    if target_time.isna().any():
        raise ValueError("Forecast timestamps contain missing or invalid values.")
    current_time = target_time - pd.Timedelta(hours=1)
    observed_usage = pd.Series(
        pd.to_numeric(frame[CURRENT_USAGE], errors="coerce").to_numpy(),
        index=current_time,
    )
    if not observed_usage.index.is_unique:
        raise ValueError(
            "Current-hour observations do not map to unique timestamps; "
            "the seasonal feature cannot be aligned safely."
        )

    seasonal_history_time = target_time - pd.Timedelta(hours=24)
    seasonal_lag = observed_usage.reindex(seasonal_history_time)
    if not (seasonal_history_time < current_time).all():
        raise ValueError("The seasonal feature must use only past observations.")

    hour = target_time.dt.hour.to_numpy(dtype=float)
    day_of_week = target_time.dt.day_of_week.to_numpy(dtype=float)
    features = frame[
        [
            CURRENT_USAGE,
            "previous_hour_usage_kw",
            "same_hour_previous_day_kw",
            "rolling_mean_24h_kw",
        ]
    ].copy()
    features[SEASONAL_FEATURE] = seasonal_lag.to_numpy()
    features["target_hour_sin"] = np.sin(2 * np.pi * hour / 24)
    features["target_hour_cos"] = np.cos(2 * np.pi * hour / 24)
    features["target_day_of_week_sin"] = np.sin(2 * np.pi * day_of_week / 7)
    features["target_day_of_week_cos"] = np.cos(2 * np.pi * day_of_week / 7)
    features["target_is_weekend"] = (target_time.dt.day_of_week >= 5).astype(int)
    features["target_month"] = target_time.dt.month

    return features[MODEL_FEATURES], seasonal_history_time


def build_features_from_hourly_usage(observed_usage):
    """Build feature rows from timestamp-indexed hourly average kW observations."""
    if not isinstance(observed_usage, pd.Series):
        raise ValueError("Hourly usage must be a pandas Series indexed by timestamps.")
    if not isinstance(observed_usage.index, pd.DatetimeIndex):
        raise ValueError("Hourly usage must have a DatetimeIndex.")
    if not observed_usage.index.is_unique:
        raise ValueError("Hourly usage timestamps must be unique.")

    usage = pd.to_numeric(observed_usage, errors="coerce").astype(float).sort_index()
    frame = pd.DataFrame({
        DATETIME: usage.index + pd.Timedelta(hours=1),
        CURRENT_USAGE: usage.to_numpy(),
        "previous_hour_usage_kw": usage.shift(1).to_numpy(),
        "same_hour_previous_day_kw": usage.shift(24).to_numpy(),
        "rolling_mean_24h_kw": usage.rolling(window=24, min_periods=24).mean().to_numpy(),
    })
    return build_forecast_features(frame)
