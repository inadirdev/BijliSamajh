import json

import pandas as pd
import pytest

from modules.ml.prepare_data import prepare_dataset
from modules.ml.run_experiment import run_experiment


def test_prepare_dataset_creates_finite_features_and_reports_dropped_rows():
    prepared, metadata = prepare_dataset(pd.DataFrame({"timestamp": ["2026-01-03", "2026-01-01", "2026-01-02", "2026-01-04", "2026-01-05", "2026-01-06", "2026-01-06"], "consumption_kwh": [5, 1, None, 3, 4, 20, 99]}))
    assert len(prepared) == 5
    assert prepared[["consumption", "rolling_mean", "rolling_std"]].notna().all().all()
    assert metadata["missing_consumption_rows_dropped"] == 1
    assert metadata["duplicate_timestamp_rows_dropped"] == 1
    assert prepared["timestamp"].iloc[0].startswith("2026-01-01")


def test_run_experiment_saves_summary_csv_plot_and_does_not_invent_metrics(tmp_path):
    source = tmp_path / "consumption.csv"
    pd.DataFrame({"timestamp": pd.date_range("2026-01-01", periods=30), "consumption_kwh": [1, 2, 1, 2, 1, 1, 2, 1, 2, 1] * 2 + [20, 1, 2, 1, 2, 1, 2, 1, 2, 1]}).to_csv(source, index=False)
    output = tmp_path / "results"
    summary = run_experiment(source, output_dir=output)
    assert summary["metrics"] is None
    assert summary["model"]["parameters"]["random_state"] == 42
    assert summary["anomaly_summary"]["rows"] == 30
    assert summary["experiment"]["name"] == "Isolation Forest vs rolling threshold"
    assert summary["provenance"]["dataset_source"] == "Not supplied"
    assert summary["provenance"]["reuse_terms"] == "Not supplied"
    assert summary["preprocessing"]["train_rows"] == 30
    assert summary["preprocessing"]["test_rows"] is None
    assert summary["limitations"][-1].startswith("Dataset source and reuse terms")
    assert (output / "summary.json").is_file()
    assert (output / "anomaly_results.csv").is_file()
    assert (output / "anomaly_plot.png").is_file()
    assert json.loads((output / "summary.json").read_text(encoding="utf-8"))["metrics"] is None


def test_unknown_consumption_column_requires_explicit_selection():
    with pytest.raises(ValueError, match="consumption column"):
        prepare_dataset(pd.DataFrame({"meter_id": range(6), "reading": range(6)}))


def test_labelled_experiment_uses_a_held_out_test_segment(tmp_path):
    source = tmp_path / "labelled.csv"
    pd.DataFrame({
        "timestamp": pd.date_range("2026-01-01", periods=20),
        "consumption_kwh": [1, 2, 1, 2, 1] * 4,
        "ground_truth": [0] * 18 + [1, 0],
    }).to_csv(source, index=False)
    summary = run_experiment(
        source,
        output_dir=tmp_path / "labelled_results",
        experiment_name="labelled test",
        dataset_source="test fixture",
        reuse_terms="test-only",
    )
    assert summary["metrics"] is not None
    assert summary["preprocessing"]["evaluation_split"] == "first 70% train, final 30% test"
    assert summary["model"]["parameters"]["training_rows"] == 14
    assert summary["preprocessing"]["train_rows"] == 14
    assert summary["preprocessing"]["test_rows"] == 6
    assert summary["experiment"]["name"] == "labelled test"
    assert summary["provenance"] == {
        "dataset_source": "test fixture",
        "reuse_terms": "test-only",
    }