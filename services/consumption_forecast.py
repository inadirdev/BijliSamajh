"""Inference and historical demonstration data for the Experiment 2 model."""

import json
import pickle
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestRegressor

from config import BASE_DIR
from services.forecast_features import MODEL_FEATURES, build_features_from_hourly_usage


MODEL_PATH = Path(BASE_DIR) / "models" / "house1_experiment_02_random_forest.joblib"
MODEL_METADATA_PATH = (
    Path(BASE_DIR) / "models" / "house1_experiment_02_random_forest.metadata.json"
)
PREDICTIONS_PATH = (
    Path(BASE_DIR) / "reports" / "ml_results" / "experiment_02_predictions.csv"
)
MINIMUM_HISTORY_ROWS = 25
DEMO_CHART_ROWS = 72


class ForecastServiceError(RuntimeError):
    """Raised when the model or the historical forecast demonstration is unavailable."""


class ForecastInputError(ValueError):
    """Raised when supplied hourly observations cannot be used for inference."""


@lru_cache(maxsize=1)
def load_experiment_02_model():
    """Load only the fixed, application-owned Experiment 2 artifact."""
    if not MODEL_PATH.is_file():
        raise ForecastServiceError(
            "The Experiment 2 Random Forest artifact is missing. "
            "Run experiments/experiment_02.py to create it."
        )
    if not MODEL_METADATA_PATH.is_file():
        raise ForecastServiceError(
            "Experiment 2 model metadata is missing; the model schema cannot be verified."
        )

    try:
        metadata = json.loads(MODEL_METADATA_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ForecastServiceError(
            "Experiment 2 model metadata could not be read."
        ) from error

    if not isinstance(metadata, dict):
        raise ForecastServiceError("Experiment 2 model metadata has an invalid format.")
    if metadata.get("artifact") != MODEL_PATH.name:
        raise ForecastServiceError("Model metadata does not identify the expected artifact.")
    if metadata.get("model_name") != "Random Forest Regressor":
        raise ForecastServiceError("Model metadata does not identify the Experiment 2 model.")
    if metadata.get("feature_names") != MODEL_FEATURES:
        raise ForecastServiceError(
            "Model metadata feature names or order do not match the Experiment 2 schema."
        )
    if metadata.get("scikit_learn_version") != sklearn.__version__:
        raise ForecastServiceError(
            "The installed scikit-learn version does not match the version used "
            "to save the Experiment 2 artifact."
        )

    try:
        model = joblib.load(MODEL_PATH)
    except (OSError, EOFError, ValueError, ImportError, AttributeError, pickle.UnpicklingError) as error:
        raise ForecastServiceError(
            "The Experiment 2 model artifact could not be loaded."
        ) from error

    if not isinstance(model, RandomForestRegressor):
        raise ForecastServiceError(
            "The saved Experiment 2 artifact is not a RandomForestRegressor."
        )
    if getattr(model, "n_features_in_", None) != len(MODEL_FEATURES):
        raise ForecastServiceError("The Experiment 2 model has an unexpected feature count.")
    if list(getattr(model, "feature_names_in_", [])) != MODEL_FEATURES:
        raise ForecastServiceError(
            "The Experiment 2 model feature names or order do not match the expected schema."
        )
    return model, metadata


def forecast_next_hour(hourly_history):
    """Predict next-hour average kW from 25 contiguous hourly average kW readings."""
    if not isinstance(hourly_history, pd.DataFrame):
        raise ForecastInputError(
            "Provide hourly history as a table with timestamp and usage_kw columns."
        )
    if not hourly_history.columns.is_unique:
        raise ForecastInputError("Hourly input column names must be unique.")
    required_columns = {"timestamp", "usage_kw"}
    if set(hourly_history.columns) != required_columns:
        raise ForecastInputError(
            "Hourly input must contain exactly timestamp and usage_kw columns. "
            "Bill units, charges, and cumulative meter readings are not hourly kW."
        )
    if len(hourly_history) < MINIMUM_HISTORY_ROWS:
        raise ForecastInputError(
            f"At least {MINIMUM_HISTORY_ROWS} consecutive hourly observations are required."
        )

    try:
        timestamps = pd.to_datetime(hourly_history["timestamp"], errors="coerce")
    except (TypeError, ValueError, OverflowError) as error:
        raise ForecastInputError("Hourly timestamps must be valid local datetimes.") from error
    if timestamps.isna().any():
        raise ForecastInputError("Hourly timestamps contain missing or invalid values.")
    try:
        timestamp_timezone = timestamps.dt.tz
    except AttributeError as error:
        raise ForecastInputError(
            "Hourly timestamps must use one consistent local datetime format."
        ) from error
    if timestamp_timezone is not None:
        raise ForecastInputError(
            "Use timezone-naive local timestamps, matching the REWD-P training data."
        )

    values = pd.to_numeric(hourly_history["usage_kw"], errors="coerce")
    if values.isna().any():
        raise ForecastInputError("usage_kw values must be finite numeric kW readings.")
    numeric_values = values.to_numpy(dtype=float)
    if not np.isfinite(numeric_values).all():
        raise ForecastInputError("usage_kw values must be finite numeric kW readings.")
    if (numeric_values < 0).any():
        raise ForecastInputError("usage_kw values must be non-negative kW readings.")

    normalized = pd.DataFrame({"timestamp": timestamps, "usage_kw": numeric_values})
    if normalized["timestamp"].duplicated().any():
        raise ForecastInputError("Hourly timestamps must be unique.")
    normalized = normalized.sort_values("timestamp").tail(MINIMUM_HISTORY_ROWS)
    intervals = normalized["timestamp"].diff().dropna()
    if not intervals.eq(pd.Timedelta(hours=1)).all():
        raise ForecastInputError(
            "The most recent 25 observations must be exactly one hour apart with no gaps."
        )

    observed_usage = pd.Series(
        normalized["usage_kw"].to_numpy(dtype=float),
        index=pd.DatetimeIndex(normalized["timestamp"]),
    )
    feature_rows, _ = build_features_from_hourly_usage(observed_usage)
    input_features = feature_rows.iloc[[-1]]
    if input_features.isna().any().any() or not np.isfinite(
        input_features.to_numpy(dtype=float)
    ).all():
        raise ForecastInputError(
            "The supplied history does not contain all values needed for the model features."
        )

    model, _metadata = load_experiment_02_model()
    try:
        prediction = float(model.predict(input_features)[0])
    except (ValueError, TypeError) as error:
        raise ForecastServiceError(
            "The Experiment 2 model could not evaluate the validated hourly history."
        ) from error
    if not np.isfinite(prediction):
        raise ForecastServiceError("The Experiment 2 model returned a non-finite prediction.")

    return {
        "target_datetime": normalized["timestamp"].iloc[-1] + pd.Timedelta(hours=1),
        "predicted_average_power_kw": prediction,
    }


def load_forecast_page_data():
    """Return verified model metadata and a historical held-out forecast chart."""
    _model, metadata = load_experiment_02_model()
    if not PREDICTIONS_PATH.is_file():
        raise ForecastServiceError(
            "Experiment 2 held-out predictions are missing; the demonstration chart "
            "cannot be shown."
        )

    required_columns = {
        "target_datetime",
        "actual_kw",
        "random_forest_regressor_prediction_kw",
    }
    try:
        predictions = pd.read_csv(PREDICTIONS_PATH)
    except (OSError, UnicodeDecodeError, pd.errors.ParserError) as error:
        raise ForecastServiceError(
            "Experiment 2 held-out predictions could not be read."
        ) from error
    missing_columns = sorted(required_columns.difference(predictions.columns))
    if missing_columns:
        raise ForecastServiceError(
            "Experiment 2 held-out predictions are missing required columns: "
            + ", ".join(missing_columns)
        )
    if predictions.empty:
        raise ForecastServiceError("Experiment 2 held-out predictions contain no rows.")

    predictions["target_datetime"] = pd.to_datetime(
        predictions["target_datetime"], errors="coerce"
    )
    for column in ("actual_kw", "random_forest_regressor_prediction_kw"):
        predictions[column] = pd.to_numeric(predictions[column], errors="coerce")
    if predictions["target_datetime"].isna().any():
        raise ForecastServiceError("Experiment 2 predictions contain invalid timestamps.")
    values = predictions[
        ["actual_kw", "random_forest_regressor_prediction_kw"]
    ].to_numpy(dtype=float)
    if not np.isfinite(values).all():
        raise ForecastServiceError("Experiment 2 predictions contain non-finite values.")
    if predictions["target_datetime"].duplicated().any():
        raise ForecastServiceError("Experiment 2 predictions contain duplicate timestamps.")

    evaluation = metadata.get("evaluation")
    training = metadata.get("training")
    if not isinstance(evaluation, dict) or not isinstance(training, dict):
        raise ForecastServiceError("Experiment 2 training or evaluation metadata is incomplete.")
    if len(predictions) != evaluation.get("test_rows"):
        raise ForecastServiceError(
            "The held-out predictions row count does not match the recorded evaluation."
        )

    predictions = predictions.sort_values("target_datetime").tail(DEMO_CHART_ROWS)
    return {
        "model_name": metadata["model_name"],
        "dataset_name": "REWD-P Lahore House 1",
        "target_description": metadata["target_description"],
        "training": training,
        "evaluation": evaluation,
        "feature_names": metadata["feature_names"],
        "chart": {
            "labels": [
                timestamp.strftime("%b %d %H:%M")
                for timestamp in predictions["target_datetime"]
            ],
            "actual_kw": predictions["actual_kw"].astype(float).tolist(),
            "predicted_kw": predictions[
                "random_forest_regressor_prediction_kw"
            ].astype(float).tolist(),
            "period_start": predictions["target_datetime"].iloc[0].isoformat(sep=" "),
            "period_end": predictions["target_datetime"].iloc[-1].isoformat(sep=" "),
        },
    }
