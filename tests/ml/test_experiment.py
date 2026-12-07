import json

import numpy as np
import pandas as pd
import pytest

from modules.ml.evaluate import binary_labels, evaluate_predictions
from modules.ml.predict import predict_anomalies
from modules.ml.prepare_data import prepare_dataset
from modules.ml.run_experiment import _baseline_flags, run_experiment
from modules.ml.train_anomaly_model import train_anomaly_model


def sample_frame(rows=50):
    values = [1.0 + (index % 3) * 0.05 for index in range(rows)]
    return pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01", periods=rows, freq="h"),
        "consumption_kwh": values,
    })


def test_schema_requires_explicit_unambiguous_consumption_column():
    with pytest.raises(ValueError, match="consumption-column"):
        prepare_dataset(pd.DataFrame({"meter_id": range(8), "reading": range(8)}))
    with pytest.raises(ValueError, match="select a column explicitly"):
        prepare_dataset(pd.DataFrame({"usage_kwh": range(8), "energy_kwh": range(8)}))
    with pytest.raises(ValueError, match="Timestamp column"):
        prepare_dataset(sample_frame(), timestamp_column="missing_time")


def test_invalid_missing_negative_duplicate_rows_are_counted_and_sorted():
    frame = pd.DataFrame({
        "timestamp": ["2026-01-03", "bad", "2026-01-01", "2026-01-02", "2026-01-02", "2026-01-04", "2026-01-04", "2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09"],
        "consumption_kwh": [3, 2, 1, None, 99, 4, 40, -1, 6, 7, 8, 9],
    })
    prepared, metadata = prepare_dataset(frame)
    assert prepared.timestamp.tolist() == [
        "2026-01-01T00:00:00", "2026-01-02T00:00:00", "2026-01-03T00:00:00", "2026-01-04T00:00:00",
        "2026-01-06T00:00:00", "2026-01-07T00:00:00", "2026-01-08T00:00:00", "2026-01-09T00:00:00",
    ]
    assert metadata["dropped_invalid_or_negative_consumption_rows"] == 2
    assert metadata["dropped_invalid_timestamp_rows"] == 1
    assert metadata["duplicate_timestamps_dropped_keep_first"] == 1
    assert metadata["dropped_rows_total"] == 4


def test_features_use_only_preceding_observations_and_have_explicit_warmup():
    frame = pd.DataFrame({"consumption": [1, 2, 3, 4, 5, 100, 7, 8]})
    prepared, metadata = prepare_dataset(frame, consumption_column="consumption", window=3)
    assert prepared.loc[:2, "rolling_mean"].isna().all()
    assert prepared.loc[3, "rolling_mean"] == pytest.approx(2.0)
    assert prepared.loc[5, "rolling_mean"] == pytest.approx(4.0)
    assert metadata["warmup_rows_without_history"] == 3
    assert np.isfinite(prepared.loc[3:, ["consumption", "rolling_mean", "rolling_std"]]).all().all()


def test_aggregation_requires_appropriate_measurement_and_preserves_declared_unit():
    frame = pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01", periods=12, freq="min"),
        "usage_kw": np.arange(1, 13, dtype=float),
    })
    with pytest.raises(ValueError, match="interval-energy units"):
        prepare_dataset(frame, aggregation="sum", aggregation_interval="3min", unit="kW")
    prepared, metadata = prepare_dataset(
        frame,
        aggregation="mean",
        aggregation_interval="3min",
        unit="kW",
        measurement_meaning="average power",
    )
    assert prepared.consumption.tolist() == [2.0, 5.0, 8.0, 11.0]
    assert metadata["unit"] == "kW"
    assert metadata["aggregation_output_rows"] == 4


def test_rolling_baseline_does_not_use_current_point():
    source = sample_frame(20)
    source.loc[10, "consumption_kwh"] = 100
    prepared, _ = prepare_dataset(source)
    assert prepared.loc[10, "rolling_mean"] == pytest.approx(prepared.loc[5:9, "consumption"].mean())


def test_mixed_timestamps_are_parsed_and_rows_are_sorted_without_losing_kilowatts():
    frame = pd.DataFrame({
        "datetime": [
            "2026-01-01 00:04:00", "2026-01-01", "2026-01-01 00:01:00",
            "2026-01-01 00:02:00", "2026-01-01 00:10:00", "2026-01-01 00:11:00",
            "2026-01-01 00:12:00", "2026-01-01 00:13:00", "2026-01-01 00:14:00",
        ],
        "Usage (kW)": [4, 1, 2, 3, 10, 11, 12, 13, 14],
    })
    prepared, metadata = prepare_dataset(
        frame,
        consumption_column="Usage (kW)",
        timestamp_column="datetime",
        window=2,
        unit="kW",
        sampling_interval="1 minute",
    )
    assert prepared.timestamp.tolist() == [
        "2026-01-01T00:00:00", "2026-01-01T00:01:00", "2026-01-01T00:02:00",
        "2026-01-01T00:04:00", "2026-01-01T00:10:00", "2026-01-01T00:11:00",
        "2026-01-01T00:12:00", "2026-01-01T00:13:00", "2026-01-01T00:14:00",
    ]
    assert prepared.consumption.tolist() == [1, 2, 3, 4, 10, 11, 12, 13, 14]
    assert metadata["unit"] == "kW"
    assert metadata["timestamp_timezone"] == "timezone-naive; source timezone unspecified"
    assert metadata["timestamp_parse_failures"] == 0
    assert metadata["source_gaps"]["gap_count"] == 2
    assert metadata["source_gaps"]["substantial_gap_count"] == 1
    assert metadata["source_gaps"]["missing_intervals"] == 6
    assert metadata["segment_count"] == 3
    assert prepared.loc[3, "rolling_mean"] != prepared.loc[3, "rolling_mean"]
    assert prepared.loc[4, "rolling_mean"] != prepared.loc[4, "rolling_mean"]
    assert prepared.loc[6, "rolling_mean"] == pytest.approx(10.5)


def test_four_day_one_minute_gap_has_correct_missing_interval_count():
    frame = pd.DataFrame({
        "datetime": [
            "2024-06-27 23:58:00", "2024-06-27 23:59:00",
            "2024-07-02 00:00:00", "2024-07-02 00:01:00",
            "2024-07-02 00:02:00", "2024-07-02 00:03:00",
        ],
        "Usage (kW)": [1, 2, 3, 4, 5, 6],
    })
    _, metadata = prepare_dataset(
        frame, consumption_column="Usage (kW)", timestamp_column="datetime",
        sampling_interval="1 minute", unit="kW",
    )
    gap = metadata["source_gaps"]["gaps"][0]
    assert gap["from"] == "2024-06-27T23:59:00"
    assert gap["to"] == "2024-07-02T00:00:00"
    assert gap["duration_seconds"] == 345660.0
    assert gap["missing_intervals"] == 5760


def test_timestamp_parse_failures_are_counted_and_excluded():
    frame = pd.DataFrame({
        "datetime": ["2026-01-01", "not a timestamp", "2026-01-01 00:01:00", "2026-01-01 00:02:00", "2026-01-01 00:03:00", "2026-01-01 00:04:00", "2026-01-01 00:05:00"],
        "usage_kw": [1, 99, 2, 3, 4, 5, 6],
    })
    prepared, metadata = prepare_dataset(frame, sampling_interval="1 minute")
    assert len(prepared) == 6
    assert metadata["timestamp_parse_failures"] == 1
    assert metadata["rows_excluded_invalid_timestamp"] == 1


def test_baseline_resets_at_gaps_instead_of_crossing_segments():
    frame = pd.DataFrame({
        "consumption": [1, 2, 3, 4, 5, 6, 100, 101, 102, 103, 104, 105],
        "segment_id": [0] * 6 + [1] * 6,
    })
    threshold, flags = _baseline_flags(frame)
    assert threshold.iloc[5] == pytest.approx(3 + 2 * pd.Series([1, 2, 3, 4, 5]).std())
    assert pd.isna(threshold.iloc[6])
    assert pd.isna(threshold.iloc[10])
    assert not flags.iloc[6:11].any()


def test_label_values_missingness_and_class_presence_are_validated():
    assert binary_labels(["normal", "1", "outlier"]) == [0, 1, 1]
    with pytest.raises(ValueError, match="Unsupported ground-truth label"):
        binary_labels(["maybe"])
    frame = sample_frame(12)
    frame["ground_truth"] = [0] * 12
    frame.loc[1, "ground_truth"] = None
    with pytest.raises(ValueError, match="missing labels"):
        prepare_dataset(frame, label_column="ground_truth")
    with pytest.raises(ValueError, match="both normal"):
        evaluate_predictions([0, 0], [0, 1], [0, 0])


def test_labelled_metrics_have_anomaly_as_positive_class():
    metrics = evaluate_predictions([0, 1, 0, 1], [0, 1, 1, 1], [0, 1, 0, 0])
    assert metrics["positive_class"] == "anomaly (1)"
    assert metrics["isolation_forest"]["precision"] == pytest.approx(2 / 3)
    assert metrics["baseline"]["recall"] == pytest.approx(0.5)


def test_isolation_forest_reproducible_and_prediction_mapping_is_correct():
    frame = sample_frame(40)
    prepared, _ = prepare_dataset(frame)
    features = prepared.loc[prepared.rolling_mean.notna(), ["consumption", "rolling_mean", "rolling_std"]]
    first = train_anomaly_model(features, contamination=0.05, random_state=42)
    second = train_anomaly_model(features, contamination=0.05, random_state=42)
    np.testing.assert_array_equal(first.predict(features), second.predict(features))

    class KnownModel:
        def predict(self, values):
            return np.array([1, -1])

        def decision_function(self, values):
            return np.array([0.2, -0.3])

    result = predict_anomalies(KnownModel(), pd.DataFrame({
        "consumption": [1, 9], "rolling_mean": [1, 1], "rolling_std": [0.1, 0.1],
    }))
    assert result.model_prediction.tolist() == [1, -1]
    assert result.model_anomaly.tolist() == [False, True]


def test_unlabelled_run_saves_outputs_and_observes_shared_contract(tmp_path):
    source = tmp_path / "consumption.csv"
    frame = sample_frame(45)
    frame.loc[40, "consumption_kwh"] = 20
    frame.to_csv(source, index=False)
    output = tmp_path / "results"
    summary = run_experiment(
        source,
        output_dir=output,
        dataset_source="synthetic test fixture",
        reuse_terms="test-only",
        unit="kWh per hour",
        sampling_interval="1 hour",
        measurement_meaning="synthetic interval energy",
    )
    required = {"model", "baseline", "metrics", "anomaly_summary", "limitations", "output_files"}
    assert required.issubset(summary)
    assert summary["metrics"] is None
    assert summary["experiment"]["evaluation_type"] == "descriptive_in_sample"
    assert "in-sample" in summary["evaluation"]["method"]
    assert summary["model"]["parameters"]["random_state"] == 42
    assert summary["dataset"]["unit"] == "kWh per hour"
    assert summary["preprocessing"]["aggregation"].startswith("none")
    assert summary["baseline"]["summary"]["standard_deviation_multiplier"] == 2.0
    assert summary["anomaly_summary"]["representative_model_anomalies"]
    assert set(summary["output_files"]) == {"summary.json", "anomaly_results.csv", "anomaly_plot.png"}
    assert all((output / name).is_file() for name in summary["output_files"])
    stored = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    assert stored["metrics"] is None
    results = pd.read_csv(output / "anomaly_results.csv")
    assert "baseline_threshold" in results
    assert set(results.evaluation_partition) == {"descriptive_in_sample"}


def test_labelled_run_uses_chronological_holdout_and_reports_metrics(tmp_path):
    source = tmp_path / "labelled.csv"
    frame = sample_frame(40)
    frame["ground_truth"] = [0] * 36 + [1, 0, 1, 0]
    frame.to_csv(source, index=False)
    summary = run_experiment(source, label_column="ground_truth", output_dir=tmp_path / "out")
    assert summary["metrics"] is not None
    assert summary["metrics"]["positive_class"] == "anomaly (1)"
    assert summary["evaluation"]["evaluation_rows"] == summary["preprocessing"]["test_rows"]
    assert set(pd.read_csv(tmp_path / "out" / "anomaly_results.csv").evaluation_partition) == {"test"}


def test_controlled_synthetic_spike_is_pipeline_test_only(tmp_path):
    source = tmp_path / "spike.csv"
    frame = sample_frame(80)
    frame.loc[75, "consumption_kwh"] = 100
    frame.to_csv(source, index=False)
    summary = run_experiment(
        source,
        output_dir=tmp_path / "spike_results",
        experiment_name="Synthetic spike pipeline test",
        dataset_kind="synthetic",
        dataset_source="synthetic test fixture",
        reuse_terms="test-only",
    )
    results = pd.read_csv(tmp_path / "spike_results" / "anomaly_results.csv")
    assert summary["experiment"]["name"] == "Synthetic spike pipeline test"
    assert summary["experiment"]["evaluation_type"] == "synthetic_pipeline_test"
    assert summary["provenance"]["data_kind"] == "synthetic"
    assert summary["metrics"] is None
    assert any("not evidence of real-world" in text for text in summary["limitations"])
    assert results.loc[results.consumption.idxmax(), "model_anomaly"]


def test_labelled_run_does_not_report_metrics_for_single_class_test_segment(tmp_path):
    source = tmp_path / "single_class_test.csv"
    frame = sample_frame(30)
    frame["ground_truth"] = [1] * 21 + [0] * 9
    frame.to_csv(source, index=False)
    summary = run_experiment(source, label_column="ground_truth", output_dir=tmp_path / "out")
    assert summary["metrics"] is None
    assert "does not contain both" in summary["evaluation"]["metrics_note"]
