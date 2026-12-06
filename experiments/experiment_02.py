"""Compare improved next-hour forecasting features and baselines for Lahore House 1."""

from pathlib import Path
import json
import sys
import platform

import numpy as np
import pandas as pd
import joblib
import sklearn
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.forecast_features import MODEL_FEATURES, build_forecast_features


DATA_PATH = ROOT / "data" / "processed" / "house1_hourly_forecasting.csv"
OUTPUT_DIR = ROOT / "reports" / "ml_results"
COMPARISON_PATH = OUTPUT_DIR / "experiment_02_comparison.csv"
PREDICTIONS_PATH = OUTPUT_DIR / "experiment_02_predictions.csv"
MODEL_DIR = ROOT / "models"
MODEL_PATH = MODEL_DIR / "house1_experiment_02_random_forest.joblib"
MODEL_METADATA_PATH = MODEL_DIR / "house1_experiment_02_random_forest.metadata.json"

TARGET = "target_next_hour_kw"
DATETIME = "target_datetime"
CURRENT_USAGE = "current_usage_kw"
SEASONAL_FEATURE = "seasonal_lag_target_hour_kw"
SPLIT_FRACTION = 0.80

REQUIRED_COLUMNS = {
    DATETIME,
    CURRENT_USAGE,
    "previous_hour_usage_kw",
    "same_hour_previous_day_kw",
    "rolling_mean_24h_kw",
    TARGET,
}
CONSUMPTION_COLUMNS = [
    CURRENT_USAGE,
    "previous_hour_usage_kw",
    "same_hour_previous_day_kw",
    "rolling_mean_24h_kw",
    TARGET,
]


def load_dataset():
    if not DATA_PATH.is_file():
        raise FileNotFoundError(
            f"Required input dataset was not found: {DATA_PATH}\n"
            "Create data/processed/house1_hourly_forecasting.csv before running Experiment 2."
        )

    frame = pd.read_csv(DATA_PATH)
    if frame.empty:
        raise ValueError(f"The input dataset contains no records: {DATA_PATH}")

    missing_columns = sorted(REQUIRED_COLUMNS.difference(frame.columns))
    if missing_columns:
        columns = ", ".join(missing_columns)
        raise ValueError(
            f"Required input columns are missing from {DATA_PATH}: {columns}"
        )

    parsed_datetime = pd.to_datetime(frame[DATETIME], errors="coerce")
    invalid_datetime_count = int(parsed_datetime.isna().sum())
    if invalid_datetime_count:
        raise ValueError(
            f"{invalid_datetime_count} rows have a missing or invalid {DATETIME} value."
        )
    frame[DATETIME] = parsed_datetime
    frame = frame.sort_values(DATETIME, kind="stable").reset_index(drop=True)

    duplicate_count = int(frame[DATETIME].duplicated().sum())
    if duplicate_count:
        raise ValueError(
            f"The input dataset has {duplicate_count} duplicate {DATETIME} values. "
            "Resolve duplicate forecast timestamps before running Experiment 2."
        )

    for column in CONSUMPTION_COLUMNS:
        raw_values = frame[column]
        numeric_values = pd.to_numeric(raw_values, errors="coerce")
        invalid_values = raw_values.notna() & numeric_values.isna()
        if invalid_values.any():
            raise ValueError(
                f"Column {column!r} contains {int(invalid_values.sum())} "
                "non-numeric, non-missing values."
            )

        finite_mask = numeric_values.notna().to_numpy()
        finite_values = numeric_values.to_numpy(dtype=float)
        non_finite_count = int(
            (finite_mask & ~np.isfinite(finite_values)).sum()
        )
        if non_finite_count:
            raise ValueError(
                f"Column {column!r} contains {non_finite_count} infinite values."
            )
        frame[column] = numeric_values

    return frame


def build_features(frame):
    return build_forecast_features(frame)


def main():
    frame = load_dataset()
    features, seasonal_history_time = build_features(frame)
    target = frame[TARGET]

    split_index = int(len(frame) * SPLIT_FRACTION)
    if split_index == 0 or split_index == len(frame):
        raise ValueError(
            "The dataset is too small to create non-empty chronological train and test sets."
        )

    train_period = np.arange(len(frame)) < split_index
    test_period = ~train_period
    complete_features = np.isfinite(features.to_numpy(dtype=float)).all(axis=1)
    complete_target = np.isfinite(target.to_numpy(dtype=float))
    complete_rows = complete_features & complete_target

    train_mask = train_period & complete_rows
    test_mask = test_period & complete_rows
    if not train_mask.any() or not test_mask.any():
        raise ValueError(
            "No complete training or test records remain after excluding rows "
            "with missing historical features or targets. Missing readings are "
            "not filled with zero."
        )

    X_train = features.loc[train_mask]
    y_train = target.loc[train_mask]
    X_test = features.loc[test_mask]
    y_test = target.loc[test_mask]
    test_datetimes = frame.loc[test_mask, DATETIME].reset_index(drop=True)
    test_seasonal_times = seasonal_history_time.loc[test_mask].reset_index(drop=True)

    models = {
        "Linear Regression": LinearRegression(),
        "Random Forest Regressor": RandomForestRegressor(
            n_estimators=100,
            max_depth=12,
            min_samples_leaf=2,
            random_state=42,
            n_jobs=-1,
        ),
        "Gradient Boosting Regressor": GradientBoostingRegressor(
            n_estimators=100,
            learning_rate=0.05,
            max_depth=3,
            random_state=42,
        ),
    }

    predictions = {
        "Persistence Baseline": X_test[CURRENT_USAGE].to_numpy(dtype=float),
        "Seasonal Naive Baseline": X_test[SEASONAL_FEATURE].to_numpy(dtype=float),
    }
    for name, model in models.items():
        model.fit(X_train, y_train)
        predictions[name] = model.predict(X_test)

    results = []
    for name, predicted in predictions.items():
        results.append(
            {
                "model": name,
                "mae": mean_absolute_error(y_test, predicted),
                "rmse": np.sqrt(mean_squared_error(y_test, predicted)),
                "r2": r2_score(y_test, predicted),
                "train_rows": len(X_train),
                "test_rows": len(X_test),
                "test_start": test_datetimes.iloc[0],
                "test_end": test_datetimes.iloc[-1],
            }
        )
    results_frame = pd.DataFrame(results).sort_values("mae").reset_index(drop=True)
    best_model = results_frame.iloc[0]["model"]

    comparison_columns = [
        "model",
        "mae",
        "rmse",
        "r2",
        "train_rows",
        "test_rows",
        "test_start",
        "test_end",
    ]
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results_frame[comparison_columns].to_csv(COMPARISON_PATH, index=False)

    prediction_frame = pd.DataFrame(
        {
            "target_datetime": test_datetimes,
            "actual_kw": y_test.reset_index(drop=True),
            "seasonal_observation_datetime": test_seasonal_times,
        }
    )
    for name, predicted in predictions.items():
        column_name = name.lower().replace(" ", "_") + "_prediction_kw"
        prediction_frame[column_name] = predicted
    prediction_frame.to_csv(PREDICTIONS_PATH, index=False)

    final_model = RandomForestRegressor(
        n_estimators=100,
        max_depth=12,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=-1,
    )
    final_model.fit(features.loc[complete_rows], target.loc[complete_rows])
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(final_model, MODEL_PATH)

    eligible_datetimes = frame.loc[complete_rows, DATETIME]
    random_forest_evaluation = results_frame.loc[
        results_frame["model"] == "Random Forest Regressor"
    ].iloc[0]
    metadata = {
        "schema_version": 1,
        "artifact": MODEL_PATH.name,
        "model_name": "Random Forest Regressor",
        "target": TARGET,
        "target_description": "Next-hour average electricity power consumption in kW",
        "feature_names": MODEL_FEATURES,
        "training": {
            "dataset": str(DATA_PATH.relative_to(ROOT)),
            "dataset_rows": int(len(frame)),
            "eligible_rows": int(complete_rows.sum()),
            "fit_period_start": eligible_datetimes.iloc[0].isoformat(sep=" "),
            "fit_period_end": eligible_datetimes.iloc[-1].isoformat(sep=" "),
            "fit_rows": int(complete_rows.sum()),
            "fit_strategy": (
                "Refit with every eligible row after the chronological holdout "
                "evaluation was completed."
            ),
            "random_state": 42,
            "parameters": {
                "n_estimators": 100,
                "max_depth": 12,
                "min_samples_leaf": 2,
                "n_jobs": -1,
            },
        },
        "evaluation": {
            "method": "Chronological 80/20 split; metrics calculated before final all-row refit.",
            "train_rows": int(random_forest_evaluation["train_rows"]),
            "test_rows": int(random_forest_evaluation["test_rows"]),
            "train_period_start": frame.loc[train_mask, DATETIME].iloc[0].isoformat(sep=" "),
            "train_period_end": frame.loc[train_mask, DATETIME].iloc[-1].isoformat(sep=" "),
            "test_start": pd.Timestamp(random_forest_evaluation["test_start"]).isoformat(sep=" "),
            "test_end": pd.Timestamp(random_forest_evaluation["test_end"]).isoformat(sep=" "),
            "mae_kw": float(random_forest_evaluation["mae"]),
            "rmse_kw": float(random_forest_evaluation["rmse"]),
            "r2": float(random_forest_evaluation["r2"]),
        },
        "python_version": platform.python_version(),
        "scikit_learn_version": sklearn.__version__,
        "joblib_version": joblib.__version__,
    }
    MODEL_METADATA_PATH.write_text(
        json.dumps(metadata, indent=2) + "\n",
        encoding="utf-8",
    )

    print("--- DATASET ---")
    print(f"Input file: {DATA_PATH}")
    print(f"Input records: {len(frame)}")
    print(f"Rows excluded for missing/incomplete features or target: {int((~complete_rows).sum())}")
    print(f"Chronological split: first {split_index} input rows for training, remaining {len(frame) - split_index} for testing")
    print(f"Training records used: {len(X_train)}")
    print(f"Testing records used: {len(X_test)}")
    print(f"Training period: {frame.loc[train_mask, DATETIME].iloc[0]} to {frame.loc[train_mask, DATETIME].iloc[-1]}")
    print(f"Testing period: {test_datetimes.iloc[0]} to {test_datetimes.iloc[-1]}")
    print("\n--- MODEL RESULTS (same test records; sorted by MAE) ---")
    print(results_frame[["model", "mae", "rmse", "r2"]].to_string(index=False, float_format=lambda value: f"{value:.4f}"))
    print(f"\nBest model by MAE: {best_model}")
    print(f"Comparison saved to: {COMPARISON_PATH}")
    print(f"Predictions saved to: {PREDICTIONS_PATH}")
    print(f"Final all-data model saved to: {MODEL_PATH}")
    print(f"Model metadata saved to: {MODEL_METADATA_PATH}")


if __name__ == "__main__":
    main()
