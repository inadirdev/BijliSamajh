"""Run a reproducible Isolation Forest experiment against a local CSV."""

import argparse
import json
import os
from datetime import datetime, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from modules.ml.evaluate import evaluate_predictions
from modules.ml.predict import predict_anomalies
from modules.ml.prepare_data import load_dataset, prepare_dataset
from modules.ml.train_anomaly_model import train_anomaly_model

DEFAULT_OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "reports", "ml_results")


def run_experiment(
    dataset_path,
    consumption_column=None,
    timestamp_column=None,
    label_column=None,
    output_dir=None,
    experiment_name="Isolation Forest vs rolling threshold",
    dataset_source=None,
    reuse_terms=None,
):
    raw = load_dataset(dataset_path)
    prepared, dataset_metadata = prepare_dataset(raw, consumption_column, timestamp_column, label_column)
    features = prepared[["consumption", "rolling_mean", "rolling_std"]]
    threshold = prepared["rolling_mean"] + 2 * prepared["rolling_std"]
    baseline_flags = (prepared["consumption"] > threshold).to_numpy(dtype=bool)

    contamination = min(0.05, max(1 / len(prepared), 0.01))
    split_at = None
    if "ground_truth" in prepared:
        if len(prepared) < 10:
            raise ValueError("At least 10 prepared rows are required for a chronological train/test evaluation split.")
        split_at = max(5, int(len(prepared) * 0.7))
        if split_at >= len(prepared):
            split_at = len(prepared) - 1
        model = train_anomaly_model(features.iloc[:split_at], contamination=contamination, random_state=42)
    else:
        model = train_anomaly_model(features, contamination=contamination, random_state=42)
    results = predict_anomalies(model, prepared)
    results["baseline_anomaly"] = baseline_flags

    metrics = None
    if "ground_truth" in results:
        metrics = evaluate_predictions(
            results["ground_truth"].iloc[split_at:].tolist(),
            results["model_anomaly"].iloc[split_at:].astype(int).tolist(),
            results["baseline_anomaly"].iloc[split_at:].astype(int).tolist(),
        )

    output_dir = output_dir or DEFAULT_OUTPUT_DIR
    os.makedirs(output_dir, exist_ok=True)
    csv_path = os.path.join(output_dir, "anomaly_results.csv")
    json_path = os.path.join(output_dir, "summary.json")
    plot_path = os.path.join(output_dir, "anomaly_plot.png")
    results.to_csv(csv_path, index=False)

    figure, axis = plt.subplots(figsize=(11, 4.5))
    x_values = np.arange(len(results))
    axis.plot(x_values, results["consumption"], color="#147d61", linewidth=1.5, label="Consumption")
    model_mask = results["model_anomaly"].to_numpy(dtype=bool)
    axis.scatter(x_values[model_mask], results.loc[model_mask, "consumption"], color="#d79423", marker="x", s=55, label="Isolation Forest flag")
    axis.set(title="Consumption pattern and Isolation Forest flags", xlabel="Prepared row (chronological when timestamps exist)", ylabel="Consumption (source units)")
    axis.legend(loc="best")
    axis.grid(alpha=0.2)
    figure.tight_layout()
    figure.savefig(plot_path, dpi=140)
    plt.close(figure)

    limitations = [
        "Dataset anomaly labels and results are meaningful only if the supplied data and labels are valid and appropriately licensed.",
        "If no genuine ground-truth labels were supplied, accuracy/precision/recall/F1 are not reported; anomaly flags are descriptive, not validated performance.",
        "Flags describe patterns relative to this dataset and do not prove a faulty bill, overbilling, theft, or meter tampering.",
        "The baseline and Isolation Forest use the same selected consumption series and are intended as a small reproducible prototype, not a household forecast.",
    ]
    if not dataset_source or not reuse_terms:
        limitations.append("Dataset source and reuse terms were not fully supplied; verify them before sharing data or results.")
    summary = {
        "experiment": {
            "name": experiment_name,
            "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        },
        "provenance": {
            "dataset_source": dataset_source or "Not supplied",
            "reuse_terms": reuse_terms or "Not supplied",
        },
        "dataset": {**dataset_metadata, "path": os.path.basename(str(dataset_path))},
        "preprocessing": {
            "numeric_missing_consumption": "dropped",
            "timestamps": "sorted when detected",
            "feature_window": 5,
            "evaluation_split": "first 70% train, final 30% test" if split_at is not None else None,
            "train_rows": int(split_at) if split_at is not None else int(len(prepared)),
            "test_rows": int(len(prepared) - split_at) if split_at is not None else None,
        },
        "model": {"name": "IsolationForest", "parameters": {"contamination": contamination, "random_state": 42, "features": ["consumption", "rolling_mean", "rolling_std"], "training_rows": int(split_at) if split_at is not None else int(len(prepared))}},
        "baseline": {"name": "rolling_mean_plus_2_std", "summary": {"definition": "flag if consumption > trailing rolling mean + 2 * trailing rolling standard deviation"}},
        "metrics": metrics,
        "anomaly_summary": {
            "rows": int(len(results)),
            "model_anomalies": int(model_mask.sum()),
            "model_anomaly_rate_percent": round(float(model_mask.mean() * 100), 2),
            "baseline_anomalies": int(baseline_flags.sum()),
            "baseline_anomaly_rate_percent": round(float(baseline_flags.mean() * 100), 2),
            "model_score_min": float(results["anomaly_score"].min()),
            "model_score_max": float(results["anomaly_score"].max()),
        },
        "limitations": limitations,
        "output_files": ["summary.json", "anomaly_results.csv", "anomaly_plot.png"],
    }
    with open(json_path, "w", encoding="utf-8") as summary_file:
        json.dump(summary, summary_file, indent=2, allow_nan=False)
    return summary


def main():
    parser = argparse.ArgumentParser(description="Compare a rolling threshold baseline with Isolation Forest.")
    parser.add_argument("--dataset", required=True, help="Path to a local CSV dataset")
    parser.add_argument("--consumption-column", help="Consumption column; auto-detected only by common names")
    parser.add_argument("--timestamp-column", help="Optional timestamp column")
    parser.add_argument("--label-column", help="Optional genuine binary ground-truth anomaly-label column")
    parser.add_argument("--experiment-name", default="Isolation Forest vs rolling threshold", help="Name recorded in the experiment summary")
    parser.add_argument("--dataset-source", help="Dataset source name or URL recorded for provenance")
    parser.add_argument("--reuse-terms", help="Dataset license or reuse terms recorded for provenance")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR, help="Folder for summary, CSV and plot")
    args = parser.parse_args()
    summary = run_experiment(
        args.dataset,
        args.consumption_column,
        args.timestamp_column,
        args.label_column,
        args.output_dir,
        args.experiment_name,
        args.dataset_source,
        args.reuse_terms,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
