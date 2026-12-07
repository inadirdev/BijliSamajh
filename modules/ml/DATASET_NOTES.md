# ML dataset and experiment notes

## Preferred source

The project guide identifies the Residential Energy and Weather Data Pakistan (REWDP / REWD-P) resource from the LUMS Energy Institute as the preferred starting point:

<https://lei.lums.edu.pk/datasets/residential-energy-and-weather-data-pakistan.html>

The prior source check recorded on 2026-12-05 did not establish a specific license or redistribution terms. Verify the current access instructions, license, attribution, and permitted use for the exact files selected before using or sharing results. This implementation did not download or include the dataset.

## Current local repository state

No REWDP CSV files are currently present under `data/rewdp_sample/`. That directory is ignored by Git except for its README. A previously committed inspection report describes a scan of 69 household CSVs, but those source files are not available in this checkout; the report is historical context and is not independently reproducible from the current repository.

No real-dataset anomaly experiment has been run or recorded here. Forecasting models and reports under the repository are separate next-hour kW forecasting work and are not anomaly-detection results.

## Input and preprocessing contract

The current runner accepts a local CSV and can receive exact consumption, timestamp, and label column names. Automatic selection is limited to a unique exact normalized name from a short candidate list; ambiguous or unknown consumption columns require an explicit selection.

Record the following for every actual run in its command and saved summary:

- Source URL/name, access date, selected files/subset, attribution, and verified reuse terms.
- Selected consumption, timestamp, and genuine-label columns.
- What the measurement represents, its unit, and its sampling interval.
- Sampling cadence, date range, missing/invalid rows, duplicates, and available labels.
- Any aggregation performed by the runner. It retains source measurements as-is unless an interval and aggregation method are explicitly supplied; it performs no unit conversion. `mean` is intended for rate/power samples such as kW. `sum` is allowed only when the documented unit is interval energy (Wh/kWh/MWh).

The current preprocessing policy excludes missing, non-numeric, non-finite, or negative consumption readings; excludes invalid timestamps when a timestamp column is selected; keeps the first valid row for duplicate timestamps; and sorts valid timestamped rows chronologically. Exclusion counts and cadence assessment are included in the summary. Confirm that this negative-value policy suits the selected source field before a real run; a field with a different sign convention needs an explicit decision.

Features and the baseline use the preceding five observations. Initial rows without a complete history window are excluded from model fitting and comparison. The baseline is fixed at preceding rolling mean plus two times preceding sample standard deviation.

## Evaluation and interpretation

Isolation Forest uses `random_state=42`; the run summary records contamination, parameters, feature names, and the `+1`/`-1` mapping. Genuine labels are required for classification metrics. Labeled data uses a chronological 70/30 train/test split; metrics are withheld if the held-out rows do not contain both classes or if labels are invalid/incomplete.

Without genuine labels, the experiment fits and inspects the eligible series in-sample. It reports anomaly counts/rates, score summaries, representative flagged rows, and explicitly does not report accuracy, precision, recall, F1, or a confusion matrix. Controlled synthetic spikes belong only in pipeline tests. Pass `--dataset-kind synthetic` (or `dataset_kind="synthetic"`) so the saved summary marks the run `synthetic_pipeline_test` and states that it is not evidence of real-world performance.

An anomaly flag is a prompt to inspect an unusual pattern. It does not prove a faulty bill, meter problem, theft, tampering, overbilling, or a specific appliance cause. Missing data, expected time patterns, source semantics, and measurement errors can cause false alerts.

Large or restricted data files must remain out of Git. Place a permitted local subset under `data/rewdp_sample/`, document it, and use a temporary output folder for synthetic tests.
