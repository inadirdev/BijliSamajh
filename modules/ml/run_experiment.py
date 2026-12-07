"""Run a reproducible anomaly inspection on one local CSV time series."""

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
from modules.ml.prepare_data import FEATURE_COLUMNS, inspect_dataset, load_dataset, prepare_dataset
from modules.ml.train_anomaly_model import train_anomaly_model

DEFAULT_OUTPUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "reports", "ml_results")
BASELINE_WINDOW = 5
BASELINE_STD_MULTIPLIER = 2.0


def _baseline_flags(frame):
    segments = frame["segment_id"] if "segment_id" in frame else pd.Series(0, index=frame.index)
    grouped = frame["consumption"].groupby(segments, sort=False)
    prior_mean = grouped.transform(
        lambda values: values.shift(1).rolling(BASELINE_WINDOW, min_periods=BASELINE_WINDOW).mean()
    )
    prior_std = grouped.transform(
        lambda values: values.shift(1).rolling(BASELINE_WINDOW, min_periods=BASELINE_WINDOW).std(ddof=1)
    )
    threshold = prior_mean + BASELINE_STD_MULTIPLIER * prior_std
    flags = frame["consumption"] > threshold
    return threshold, flags


def run_experiment(
    dataset_path,
    consumption_column=None,
    timestamp_column=None,
    label_column=None,
    output_dir=None,
    experiment_name="Isolation Forest vs rolling threshold",
    dataset_source=None,
    reuse_terms=None,
    dataset_access_date=None,
    dataset_subset=None,
    dataset_kind="unspecified",
    unit="unspecified",
    sampling_interval=None,
    measurement_meaning="selected numeric consumption measure",
    aggregation_interval=None,
    aggregation=None,
    qualitative_inspection_notes=None,
):
    if dataset_kind not in ("unspecified", "real", "synthetic"):
        raise ValueError("dataset_kind must be 'real', 'synthetic', or 'unspecified'.")
    raw = load_dataset(dataset_path)
    raw_inspection = inspect_dataset(raw)
    prepared, dataset_metadata = prepare_dataset(
        raw,
        consumption_column=consumption_column,
        timestamp_column=timestamp_column,
        label_column=label_column,
        window=BASELINE_WINDOW,
        unit=unit,
        sampling_interval=sampling_interval,
        measurement_meaning=measurement_meaning,
        aggregation_interval=aggregation_interval,
        aggregation=aggregation,
    )
    threshold, baseline_flags = _baseline_flags(prepared)
    eligible = prepared["rolling_mean"].notna() & threshold.notna()
    eligible_positions = np.flatnonzero(eligible.to_numpy())
    if len(eligible_positions) < 5:
        raise ValueError("At least five rows with a complete preceding feature/baseline window are required.")

    labelled = "ground_truth" in prepared
    if labelled:
        if len(eligible_positions) < 10:
            raise ValueError("At least 10 eligible labelled rows are required for chronological train/test evaluation.")
        split_at = max(5, int(len(eligible_positions) * 0.7))
        if split_at >= len(eligible_positions):
            split_at = len(eligible_positions) - 1
        train_positions = eligible_positions[:split_at]
        test_positions = eligible_positions[split_at:]
        fit_positions = train_positions
        evaluation_positions = test_positions
        evaluation_method = "chronological held-out final 30%; Isolation Forest fit on first 70% of eligible rows"
        evaluation_type = "held_out_labelled"
    else:
        fit_positions = eligible_positions
        evaluation_positions = eligible_positions
        split_at = None
        evaluation_method = "descriptive in-sample anomaly inspection; no ground-truth labels"
        evaluation_type = "descriptive_in_sample"

    contamination = min(0.05, max(1 / len(fit_positions), 0.01))
    model = train_anomaly_model(
        prepared.iloc[fit_positions][list(FEATURE_COLUMNS)],
        contamination=contamination,
        random_state=42,
    )
    inspected = prepared.iloc[evaluation_positions].copy().reset_index(drop=True)
    predictions = predict_anomalies(model, inspected)
    predictions["baseline_threshold"] = threshold.iloc[evaluation_positions].to_numpy(dtype=float)
    predictions["baseline_anomaly"] = baseline_flags.iloc[evaluation_positions].to_numpy(dtype=bool)
    predictions["evaluation_partition"] = "test" if labelled else "descriptive_in_sample"

    metrics = None
    metrics_note = "Classification metrics are not applicable because genuine labels were not supplied."
    if labelled:
        truth = predictions["ground_truth"].astype(int).tolist()
        if len(set(truth)) == 2:
            metrics = evaluate_predictions(
                truth,
                predictions["model_prediction"].astype(int).tolist(),
                predictions["baseline_anomaly"].astype(int).tolist(),
            )
            metrics_note = "Metrics use the held-out chronological test segment; positive class is anomaly (1)."
        else:
            metrics_note = "Metrics not reported: the held-out segment does not contain both normal and anomaly labels."

    model_flags = predictions["model_anomaly"].astype(bool).to_numpy()
    baseline_array = predictions["baseline_anomaly"].astype(bool).to_numpy()
    score_values = predictions["anomaly_score"].astype(float)
    flagged = predictions.loc[model_flags]
    representative = []
    for _, row in flagged.head(10).iterrows():
        representative.append({
            "timestamp_or_row": str(row["timestamp"]),
            "consumption": float(row["consumption"]),
            "anomaly_score": float(row["anomaly_score"]),
            "baseline_anomaly": bool(row["baseline_anomaly"]),
        })

    output_dir = output_dir or DEFAULT_OUTPUT_DIR
    os.makedirs(output_dir, exist_ok=True)
    csv_path = os.path.join(output_dir, "anomaly_results.csv")
    json_path = os.path.join(output_dir, "summary.json")
    plot_path = os.path.join(output_dir, "anomaly_plot.png")
    predictions.to_csv(csv_path, index=False)

    figure, axis = plt.subplots(figsize=(11, 4.5))
    x_values = np.arange(len(predictions))
    axis.plot(x_values, predictions["consumption"], color="#147d61", linewidth=1.5, label="Consumption")
    axis.scatter(x_values[model_flags], predictions.loc[model_flags, "consumption"], color="#d79423", marker="x", s=55, label="Isolation Forest anomaly")
    axis.set(
        title="Consumption pattern and Isolation Forest flags",
        xlabel="Evaluation row (chronological when timestamps exist)",
        ylabel=f"Consumption ({unit})",
    )
    axis.legend(loc="best")
    axis.grid(alpha=0.2)
    figure.tight_layout()
    figure.savefig(plot_path, dpi=140)
    plt.close(figure)

    limitations = [
        "Anomaly flags describe unusual values relative to this selected series and do not establish a faulty bill, meter problem, theft, tampering, overbilling, or a specific appliance cause.",
        "Without genuine anomaly labels, results are descriptive in-sample inspection and do not measure held-out predictive performance.",
        "Dataset labels, measurement meaning, units, access terms, and reuse rights must be verified from the source before interpreting or sharing results.",
        "A statistical threshold and Isolation Forest are screening methods; seasonal behavior, missing data, and meter/data errors can create false alerts.",
    ]
    if dataset_kind == "synthetic":
        limitations.append("Synthetic input is for pipeline testing only and is not evidence of real-world anomaly-detection performance.")
    if not dataset_source or not reuse_terms:
        limitations.append("Dataset source and reuse terms were not fully supplied; verify them before sharing data or results.")
    summary = {
        "experiment": {
            "name": experiment_name,
            "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "evaluation_type": "synthetic_pipeline_test" if dataset_kind == "synthetic" else evaluation_type,
        },
        "provenance": {
            "dataset_source": dataset_source or "Not supplied",
            "reuse_terms": reuse_terms or "Not supplied",
            "access_date": dataset_access_date or "Not supplied",
            "selected_file": os.path.basename(str(dataset_path)),
            "provided_path": str(dataset_path),
            "selected_subset": dataset_subset or "entire supplied CSV after documented row filtering",
            "data_kind": dataset_kind,
        },
        "dataset": {**dataset_metadata, "path": os.path.basename(str(dataset_path)), "inspection": raw_inspection},
        "preprocessing": {
            "measurement_meaning": measurement_meaning,
            "unit": unit,
            "sampling_interval_declared": sampling_interval,
            "aggregation": (
                f"{aggregation} into {aggregation_interval}"
                if aggregation_interval is not None
                else "none; source measurements retained at their recorded interval"
            ),
            "aggregation_input_rows": dataset_metadata["aggregation_input_rows"],
            "aggregation_output_rows": dataset_metadata["aggregation_output_rows"],
            "chronological_order": "timestamp ascending; stable source order when timestamps are absent",
            "dropped_rows": {
                "invalid_or_negative_consumption": dataset_metadata["dropped_invalid_or_negative_consumption_rows"],
                "invalid_timestamp": dataset_metadata["dropped_invalid_timestamp_rows"],
                "duplicate_timestamp": dataset_metadata["duplicate_timestamps_dropped_keep_first"],
                "total": dataset_metadata["dropped_rows_total"],
                "rolling_warmup_excluded_from_experiment": dataset_metadata["warmup_rows_without_history"],
                "timestamp_parse_failures": dataset_metadata["timestamp_parse_failures"],
            },
            "source_gap_count": dataset_metadata["source_gaps"]["gap_count"],
            "source_substantial_gap_count": dataset_metadata["source_gaps"]["substantial_gap_count"],
            "source_missing_intervals": dataset_metadata["source_gaps"]["missing_intervals"],
            "processing_gap_count": dataset_metadata["processing_gaps"]["gap_count"],
            "processing_missing_intervals": dataset_metadata["processing_gaps"]["missing_intervals"],
            "time_series_segments": dataset_metadata["segment_count"],
            "feature_window_observations": BASELINE_WINDOW,
            "evaluation_split": "first 70% train, final 30% test" if labelled else None,
            "train_rows": int(len(fit_positions)),
            "test_rows": int(len(evaluation_positions)) if labelled else None,
        },
        "evaluation": {
            "method": evaluation_method,
            "train_rows": int(len(fit_positions)),
            "evaluation_rows": int(len(evaluation_positions)),
            "metrics_note": metrics_note,
            "positive_class": "anomaly (1)" if labelled else None,
            "qualitative_inspection_notes": qualitative_inspection_notes or [],
        },
        "model": {
            "name": "IsolationForest",
            "parameters": {
                "contamination": contamination,
                "random_state": 42,
                "n_estimators": 100,
                "max_samples": "auto",
                "max_features": 1.0,
                "bootstrap": False,
                "features": list(FEATURE_COLUMNS),
                "training_rows": int(len(fit_positions)),
                "prediction_mapping": {"+1": "inlier/normal", "-1": "outlier/anomaly"},
            },
        },
        "baseline": {
            "name": "preceding_rolling_mean_plus_2_std",
            "summary": {
                "definition": "flag if current consumption > mean(previous 5 observations) + 2 * sample standard deviation(previous 5 observations)",
                "window_observations": BASELINE_WINDOW,
                "standard_deviation_multiplier": BASELINE_STD_MULTIPLIER,
                "initial_insufficient_history": "excluded from model and baseline comparison",
            },
        },
        "metrics": metrics,
        "anomaly_summary": {
            "rows": int(len(predictions)),
            "evaluation_rows": int(len(predictions)),
            "evaluation_type": "synthetic_pipeline_test" if dataset_kind == "synthetic" else evaluation_type,
            "model_anomalies": int(model_flags.sum()),
            "model_anomaly_rate_percent": round(float(model_flags.mean() * 100), 2),
            "baseline_anomalies": int(baseline_array.sum()),
            "baseline_anomaly_rate_percent": round(float(baseline_array.mean() * 100), 2),
            "model_score_min": float(score_values.min()),
            "model_score_median": float(score_values.median()),
            "model_score_max": float(score_values.max()),
            "representative_model_anomalies": representative,
        },
        "limitations": limitations,
        "output_files": ["summary.json", "anomaly_results.csv", "anomaly_plot.png"],
        "output_paths": {"summary": json_path, "results_csv": csv_path, "plot": plot_path},
    }
    with open(json_path, "w", encoding="utf-8") as summary_file:
        json.dump(summary, summary_file, indent=2, allow_nan=False)
    return summary


def main():
    parser = argparse.ArgumentParser(description="Compare a causal rolling threshold with Isolation Forest.")
    parser.add_argument("--dataset", required=True, help="Path to a local CSV dataset")
    parser.add_argument("--consumption-column", help="Exact consumption column name")
    parser.add_argument("--timestamp-column", help="Optional exact timestamp column name")
    parser.add_argument("--label-column", help="Optional genuine binary ground-truth anomaly-label column")
    parser.add_argument("--unit", default="unspecified", help="Unit stated by the dataset source; no conversion is performed")
    parser.add_argument("--sampling-interval", help="Declared source sampling interval, e.g. 1 minute")
    parser.add_argument("--measurement-meaning", default="selected numeric consumption measure", help="Documented meaning of the selected field")
    parser.add_argument("--aggregation", choices=("mean", "sum"), help="Optional interval aggregation; mean for power/rate, sum only for interval-energy units")
    parser.add_argument("--aggregation-interval", help="Pandas interval such as 15min or 1h; requires --aggregation and timestamps")
    parser.add_argument("--experiment-name", default="Isolation Forest vs rolling threshold")
    parser.add_argument("--dataset-source", help="Dataset source name or URL recorded for provenance")
    parser.add_argument("--reuse-terms", help="Dataset license or reuse terms recorded for provenance")
    parser.add_argument("--dataset-access-date", help="Date on which this selected dataset file was accessed")
    parser.add_argument("--dataset-subset", help="Description of the selected household/date subset")
    parser.add_argument("--dataset-kind", choices=("unspecified", "real", "synthetic"), default="unspecified", help="Identify synthetic pipeline tests explicitly")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR, help="Folder for summary, CSV and plot")
    args = parser.parse_args()
    summary = run_experiment(
        args.dataset,
        consumption_column=args.consumption_column,
        timestamp_column=args.timestamp_column,
        label_column=args.label_column,
        output_dir=args.output_dir,
        experiment_name=args.experiment_name,
        dataset_source=args.dataset_source,
        reuse_terms=args.reuse_terms,
        dataset_access_date=args.dataset_access_date,
        dataset_subset=args.dataset_subset,
        dataset_kind=args.dataset_kind,
        unit=args.unit,
        sampling_interval=args.sampling_interval,
        measurement_meaning=args.measurement_meaning,
        aggregation_interval=args.aggregation_interval,
        aggregation=args.aggregation,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
