# ML dataset and experiment notes

## Preferred source

The project guide identifies the Residential Energy and Weather Data Pakistan (REWDP / REWD-P) resource from the LUMS Energy Institute as the preferred starting point:

<https://lei.lums.edu.pk/datasets/residential-energy-and-weather-data-pakistan.html>

The LUMS page describes REWD-P as open-source and links energy, weather, and metadata downloads. The LUMS page was inspected, but the linked metadata workbook could not be opened or inspected during this review. Its contents, schema, household metadata, and licensing details therefore remain unverified. No specific license or unrestricted redistribution rights have been established. Verify the applicable terms for the exact files before sharing the dataset or derived reports. The experiment used a locally supplied file and did not download or include the dataset in this repository.

## Current local repository state

No REWDP CSV files are currently present under `data/rewdp_sample/`. That directory is ignored by Git except for its README. A previously committed inspection report describes a scan of 69 household CSVs, but those source files are not available in this checkout; the report is historical context and is not independently reproducible from the current repository.

The real-data run in `reports/ml_results/` used the supplied external file `E:\Datasets\REWD-P\Lahore\lahore_House1.csv` on 2026-12-07. It retained all 469,149 rows, used `Usage (kW)` without conversion or aggregation, and evaluated 469,069 rows after segment-specific rolling warm-up. The timestamps in the CSV are mixed-format but timezone-naive; their source timezone is unspecified. Forecasting models and reports elsewhere in the repository are separate next-hour kW forecasting work and are not anomaly-detection results.

The LUMS metadata workbook linked from the source page was not accessible for inspection during this review. Its schema, contents, household metadata, and any license statements in that workbook have not been verified. The saved run records the local analysis and the unresolved reuse terms; it does not establish permission to redistribute the dataset or outputs.

The raw timestamps contain 15 gaps totaling 56,451 missing one-minute intervals, forming 16 rolling segments. In particular, the interval from `2024-06-27 23:59:00` to `2024-07-02 00:00:00` is 4 days and 1 minute long and contains 5,760 missing one-minute readings. No missing intervals were filled.

LUMS describes the dataset as open-source and describes one-minute household and appliance-level records. The exact license, redistribution permissions, and precise semantics of this file's `Usage (kW)` column were not established. The saved results are descriptive and unlabeled; they are not ground-truth anomaly performance metrics.

## Input and preprocessing contract

The current runner accepts a local CSV and can receive exact consumption, timestamp, and label column names. Automatic selection is limited to a unique exact normalized name from a short candidate list; ambiguous or unknown consumption columns require an explicit selection.

Record the following for every actual run in its command and saved summary:

- Source URL/name, access date, selected files/subset, attribution, and verified reuse terms.
- Selected consumption, timestamp, and genuine-label columns.
- What the measurement represents, its unit, and its sampling interval.
- Sampling cadence, date range, missing/invalid rows, duplicates, and available labels.
- Any aggregation performed by the runner. It retains source measurements as-is unless an interval and aggregation method are explicitly supplied; it performs no unit conversion. `mean` is intended for rate/power samples such as kW. `sum` is allowed only when the documented unit is interval energy (Wh/kWh/MWh).

The original command used for the completed Lahore House 1 run could not be recovered from accessible terminal history, project logs, or repository records. Do not treat the following as the historical command. It is a recommended command for reproducing the recorded configuration from the repository root, after independently resolving dataset access and reuse terms. The reuse-terms argument records the current uncertainty; it is not a license or permission statement.

```powershell
python -m modules.ml.run_experiment `
  --dataset "E:\Datasets\REWD-P\Lahore\lahore_House1.csv" `
  --consumption-column "Usage (kW)" `
  --timestamp-column "datetime" `
  --unit "kW" `
  --sampling-interval "1 minute" `
  --measurement-meaning "Usage (kW) household-level candidate; exact gross/net channel semantics are not established by available metadata" `
  --dataset-source "LUMS Energy Institute REWD-P: https://lei.lums.edu.pk/datasets/residential-energy-and-weather-data-pakistan.html" `
  --reuse-terms "LUMS describes REWD-P as open-source; a specific license and redistribution terms were not identified. Local analysis only; redistribution is not assumed." `
  --dataset-access-date "2026-12-07" `
  --dataset-subset "Lahore House 1, complete supplied CSV" `
  --dataset-kind real `
  --output-dir "reports/ml_results"
```

The current preprocessing policy excludes missing, non-numeric, non-finite, or negative consumption readings; excludes invalid timestamps when a timestamp column is selected; keeps the first valid row for duplicate timestamps; and sorts valid timestamped rows chronologically. Exclusion counts and cadence assessment are included in the summary. Confirm that this negative-value policy suits the selected source field before a real run; a field with a different sign convention needs an explicit decision.

Features and the baseline use the preceding five observations. Initial rows without a complete history window are excluded from model fitting and comparison. The baseline is fixed at preceding rolling mean plus two times preceding sample standard deviation.

## Evaluation and interpretation

Isolation Forest uses `random_state=42`; the run summary records contamination, parameters, feature names, and the `+1`/`-1` mapping. Genuine labels are required for classification metrics. Labeled data uses a chronological 70/30 train/test split; metrics are withheld if the held-out rows do not contain both classes or if labels are invalid/incomplete.

Without genuine labels, the experiment fits and inspects the eligible series in-sample. It reports anomaly counts/rates, score summaries, representative flagged rows, and explicitly does not report accuracy, precision, recall, F1, or a confusion matrix. Controlled synthetic spikes belong only in pipeline tests. Pass `--dataset-kind synthetic` (or `dataset_kind="synthetic"`) so the saved summary marks the run `synthetic_pipeline_test` and states that it is not evidence of real-world performance.

An anomaly flag is a prompt to inspect an unusual pattern. It does not prove a faulty bill, meter problem, theft, tampering, overbilling, or a specific appliance cause. Missing data, expected time patterns, source semantics, and measurement errors can cause false alerts.

Large or restricted data files must remain out of Git. Place a permitted local subset under `data/rewdp_sample/`, document it, and use a temporary output folder for synthetic tests.
