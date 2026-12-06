import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestRegressor

from services.consumption_forecast import (
    ForecastInputError,
    forecast_next_hour,
    load_experiment_02_model,
)
from services.forecast_features import (
    MODEL_FEATURES,
    build_features_from_hourly_usage,
    build_forecast_features,
)


def hourly_history(periods=25):
    return pd.DataFrame({
        "timestamp": pd.date_range("2024-04-01 00:00", periods=periods, freq="h"),
        "usage_kw": np.linspace(0.2, 0.6, periods),
    })


def test_experiment_02_artifact_has_expected_model_and_ordered_features():
    model, metadata = load_experiment_02_model()

    assert isinstance(model, RandomForestRegressor)
    assert model.n_features_in_ == 11
    assert list(model.feature_names_in_) == MODEL_FEATURES
    assert metadata["feature_names"] == MODEL_FEATURES
    assert metadata["model_name"] == "Random Forest Regressor"


def test_valid_hourly_history_returns_finite_next_hour_prediction():
    history = hourly_history()

    result = forecast_next_hour(history)

    assert result["target_datetime"] == pd.Timestamp("2024-04-02 01:00")
    assert np.isfinite(result["predicted_average_power_kw"])


def test_inference_feature_builder_matches_experiment_02_prepared_features():
    prepared = pd.read_csv(
        "data/processed/house1_hourly_forecasting.csv",
        parse_dates=["target_datetime"],
    )
    expected_features, _ = build_forecast_features(prepared)
    sample_index = 100
    sample = prepared.iloc[sample_index - 24 : sample_index + 1]
    observed_usage = pd.Series(
        sample["current_usage_kw"].to_numpy(),
        index=sample["target_datetime"] - pd.Timedelta(hours=1),
    )

    inference_features, _ = build_features_from_hourly_usage(observed_usage)

    np.testing.assert_allclose(
        inference_features.iloc[-1].to_numpy(dtype=float),
        expected_features.iloc[sample_index].to_numpy(dtype=float),
    )


@pytest.mark.parametrize(
    ("history", "message"),
    [
        (hourly_history(24), "At least 25 consecutive hourly observations"),
        (
            hourly_history().assign(
                timestamp=lambda frame: frame["timestamp"].where(
                    frame.index != 10,
                    frame["timestamp"] + pd.Timedelta(minutes=30),
                )
            ),
            "exactly one hour apart",
        ),
    ],
)
def test_missing_or_non_hourly_history_is_rejected(history, message):
    with pytest.raises(ForecastInputError, match=message):
        forecast_next_hour(history)


@pytest.mark.parametrize("invalid_value", [np.nan, np.inf, "not-a-number", -0.1])
def test_invalid_hourly_values_are_rejected(invalid_value):
    history = hourly_history()
    history["usage_kw"] = history["usage_kw"].astype(object)
    history.loc[history.index[-1], "usage_kw"] = invalid_value

    with pytest.raises(ForecastInputError):
        forecast_next_hour(history)


def test_bill_units_and_amounts_are_not_accepted_as_hourly_kw():
    monthly_bill = pd.DataFrame({
        "billing_month": ["2024-04"],
        "reported_units": [350],
        "payable_amount": [12000],
    })

    with pytest.raises(ForecastInputError, match="exactly timestamp and usage_kw"):
        forecast_next_hour(monthly_bill)
