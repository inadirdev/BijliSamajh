"""Dataset inspection and finite rolling features for the anomaly experiment."""

import numpy as np
import pandas as pd

CONSUMPTION_CANDIDATES = ("consumption", "usage", "energy", "kwh", "units", "power")
TIMESTAMP_CANDIDATES = ("timestamp", "datetime", "date", "time")
LABEL_CANDIDATES = ("label", "is_anomaly", "outlier", "ground_truth", "anomaly_label", "anomaly")


def load_dataset(dataset_path):
    if not str(dataset_path).lower().endswith(".csv"):
        raise ValueError("The experiment currently accepts a CSV dataset.")
    return pd.read_csv(dataset_path)


def _find_column(columns, candidates, exact=False):
    by_normalized_name = {str(column).strip().lower().replace(" ", "_"): column for column in columns}
    for candidate in candidates:
        for normalized, original in by_normalized_name.items():
            if normalized == candidate or (not exact and candidate in normalized):
                return original
    return None


def prepare_dataset(dataframe, consumption_column=None, timestamp_column=None, label_column=None, window=5):
    """Return a cleaned frame with current and trailing-window features."""
    if dataframe.empty:
        raise ValueError("The dataset contains no rows.")
    consumption_column = consumption_column or _find_column(dataframe.columns, CONSUMPTION_CANDIDATES)
    if consumption_column not in dataframe.columns:
        raise ValueError("Select a consumption column with --consumption-column; no suitable column was found.")
    timestamp_column = timestamp_column or _find_column(dataframe.columns, TIMESTAMP_CANDIDATES)
    label_column = label_column or _find_column(dataframe.columns, LABEL_CANDIDATES, exact=True)
    if timestamp_column is not None and timestamp_column not in dataframe.columns:
        raise ValueError(f"Timestamp column was not found: {timestamp_column}")
    if label_column is not None and label_column not in dataframe.columns:
        raise ValueError(f"Label column was not found: {label_column}")
    source = dataframe.copy()
    source[consumption_column] = pd.to_numeric(source[consumption_column], errors="coerce").replace([np.inf, -np.inf], np.nan)
    source = source.dropna(subset=[consumption_column]).reset_index(drop=True)
    missing_consumption_rows = int(len(dataframe) - len(source))
    missing_timestamp_rows = 0
    duplicate_timestamp_rows = 0
    if len(source) < 5:
        raise ValueError("At least five numeric consumption rows are required for the experiment.")
    if timestamp_column:
        source[timestamp_column] = pd.to_datetime(source[timestamp_column], errors="coerce")
        missing_timestamp_rows = int(source[timestamp_column].isna().sum())
        source = source.dropna(subset=[timestamp_column])
        duplicate_timestamp_rows = int(source.duplicated(subset=[timestamp_column]).sum())
        source = source.drop_duplicates(subset=[timestamp_column], keep="first")
        source = source.sort_values(timestamp_column, kind="stable", na_position="last").reset_index(drop=True)
    if len(source) < 5:
        raise ValueError("At least five unique, valid consumption records are required after timestamp cleanup.")

    values = source[consumption_column].astype(float)
    rolling = values.rolling(window=window, min_periods=2)
    prepared = pd.DataFrame({
        "consumption": values,
        "rolling_mean": rolling.mean().fillna(values),
        "rolling_std": rolling.std().fillna(0.0),
    })
    if timestamp_column:
        prepared["timestamp"] = source[timestamp_column].dt.strftime("%Y-%m-%d %H:%M:%S")
    else:
        prepared["timestamp"] = [str(index) for index in range(len(source))]
    if label_column:
        prepared["ground_truth"] = source[label_column].reset_index(drop=True)

    numeric_features = prepared[["consumption", "rolling_mean", "rolling_std"]]
    if numeric_features.isna().any().any():
        raise ValueError("Feature preparation produced missing numeric values.")
    metadata = {
        "source_rows": int(len(dataframe)),
        "prepared_rows": int(len(prepared)),
        "columns": [str(column) for column in dataframe.columns],
        "consumption_column": str(consumption_column),
        "timestamp_column": str(timestamp_column) if timestamp_column else None,
        "label_column": str(label_column) if label_column else None,
        "time_range": [str(prepared["timestamp"].iloc[0]), str(prepared["timestamp"].iloc[-1])] if timestamp_column else None,
        "features": ["consumption", "rolling_mean", "rolling_std"],
        "window_rows": window,
        "missing_consumption_rows_dropped": missing_consumption_rows,
        "missing_timestamp_rows_dropped": missing_timestamp_rows,
        "duplicate_timestamp_rows_dropped": duplicate_timestamp_rows,
    }
    return prepared, metadata
