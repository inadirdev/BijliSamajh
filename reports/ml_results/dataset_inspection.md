# REWD-P dataset inspection

**Inspected:** 2026-12-06  |  **Scope:** read-only scan of every top-level household CSV in `data/rewdp_sample/`  |  **Training:** not run

## Executive summary

- Scanned **69 CSV files** across **6 city folders**, totaling **35,734,531 parsed data rows** and **2,711,368,409 bytes** (~2.71 GB). No CSV parse failures occurred.
- The common time column is `datetime` in all files. All **35,734,531** timestamp values parsed; formats were **37,426** date-only and **35,697,105** full timestamps. The observed timestamps follow a nominal one-minute cadence.
- Best total-load **candidate**: `Usage (kW)` (66 files), with `Usage..kW.` (2 files) and `Usage_kW` (1 file). Headers state kW, but local documentation does not define whether `Usage` is whole-house gross/net load or explain its measurement semantics. Treat it as a candidate, not a confirmed total-consumption field, until the source data dictionary is checked.
- Additional room/appliance/circuit-like channels are present. Their names and combinations vary by household; they are not a consistent, complete appliance schema and should not be combined or compared across homes without verified mappings.
- Across the scanned files (including repeated Peshawar copies): **10,322,669 missing measurement cells** in **51 files**; **330,900 duplicate timestamp rows** in **9 files**; **5,243 gaps greater than one minute**, corresponding to an estimated **578,670 absent one-minute slots**. No missing/invalid timestamps or out-of-order rows were found.
- Ten Peshawar file pairs are byte-for-byte identical (SHA-256 verified); the 20 names represent 10 distinct file contents. Peshawar file-level and overall totals count both copies because every CSV was inspected.
- No non-numeric or non-finite measurement values were found. There are **683,125 negative readings**, all in columns named `Generation (kW)` / `Generation (KW)`; without the sign convention they are not classified as invalid.
- No ground-truth anomaly-label columns were present. This dataset contains no bill amounts, bill documents, or billing verification labels; consumption anomalies cannot establish overbilling, theft, or meter tampering.

## Inventory and per-city coverage

| City | CSV files | Parsed rows | Exact header schemas | Date range | Duplicate timestamps | Estimated missing 1-min slots | Files with missing measurements |
|---|---:|---:|---:|---|---:|---:|---:|
| Islamabad | 10 | 5,104,627 | 10 | 2023-09-02 00:00:00 - 2024-10-31 23:59:00 | 44 | 11,628 | 6 |
| Karachi | 10 | 5,254,489 | 10 | 2023-09-02 12:07:00 - 2024-10-31 23:59:00 | 22,949 | 2,375 | 7 |
| Lahore | 10 | 5,127,995 | 10 | 2023-11-01 00:00:00 - 2024-11-19 21:59:00 | 7,923 | 105,567 | 5 |
| Multan | 10 | 5,330,402 | 10 | 2023-09-16 00:00:00 - 2024-11-06 10:00:00 | 360 | 1,439 | 8 |
| Peshawar | 20 | 10,054,938 | 10 | 2023-10-01 00:00:00 - 2024-10-30 23:59:00 | 0 | 16,424 | 20 |
| Skardu | 9 | 4,862,080 | 9 | 2023-07-16 00:00:00 - 2024-11-28 23:59:00 | 299,624 | 441,237 | 5 |

There are **56 distinct exact header layouts** and **97 unique column names** across the collection. `datetime` is consistent, but no one exact total-load header is shared by every file because of the three variants above. The summary CSV records the exact ordered columns and inferred type for each household file.

### Candidate consumption fields and units

| Header as stored | Files | Non-missing values | Missing values | Observed numeric range | Unit evidence / interpretation |
|---|---:|---:|---:|---:|---|
| `Usage (kW)` | 66 | 33,332,692 | 686,735 | 0 to 18.89795 | Header explicitly includes kW; semantics as a whole-house total are not defined by the local README. |
| `Usage_kW` | 1 | 490,920 | 0 | 0 to 2.60936667 | Header explicitly includes kW; semantics as a whole-house total are not defined by the local README. |
| `Usage..kW.` | 2 | 1,220,101 | 4,083 | 0 to 11.8757333 | Header explicitly includes kW; semantics as a whole-house total are not defined by the local README. |

`kW` is power, not energy (`kWh`). Do not sum values into energy or treat this field as a verified utility-meter total without dataset documentation that specifies measurement/averaging semantics and generation handling.

## Columns, types, and structure

- `datetime`: parseable date/time column in every file; inferred as datetime after parsing.
- Measurement columns are numeric/float-compatible throughout; no non-numeric or infinite values were found. Inferred per-file dtypes are in `inferred_data_types_json` in the summary CSV.
- There are **96 distinct measurement-column labels**. Besides the Usage-like candidate, headers include household-specific room/circuit/appliance groupings (for example `Kitchen (kW)`, `BR_AC (kW)`, `UPS + Washing Machine (kW)`, and `Room_1 + Washroom (kW)`) and two `Generation` variants. Some channel labels combine several devices, so individual appliance readings are not always separable.
- Two files are Usage-only; the remaining files contain additional channels. Exact column lists for all 69 files are in the summary CSV and repeated with each five-row preview in Appendix A.

## Data-quality findings

### Missing readings

- Missing values are represented by `NA`/blank-like cells. **10,322,669 measurement cells** are missing across **51 of 69 files**. This count includes both copies of each verified duplicate Peshawar pair.
- Usage-like candidate fields have **690,818 missing values total**: `Usage (kW)` 686,735; `Usage..kW.` 4,083; `Usage_kW` 0. Per-file and per-column missing counts are in the summary CSV.
- Missingness often occurs in blocks shared by a household's columns; these should not be silently filled with zero or interpolated without an explicit preprocessing rule. Missing appliance channels also vary by household.

### Timestamps and duplicates

- Timestamp formats observed: **37,426** values formatted as `YYYY-MM-DD` and **35,697,105** as `YYYY-MM-DD HH:MM:SS`; no other nonempty format, invalid timestamp, or missing timestamp was found.
- All rows were in chronological order within each file. Duplicate timestamp rows: **330,900** across **9 files**. Duplicates are extra occurrences beyond one per unique timestamp.
- Observed gaps greater than one minute: **5,243**; estimated missing slots on an expected one-minute grid: **578,670**. This is a grid-based estimate from sorted unique times, not an imputed reading count. File-specific counts are in the summary CSV.
- Timestamp span across all files: `2023-07-16 00:00:00` through `2024-11-28 23:59:00`. Coverage varies by household; several files are shorter than a year, and some extend beyond the common 2023-11 to 2024-10 period.

### Numeric anomalies and duplicated files

- Numeric parse errors: **0**; non-finite values: **0**; negative measurement values: **683,125**. Negative values occur only in `Generation (kW)` (511,160) or `Generation (KW)` (171,965). They require the dataset's generation sign convention before interpretation; they are not automatically erroneous.
- Exact duplicate-content Peshawar pairs, verified by SHA-256:
  - `Peshawar\House21.csv` = `Peshawar\peshawar_House21.csv`
  - `Peshawar\House22.csv` = `Peshawar\peshawar_House22.csv`
  - `Peshawar\House23.csv` = `Peshawar\peshawar_House23.csv`
  - `Peshawar\House24.csv` = `Peshawar\peshawar_House24.csv`
  - `Peshawar\House25.csv` = `Peshawar\peshawar_House25.csv`
  - `Peshawar\House26.csv` = `Peshawar\peshawar_House26.csv`
  - `Peshawar\House27.csv` = `Peshawar\peshawar_House27.csv`
  - `Peshawar\House28.csv` = `Peshawar\peshawar_House28.csv`
  - `Peshawar\House29.csv` = `Peshawar\peshawar_House29.csv`
  - `Peshawar\House30.csv` = `Peshawar\peshawar_House30.csv`
- Unusually high values are not labeled invalid solely from their magnitude; no verified operating bounds or sensor validation metadata were supplied.

## Appliance-level readings and suitable anomaly features

Additional columns are present as separate room/appliance/circuit or grouped-device readings. Examples include Kitchen, room labels, AC circuits, UPS, fridge, water pump, washing machine, and combined channels such as `Iron + Water Pump`. They are separate from the Usage-like column, but the data does not establish that the channels cover every load or that their sum equals Usage. Some files also include generation values. Do not combine import/export registers or infer missing components.

For a later, separately approved experiment (not run in this inspection), use one household at a time and consider:
1. A verified total-load series in kW, with household ID kept as grouping metadata; do not pool households as if scales and schemas were identical.
2. Causal lags and rolling median/mean/standard deviation at short windows, plus change from the previous reading and robust deviations from the same household's time-of-day/day-of-week profile. The project pipeline already has a minimal five-row rolling mean/std feature path, but it does not resolve dataset semantics or quality issues.
3. Time-of-day and day-of-week features, after verifying local timezone and daylight-saving assumptions; retain timestamp-gap indicators and missingness indicators.
4. Daily/weekly summaries or energy estimates only after confirming that kW readings are the intended power measurement and integrating over actual elapsed time; deduplicate timestamps and handle gaps first.
5. Optional per-channel/submeter features only within a household and only after documenting channel identity, units, coverage, sign convention, and mapping. Avoid cross-home appliance comparisons from similarly named but non-equivalent circuits.

These features can surface patterns for investigation only. An anomaly flag is not evidence of electricity theft, meter tampering, or incorrect billing. This dataset provides no bill records or ground-truth anomaly labels for validating those claims.

## Provenance and Git safety

- `data/rewdp_sample/README.md` is a placeholder asking for the source, access date, license, subset, and columns; it does not define the measurements or reuse terms. The repository's `modules/ml/DATASET_NOTES.md` records the REWD-P source page and notes that no specific license text/reuse terms were verified. Confirm source metadata and permission before redistribution or sharing results.
- The dataset was not modified. The existing `.gitignore` rule excludes `data/rewdp_sample/*` except its README; a sample CSV was confirmed ignored by Git. No files were staged or committed.
- No model was trained, no predictions or performance metrics were generated, and no application code was changed.

## Inspection outputs

- Per-household summary: `reports/ml_results/dataset_inspection_summary.csv` (69 rows, one per CSV). It contains exact file paths, row counts, date range, column names/types, missingness, timestamp formats/quality, numeric issues, and exact duplicate-pair notes.
- Appendix A contains the first five rows of each CSV, not just one sample per city.

## Appendix A - first five rows of every household CSV

### `data\rewdp_sample\Islamabad\islamabad_House41.csv`

| datetime | Usage (kW) |
| --- | --- |
| 2023-11-01 | 0.63 |
| 2023-11-01 00:01:00 | 0.64 |
| 2023-11-01 00:02:00 | 0.63 |
| 2023-11-01 00:03:00 | 0.63 |
| 2023-11-01 00:04:00 | 0.52 |

### `data\rewdp_sample\Islamabad\islamabad_House42.csv`

| datetime | Usage (kW) | FF (kW) | DR_AC (kW) | BR_AC (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.596266667 | 0.181883333 | 0.003916667 | 0.006433333 | 0.334333333 |
| 2023-11-01 00:01:00 | 0.56995 | 0.181533333 | 0.0037 | 0.0058 | 0.3091 |
| 2023-11-01 00:02:00 | 0.44465 | 0.181566667 | 0.002733333 | 0.003883333 | 0.1855 |
| 2023-11-01 00:03:00 | 0.444883333 | 0.181983333 | 0.003566667 | 0.00445 | 0.185433334 |
| 2023-11-01 00:04:00 | 0.444916667 | 0.181216667 | 0.002666667 | 0.004183333 | 0.185716667 |

### `data\rewdp_sample\Islamabad\islamabad_House43.csv`

| datetime | Usage (kW) | Water Pump_1 (kW) | Kitchen (kW) | Water Pump_2 (kW) |
| --- | --- | --- | --- | --- |
| 2023-11-01 | 0.02255 | 0.00025 | 0.000533 | 0.000367 |
| 2023-11-01 00:01:00 | 0.022616667 | 0.000133 | 6e-04 | 5e-04 |
| 2023-11-01 00:02:00 | 0.022633333 | 2e-04 | 7e-04 | 0.000417 |
| 2023-11-01 00:03:00 | 0.022633333 | 2e-04 | 0.000567 | 0.00045 |
| 2023-11-01 00:04:00 | 0.02255 | 0.000183 | 0.000267 | 4e-04 |

### `data\rewdp_sample\Islamabad\islamabad_House44.csv`

| datetime | Usage (kW) | Geyser (kW) | Water Pump_1 (kW) | UPS + Fridge (kW) | Water Pump_2 (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.033666667 | 0.000433 | 0.00025 | 0.001033333 | 0.000717 |
| 2023-11-01 00:01:00 | 0.033816667 | 0.000233 | 0.000367 | 0.001116667 | 0.000767 |
| 2023-11-01 00:02:00 | 0.033066667 | 5e-05 | 0.000433 | 0.001116667 | 0.000533 |
| 2023-11-01 00:03:00 | 0.032916667 | 0.000633 | 0.00065 | 0.001 | 0.000517 |
| 2023-11-01 00:04:00 | 0.0334 | 0.000217 | 0.000183 | 0.001183333 | 0.001016667 |

### `data\rewdp_sample\Islamabad\islamabad_House45.csv`

| datetime | Usage (kW) | Water Pump (kW) | Washing Machine (kW) | BR_AC (kW) | Fridge (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.10509 | 0.0109 | 0.01498 | 0.00305 | 0.05551 |
| 2023-11-01 00:01:00 | 0.08147 | 0.0109 | 0.015 | 0.00307 | 0.03107 |
| 2023-11-01 00:02:00 | 0.05034 | 0.01089 | 0.01497 | 0.00312 | 0.00049 |
| 2023-11-01 00:03:00 | 0.05042 | 0.01089 | 0.01496 | 0.00311 | 0.00051 |
| 2023-11-01 00:04:00 | 0.05037 | 0.01089 | 0.01494 | 0.00314 | 0.0005 |

### `data\rewdp_sample\Islamabad\islamabad_House46.csv`

| datetime | Usage (kW) | BR_AC (kW) | Fridge (kW) | Lights + Fans (kW) |
| --- | --- | --- | --- | --- |
| 2023-11-01 | 0.248016667 | 0.0011 | 0.0746 | 0.105033333 |
| 2023-11-01 00:01:00 | 0.248 | 0.001116667 | 0.074416667 | 0.106383333 |
| 2023-11-01 00:02:00 | 0.248183333 | 0.0011 | 0.0746 | 0.10675 |
| 2023-11-01 00:03:00 | 0.24825 | 0.001033333 | 0.074333333 | 0.107183333 |
| 2023-11-01 00:04:00 | 0.247066667 | 0.00085 | 0.074416667 | 0.106666667 |

### `data\rewdp_sample\Islamabad\islamabad_House47.csv`

| datetime | Usage (kW) | Kitchen (kW) | Washing Machine (kW) | Water Pump (kW) | UPS (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-22 12:14:00 | 0.044583333 | 0.008733333 | 2e-04 | 0.000316667 | 0.028883333 |
| 2023-11-22 12:15:00 | 0.044366667 | 0.008766667 | 2e-04 | 3e-04 | 0.02875 |
| 2023-11-22 12:16:00 | 0.044366667 | 0.0088 | 0.000166667 | 3e-04 | 0.02875 |
| 2023-11-22 12:17:00 | 0.044466667 | 0.008866667 | 2e-04 | 0.000283333 | 0.028783333 |
| 2023-11-22 12:18:00 | 0.044333333 | 0.008816667 | 2e-04 | 0.000316667 | 0.028666667 |

### `data\rewdp_sample\Islamabad\islamabad_House48.csv`

| datetime | Usage (kW) | DF (kW) | Lift (kW) | Geyser_1 (kW) | BR_1_AC + Geyser_2 (kW) | GF (kW) | Kitchen (kW) | TVL_AC (kW) | Water Pump (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.321 | 0.115 | 0.093383333 | 0.003433333 | 0.00035 | 0.206 | 0.14 | 0.00515 | 0.00225 |
| 2023-11-01 00:01:00 | 0.32 | 0.115 | 0.0935 | 0.0034 | 0.000433 | 0.205 | 0.139 | 0.005133333 | 0.00225 |
| 2023-11-01 00:02:00 | 0.325 | 0.12 | 0.093366667 | 0.003216667 | 0.000317 | 0.205 | 0.139 | 0.004966667 | 0.002133333 |
| 2023-11-01 00:03:00 | 0.322 | 0.117 | 0.093283333 | 0.00365 | 0.000333 | 0.205 | 0.138 | 0.005016667 | 0.00215 |
| 2023-11-01 00:04:00 | 0.325 | 0.114 | 0.093266667 | 0.007983333 | 0.0003 | 0.211 | 0.138 | 0.005233333 | 0.002216667 |

### `data\rewdp_sample\Islamabad\islamabad_House49.csv`

| datetime | Usage (kW) | FF (kW) | UPS (kW) | BR_AC (kW) | Kitchen (kW) | Water Pump (kW) | DR_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.427 | 0.073116667 | 0.159416667 | 0.007433333 | 0.173266667 | 0.001366667 | 0.001666667 |
| 2023-11-01 00:01:00 | 0.432016667 | 0.06065 | 0.17025 | 0.007466667 | 0.180783333 | 0.001483333 | 0.0016 |
| 2023-11-01 00:02:00 | 0.454616667 | 0.061 | 0.187383333 | 0.007483333 | 0.186416667 | 0.0013 | 0.0015 |
| 2023-11-01 00:03:00 | 0.452533333 | 0.0604 | 0.187683333 | 0.007666667 | 0.184616667 | 0.001416667 | 0.001433333 |
| 2023-11-01 00:04:00 | 0.438133333 | 0.0598 | 0.186083333 | 0.00755 | 0.172283333 | 0.001533333 | 0.001533333 |

### `data\rewdp_sample\Islamabad\islamabad_House50.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | BR_2_AC + Geyser_1 (kW) | Fridge (kW) | Washing Machine (kW) | BR_3_AC (kW) | Water Pump_1 (kW) | Water Pump_2 (kW) | Kitchen (kW) | RO Plant (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-09-02 | 0.470216667 | 0.000666667 | 0.011716667 | 0.203233333 | 0.170633333 | 0.008883333 | 0.001216667 | 0.004 | 0.007666667 | 0.059733333 |
| 2023-09-02 00:01:00 | 0.472983334 | 0.000866667 | 0.011666667 | 0.20555 | 0.170616667 | 0.009116667 | 0.0013 | 0.00405 | 0.007633333 | 0.059683333 |
| 2023-09-02 00:02:00 | 0.605483331 | 0.000583333 | 0.011783333 | 0.20445 | 0.17015 | 0.008733333 | 0.126533333 | 0.003283333 | 0.017733333 | 0.06005 |
| 2023-09-02 00:03:00 | 1.687316666 | 0.005383333 | 0.012433333 | 0.201433333 | 0.169266667 | 0.017233333 | 7e-04 | 0.005366667 | 1.205733333 | 0.069466667 |
| 2023-09-02 00:04:00 | 0.476883333 | 0.000816667 | 0.011733333 | 0.2033 | 0.16815 | 0.0086 | 0.000633333 | 0.003966667 | 0.00755 | 0.0696 |

### `data\rewdp_sample\Karachi\karachi_House31.csv`

| datetime | Usage (kW) | BR_3_AC (kW) | BR_1_AC (kW) | BR_2_AC (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.830066667 | 0.005883333 | 0.008483333 | 0.005866667 | 0.22615 |
| 2023-11-01 00:01:00 | 0.832783333 | 0.005933333 | 0.00845 | 0.005833333 | 0.22585 |
| 2023-11-01 00:02:00 | 0.8364 | 0.006033333 | 0.008566667 | 0.005733333 | 0.226816667 |
| 2023-11-01 00:03:00 | 0.83845 | 0.0059 | 0.00865 | 0.00575 | 0.227033333 |
| 2023-11-01 00:04:00 | 0.840216667 | 0.005916667 | 0.0087 | 0.005816667 | 0.226966667 |

### `data\rewdp_sample\Karachi\karachi_House32.csv`

| datetime | Usage (kW) | BR_1_AC + Water Pump (kW) | BR_2_AC (kW) | Kitchen (kW) | Fridge_1 (kW) | Fridge_2 (kW) | BR_3_AC (kW) | BR_4_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 3.579466667 | 0.0058 | 0.857483333 | 0.179366667 | 0.251366667 | 0.00855 | 0.419366667 | 1.259416667 |
| 2023-11-01 00:01:00 | 3.427333334 | 0.0058 | 0.70495 | 0.18085 | 0.251516667 | 0.008533333 | 0.419733333 | 1.258 |
| 2023-11-01 00:02:00 | 3.47235 | 0.005783333 | 0.738083333 | 0.18215 | 0.25235 | 0.008666667 | 0.421033333 | 1.258383333 |
| 2023-11-01 00:03:00 | 3.367049999 | 0.005883333 | 0.6309 | 0.1811 | 0.252266667 | 0.008566667 | 0.4211 | 1.260433333 |
| 2023-11-01 00:04:00 | 3.48635 | 0.005866667 | 0.7462 | 0.180633333 | 0.25235 | 0.00875 | 0.421533333 | 1.260666667 |

### `data\rewdp_sample\Karachi\karachi_House33.csv`

| datetime | Usage (kW) | DR_AC (kW) | BR_1 (kW) | TVL (kW) | BR_2 (kW) | Fridge + Water Pump (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.607933333 | 0.004716667 | 0.000733 | 0.016483333 | 0.00075 | 0.1462 | 0.0000667 |
| 2023-11-01 00:01:00 | 0.610833334 | 0.004833333 | 0.0008 | 0.0165 | 0.000717 | 0.14545 | 0.0000833 |
| 2023-11-01 00:02:00 | 0.574866667 | 0.004533333 | 0.000633 | 0.0163 | 0.0007 | 0.144566667 | 0.0001 |
| 2023-11-01 00:03:00 | 0.580633334 | 0.004883333 | 0.00065 | 0.010366667 | 0.000733 | 0.144083333 | 0.00005 |
| 2023-11-01 00:04:00 | 0.590666666 | 0.004833333 | 0.000583 | 0.010166667 | 0.000767 | 0.143733333 | 0.0001 |

### `data\rewdp_sample\Karachi\karachi_House34.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | Fridge_1 + Washing Machine (kW) | Fridge_2 (kW) | DR + Microwave (kW) | Kitchen (kW) | BR_2_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 2.505316667 | 1.669566667 | 0.349233333 | 0.185733333 | 0.003433333 | 0.288 | 0.00255 |
| 2023-11-01 00:01:00 | 2.496766667 | 1.673233333 | 0.352333333 | 0.185183333 | 0.003716667 | 0.27185 | 0.002733333 |
| 2023-11-01 00:02:00 | 2.494216667 | 1.682166667 | 0.35155 | 0.185233333 | 0.004333333 | 0.2615 | 0.002783333 |
| 2023-11-01 00:03:00 | 2.491883333 | 1.688666667 | 0.349366667 | 0.185316667 | 0.004166667 | 0.254866667 | 0.0023 |
| 2023-11-01 00:04:00 | 2.490083333 | 1.687316667 | 0.350633333 | 0.18485 | 0.003933333 | 0.25485 | 0.002516667 |

### `data\rewdp_sample\Karachi\karachi_House35.csv`

| datetime | Usage (kW) | TVL_AC (kW) | Washing Machine (kW) | Kitchen (kW) | BR_1_AC (kW) | BR_2_AC (kW) | BR_3_AC (kW) | Iron (kW) | Fridge (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.678516667 | 0.00175 | 0.005933333 | 0.150033333 | 0.002066667 | 0.000667 | 0.002316667 | 0.104033333 | 0.149966667 |
| 2023-11-01 00:01:00 | 0.677866667 | 0.00205 | 0.006183333 | 0.150716667 | 0.001816667 | 0.001133333 | 0.002533333 | 0.103583333 | 0.149866667 |
| 2023-11-01 00:02:00 | 0.677633333 | 0.0016 | 0.005983333 | 0.150033333 | 0.002066667 | 0.000917 | 0.002166667 | 0.103533333 | 0.149933333 |
| 2023-11-01 00:03:00 | 0.677866667 | 0.00185 | 0.006116667 | 0.14975 | 0.001533333 | 6e-04 | 0.002166667 | 0.104233333 | 0.149216667 |
| 2023-11-01 00:04:00 | 0.680316667 | 0.00145 | 0.006166667 | 0.14945 | 0.00155 | 0.00055 | 0.0027 | 0.10485 | 0.150166667 |

### `data\rewdp_sample\Karachi\karachi_House36.csv`

| datetime | Usage (kW) | Water Pump (kW) | Lights (kW) | BR_1_AC (kW) | Kitchen (kW) | TVL_AC + BR_2_AC (kW) | DR_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.436016667 | 3.3333e-05 | 0.215866667 | 0.004 | 0.17505 | 0.019866667 | 0.002016667 |
| 2023-11-01 00:01:00 | 0.434533333 | 0.00045 | 0.215133333 | 0.003416667 | 0.175466667 | 0.020066667 | 0.002133333 |
| 2023-11-01 00:02:00 | 0.43485 | 0.00015 | 0.216333333 | 0.003266667 | 0.175466667 | 0.02005 | 0.002383333 |
| 2023-11-01 00:03:00 | 0.4308 | 1.6667e-05 | 0.2174 | 0.003616667 | 0.175716667 | 0.015883333 | 0.003083333 |
| 2023-11-01 00:04:00 | 0.427933333 | 1.6667e-05 | 0.217133333 | 0.003783333 | 0.175783333 | 0.0129 | 0.002433333 |

### `data\rewdp_sample\Karachi\karachi_House37.csv`

| datetime | Usage (kW) | Kitchen (kW) | BR_AC (kW) |
| --- | --- | --- | --- |
| 2023-11-01 | 1.170833333 | 0.402 | 0.0977 |
| 2023-11-01 00:01:00 | 1.173866667 | 0.4052 | 0.097533333 |
| 2023-11-01 00:02:00 | 1.172933333 | 0.40465 | 0.09865 |
| 2023-11-01 00:03:00 | 1.1729 | 0.4042 | 0.098183333 |
| 2023-11-01 00:04:00 | 1.1743 | 0.4066 | 0.09735 |

### `data\rewdp_sample\Karachi\karachi_House38.csv`

| datetime | Usage (kW) | Washing Machine (kW) | BR_1_AC (kW) | BR_2_AC (kW) | Fridge + Water Pump (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-09-02 12:07:00 | 1.22785 | 0.007483333 | 0.009966667 | 0.01085 | 0.426783333 | 0.006816667 |
| 2023-09-02 12:08:00 | 0.574583333 | 0.00355 | 0.004516667 | 0.004883333 | 0.215233333 | 0.0034 |
| 2023-09-02 12:09:00 | 0.418283333 | 0.00305 | 0.00385 | 0.0043 | 0.124283333 | 0.001933333 |
| 2023-09-02 12:10:00 | 0.408 | 0.0027 | 0.003683333 | 0.004333333 | 0.114416667 | 0.001916667 |
| 2023-09-02 12:11:00 | 0.409116667 | 0.00245 | 0.004033333 | 0.004566667 | 0.114066667 | 0.0015 |

### `data\rewdp_sample\Karachi\karachi_House39.csv`

| datetime | Usage (kW) | Fridge (kW) | TV (kW) | Washing Machine (kW) | Kitchen (kW) | DR_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.6176 | 0.156566667 | 0.005083333 | 0.10895 | 0.2565 | 0.003516667 |
| 2023-11-01 00:01:00 | 0.623216666 | 0.159366667 | 0.005066667 | 0.10985 | 0.257383333 | 0.003283333 |
| 2023-11-01 00:02:00 | 0.623783333 | 0.159683333 | 0.004983333 | 0.109716667 | 0.257633333 | 0.0032 |
| 2023-11-01 00:03:00 | 0.624616666 | 0.1601 | 0.005083333 | 0.10975 | 0.257166667 | 0.00355 |
| 2023-11-01 00:04:00 | 0.627849999 | 0.161333333 | 0.005083333 | 0.109916667 | 0.258033333 | 0.003266667 |

### `data\rewdp_sample\Karachi\karachi_House40.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | Washing Machine (kW) | Kitchen (kW) | BR_2_AC (kW) | BR_3_AC (kW) | BR_4_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 2.086033333 | 0.000283 | 0.006766667 | 1.397866666 | 0.00165 | 0.0101 | 0.000183 |
| 2023-11-01 00:01:00 | 1.24235 | 0.001033333 | 0.000433 | 0.458066667 | 0.001366667 | 0.008816667 | 0.000167 |
| 2023-11-01 00:02:00 | 0.8656 | 0.001316667 | 0.003316667 | 0.081016666 | 0.0013 | 0.0081 | 3e-04 |
| 2023-11-01 00:03:00 | 0.861883334 | 0.001116667 | 0.003266667 | 0.075316667 | 0.00115 | 0.007833333 | 0.000383 |
| 2023-11-01 00:04:00 | 0.852883334 | 0.001116667 | 0.003016667 | 0.06985 | 0.00115 | 0.00725 | 4e-04 |

### `data\rewdp_sample\Lahore\lahore_House1.csv`

| datetime | Usage (kW) | TVL_AC (kW) | Kitchen (kW) |
| --- | --- | --- | --- |
| 2023-11-01 | 0.16045 | 0.000033333 | 0.000183333 |
| 2023-11-01 00:01:00 | 0.210383333 | 0.000016667 | 0.000183333 |
| 2023-11-01 00:02:00 | 0.3287 | 0.000033333 | 0.000183333 |
| 2023-11-01 00:03:00 | 0.3986 | 0.000016667 | 0.000183333 |
| 2023-11-01 00:04:00 | 0.443833333 | 0.000016667 | 0.000183333 |

### `data\rewdp_sample\Lahore\lahore_House10.csv`

| datetime | Usage_kW |
| --- | --- |
| 2023-12-15 | 0.2880166665 |
| 2023-12-15 00:01:00 | 0.2880166665 |
| 2023-12-15 00:02:00 | 0.2781083335 |
| 2023-12-15 00:03:00 | 0.2775916665 |
| 2023-12-15 00:04:00 | 0.2776583335 |

### `data\rewdp_sample\Lahore\lahore_House2.csv`

| datetime | Usage (kW) | Washing Dryer (kW) | Kitchen (kW) | BR_1_AC (kW) | DR (kW) | Study_AC (kW) | Fridge (kW) | Kitchen_AC (kW) | BR_2_AC (kW) | BR_3_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 2.372633333 | 0.2158 | 0.0016 | 0.002083333 | 0.027916667 | 0.005766667 | 0.002483333 | 0.000233333 | 0.00005 | 0.0056 |
| 2023-11-01 00:01:00 | 0.9665 | 0.21335 | 0.000883333 | 0.0009 | 0.0097 | 0.006633333 | 0.001533333 | 0.0002 | 0.0000667 | 0.0056 |
| 2023-11-01 00:02:00 | 1.049883333 | 0.296566667 | 0.000933333 | 0.00085 | 0.00985 | 0.006683333 | 0.0015 | 0.000183333 | 0.00005 | 0.005616667 |
| 2023-11-01 00:03:00 | 0.965583333 | 0.212233333 | 0.00085 | 0.000916667 | 0.009816667 | 0.0067 | 0.001566667 | 0.00025 | 0.0000333 | 0.005716667 |
| 2023-11-01 00:04:00 | 0.967466667 | 0.21215 | 0.000833333 | 0.0009 | 0.0099 | 0.00675 | 0.001533333 | 0.000266667 | 0.0000167 | 0.005683333 |

### `data\rewdp_sample\Lahore\lahore_House3.csv`

| datetime | Usage (kW) | Washing Area (kW) | Iron (kW) | Washing Machine + Fridge (kW) | BR_2_AC (kW) | Iron + Servent Room (kW) | TVL_AC (kW) | BR_3_AC (kW) | BR_1_AC (kW) | Living Area Light (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.831816667 | 0.0346 | 0.002016667 | 0.00825 | 0.000983333 | 0.112233333 | 0.001216667 | 0.010366667 | 0.532683333 | 0.0098 |
| 2023-11-01 00:01:00 | 1.454033333 | 0.026983333 | 0.00185 | 0.008166667 | 0.000983333 | 0.113666667 | 0.001033333 | 0.63655 | 0.527016667 | 0.010083333 |
| 2023-11-01 00:02:00 | 1.75395 | 0.02355 | 0.001883333 | 0.008266667 | 0.0009 | 0.11445 | 0.000966667 | 0.941933333 | 0.5207 | 0.010066667 |
| 2023-11-01 00:03:00 | 1.79125 | 0.023016667 | 0.002233333 | 0.0082 | 0.000916667 | 0.11465 | 0.000933333 | 0.96475 | 0.525616667 | 0.010016667 |
| 2023-11-01 00:04:00 | 1.791483333 | 0.023016667 | 0.0024 | 0.008216667 | 0.000883333 | 0.114616667 | 0.000933333 | 0.959566667 | 0.522916667 | 0.010066667 |

### `data\rewdp_sample\Lahore\lahore_House4.csv`

| datetime | Usage (kW) | DR_AC (kW) | UPS (kW) | Lounge_GF (kW) | Kitchen (kW) | DIA_AC (kW) | BR_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.716483333 | 0.0000333 | 0.021 | 0.1497 | 0.256183333 | 0.003833333 | 0.00005 |
| 2023-11-01 00:01:00 | 0.722666667 | 0.0000167 | 0.020966667 | 0.14975 | 0.26165 | 0.004 | 0.00005 |
| 2023-11-01 00:02:00 | 0.725616667 | 0.0000667 | 0.021016667 | 0.1497 | 0.263266667 | 0.003983333 | 0.0001 |
| 2023-11-01 00:03:00 | 0.728066667 | 0.0001 | 0.021016667 | 0.1498 | 0.2649 | 0.004083333 | 0.000133333 |
| 2023-11-01 00:04:00 | 0.728 | 0.0000833 | 0.0211 | 0.149766667 | 0.264016667 | 0.004033333 | 0.0000333 |

### `data\rewdp_sample\Lahore\lahore_House5.csv`

| datetime | Usage (kW) | Kitchen_(kW) | DR_AC (kW) | MBR_AC+ Washing Machine (kW) |
| --- | --- | --- | --- | --- |
| 2023-11-01 | 0.35288 | 0.22003 | 0.00167 | 0.00117 |
| 2023-11-01 00:01:00 | 0.35172 | 0.21817 | 0.00169 | 0.00118 |
| 2023-11-01 00:02:00 | 0.34746 | 0.21348 | 0.0017 | 0.00118 |
| 2023-11-01 00:03:00 | 0.35001 | 0.21254 | 0.0017 | 0.00117 |
| 2023-11-01 00:04:00 | 0.34869 | 0.21213 | 0.00168 | 0.00118 |

### `data\rewdp_sample\Lahore\lahore_House6.csv`

| datetime | Usage (kW) | Kitchen (kW) | Geyser+TV Lounge (kW) | DIA_AC (kW) | BR_1_AC (kW) | DR_AC (kW) | Fridge+Iron+Pedistal Fan+Lights (kW) | BR_2_AC (kW) | TVL_AC (kW) | Water Pump (kW) | Washing Machine (kW) | BR_3_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.51429 | 0.01393 | 0 | 0 | 0 | 0.00068 | 0.05243 | 0 | 0 | 0 | 0.05074 | 0 |
| 2023-11-01 00:01:00 | 0.50182 | 0.00281 | 0 | 0 | 0 | 0.0005 | 0.05244 | 0 | 0 | 0 | 0.05088 | 0 |
| 2023-11-01 00:02:00 | 0.48254 | 0.00282 | 0 | 0 | 0 | 0.00051 | 0.05227 | 0 | 0 | 0 | 0.05094 | 0 |
| 2023-11-01 00:03:00 | 0.4836 | 0.00293 | 0 | 0 | 0 | 0.00051 | 0.05244 | 0 | 0 | 0 | 0.051 | 0 |
| 2023-11-01 00:04:00 | 0.48452 | 0.00291 | 0 | 0 | 0 | 0.00051 | 0.05245 | 0 | 0 | 0 | 0.05116 | 0 |

### `data\rewdp_sample\Lahore\lahore_House7.csv`

| datetime | Usage (kW) | Kitchen +Washing Machine (kW) | BR_AC (kW) | TVL_AC (kW) | Water Pump (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 00:01:00 | 0.54415 | 0.20885 | 0.0021 | 0.00089 | 0.0008 |
| 2023-11-01 00:02:00 | 0.54479 | 0.20836 | 0.00209 | 0.0009 | 0.0008 |
| 2023-11-01 00:03:00 | 0.54591 | 0.20881 | 0.0021 | 0.00089 | 0.00079 |
| 2023-11-01 00:04:00 | 0.45134 | 0.11339 | 0.00224 | 0.00088 | 0.00053 |
| 2023-11-01 00:05:00 | 0.41145 | 0.07261 | 0.0023 | 0.00089 | 0.00041 |

### `data\rewdp_sample\Lahore\lahore_House8.csv`

| datetime | Usage (kW) | FF (kW) | GF (kW) | UPS (KW) | BR_1_AC (kW) | BR_2_AC (kW) | Generation (KW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.94415 | 0.183466667 | 0.760683333 | 0.36795 | 0.002033333 | 0.003066667 | NA |
| 2023-11-01 00:01:00 | 0.948466667 | 0.187366667 | 0.7611 | 0.368533333 | 0.001983333 | 0.0031 | NA |
| 2023-11-01 00:02:00 | 0.947616667 | 0.18435 | 0.763266667 | 0.369783333 | 0.002033333 | 0.003116667 | NA |
| 2023-11-01 00:03:00 | 0.947733333 | 0.184766667 | 0.762966667 | 0.369466667 | 0.00205 | 0.0031 | NA |
| 2023-11-01 00:04:00 | 0.953583333 | 0.1879 | 0.765683333 | 0.372466667 | 0.001983333 | 0.003133333 | NA |

### `data\rewdp_sample\Lahore\lahore_House9.csv`

| datetime | Usage (kW) | DR_AC+ Fridge (kW) | BR_1_AC (kW) | BR_2_AC (kW) | Water Pump (kW) | Enerything else (kW) | TVL_AC (KW) | Generation (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.396266667 | 0.172483333 | 0.007583333 | 0.001383333 | 5e-04 | 0.00025 | 1e-04 | 0 |
| 2023-11-01 00:01:00 | 0.396866667 | 0.172983333 | 0.007616667 | 0.001333333 | 5e-04 | 3e-04 | 1e-04 | 0 |
| 2023-11-01 00:02:00 | 0.397366667 | 0.172916667 | 0.007616667 | 0.001366667 | 0.000483333 | 0.00025 | 0.000116667 | 0 |
| 2023-11-01 00:03:00 | 0.398216667 | 0.172983333 | 0.0076 | 0.001383333 | 5e-04 | 0.00025 | 6.67e-05 | 0 |
| 2023-11-01 00:04:00 | 0.398233333 | 0.173316667 | 0.007616667 | 0.001383333 | 0.000483333 | 0.00025 | 8.33e-05 | 0 |

### `data\rewdp_sample\Multan\multan_House11.csv`

| datetime | Usage (kW) | Microwave + Geyser (kW) | BR_AC (kW) | UPS + Washing Machine (kW) | Water Pump (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.277816667 | 0.008833333 | 0.002416667 | 0.205116667 | 0.0035 |
| 2023-11-01 00:01:00 | 0.277633333 | 0.008933333 | 0.002833333 | 0.204766667 | 0.003416667 |
| 2023-11-01 00:02:00 | 0.278383333 | 0.008833333 | 0.002383333 | 0.205733333 | 0.00355 |
| 2023-11-01 00:03:00 | 0.279733333 | 0.00885 | 0.002383333 | 0.206933333 | 0.003566667 |
| 2023-11-01 00:04:00 | 0.2802 | 0.008933333 | 0.002533333 | 0.207433333 | 0.003333333 |

### `data\rewdp_sample\Multan\multan_House12.csv`

| datetime | Usage (kW) | Kitchen (kW) | BR_AC (kW) |
| --- | --- | --- | --- |
| 2023-11-01 | 0.217783333 | 0.18795 | 0.000766667 |
| 2023-11-01 00:01:00 | 0.21685 | 0.186716667 | 0.00155 |
| 2023-11-01 00:02:00 | 0.217783333 | 0.186266667 | 0.001 |
| 2023-11-01 00:03:00 | 0.219216667 | 0.18785 | 0.002033333 |
| 2023-11-01 00:04:00 | 0.221383333 | 0.18955 | 0.000833333 |

### `data\rewdp_sample\Multan\multan_House13.csv`

| datetime | Usage (kW) | BR_2_AC (kW) | Kitchen (kW) | TVL_AC + Geyser (kW) | BR_1_AC (kW) | DR_AC (kW) | Deep Freezer (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.528583333 | 0.024083333 | 0.011416667 | 0.001416667 | 0.004083333 | 0.008133333 | 0.169316667 |
| 2023-11-01 00:01:00 | 0.5338 | 0.024616667 | 0.011416667 | 0.0014 | 0.004033333 | 0.008116667 | 0.171533333 |
| 2023-11-01 00:02:00 | 0.53105 | 0.024083333 | 0.01135 | 0.0014 | 0.003633333 | 0.007916667 | 0.169733333 |
| 2023-11-01 00:03:00 | 0.528166667 | 0.024583333 | 0.011333333 | 0.001733333 | 0.003816667 | 0.008083333 | 0.168083333 |
| 2023-11-01 00:04:00 | 0.52895 | 0.02425 | 0.0114 | 0.001416667 | 0.003716667 | 0.007983333 | 0.167183333 |

### `data\rewdp_sample\Multan\multan_House14.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | Kitchen (kW) | BR_2_AC (kW) | Deep Freezer + Washing Machine (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.2142 | 0.00255 | 0.000416666 | 0.001966667 | 0.001566667 |
| 2023-11-01 00:01:00 | 0.214083333 | 0.002883333 | 0.000433333 | 0.0019 | 0.00195 |
| 2023-11-01 00:02:00 | 0.214333333 | 0.00265 | 0.000433333 | 0.002083333 | 0.0015 |
| 2023-11-01 00:03:00 | 0.096533333 | 0.001916667 | 0.00045 | 0.001716667 | 0.001666667 |
| 2023-11-01 00:04:00 | 0.054733333 | 0.0023 | 0.000433333 | 0.001883333 | 0.001716667 |

### `data\rewdp_sample\Multan\multan_House15.csv`

| datetime | Usage (kW) | TV+Computer (kW) | Fridge (kW) | BR_1_AC (kW) | BR_2_AC (kW) | UPS (kW) | BR_3_AC (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.471816667 | 0.0011 | 0.175266667 | 0.003333333 | 0.0048 | 0.2164 | 0.005016667 | 0.221766667 |
| 2023-11-01 00:01:00 | 0.463433333 | 0.000566667 | 0.17555 | 0.0029 | 0.00605 | 0.21185 | 0.0055 | 0.216616667 |
| 2023-11-01 00:02:00 | 0.467516667 | 0.0011 | 0.175433333 | 0.002833333 | 0.004583333 | 0.21885 | 0.005466667 | 0.21445 |
| 2023-11-01 00:03:00 | 0.466516667 | 0.0006 | 0.175883333 | 0.002633333 | 0.00545 | 0.219866667 | 0.006216667 | 0.21345 |
| 2023-11-01 00:04:00 | 0.462933333 | 0.000466667 | 0.176866667 | 0.003316667 | 0.0057 | 0.214983333 | 0.005483333 | 0.21225 |

### `data\rewdp_sample\Multan\multan_House16.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | BR_2_AC (kW) | TVL_AC (kW) | Kitchen (kW) | UPS+Fridge (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.756433333 | 0.131716667 | 0.0032 | 0.002133333 | 0.136766667 | 0.406783333 |
| 2023-11-01 00:01:00 | 0.75545 | 0.1313 | 0.003283333 | 0.002233333 | 0.1366 | 0.406166667 |
| 2023-11-01 00:02:00 | 0.75705 | 0.131333333 | 0.003166667 | 0.002233333 | 0.136716667 | 0.4074 |
| 2023-11-01 00:03:00 | 0.759266667 | 0.13135 | 0.003066667 | 0.002233333 | 0.136983333 | 0.408766667 |
| 2023-11-01 00:04:00 | 0.760233333 | 0.1313 | 0.0032 | 0.002183333 | 0.13675 | 0.410183333 |

### `data\rewdp_sample\Multan\multan_House17.csv`

| datetime | Usage (kW) | DR kW | TVL kW | BR_1_AC kW | BR_2_AC + Water Pump + Geyser kW | BR_3_AC kW | Kitchen kW |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-09-16 | 0.96475 | 0.106283333 | 0.00015 | 0.000383333 | 0.003783333 | 0.000983333 | 0 |
| 2023-09-16 00:01:00 | 0.965633333 | 0.106616667 | 1e-04 | 0.000416667 | 0.003766667 | 0.00095 | 0 |
| 2023-09-16 00:02:00 | 0.966933333 | 0.106583333 | 1e-04 | 0.000416667 | 0.003833333 | 0.001 | 0 |
| 2023-09-16 00:03:00 | 0.965616667 | 0.1059 | 0.000133333 | 0.000416667 | 0.00385 | 0.001016667 | 0 |
| 2023-09-16 00:04:00 | 0.966433333 | 0.10625 | 1e-04 | 0.000416667 | 0.003783333 | 0.000966667 | 0 |

### `data\rewdp_sample\Multan\multan_House18.csv`

| datetime | Usage (kW) | Kitchen (kW) | BR_AC (kW) | Iron (kW) | Water Pump (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.7764 | 0.655216667 | 0.00525 | 0.005683333 | 0.016333333 |
| 2023-11-01 00:01:00 | 0.802083333 | 0.68165 | 0.004966667 | 0.00605 | 0.016383333 |
| 2023-11-01 00:02:00 | 0.787883333 | 0.667116666 | 0.004983333 | 0.00575 | 0.016466667 |
| 2023-11-01 00:03:00 | 0.775716667 | 0.662616666 | 0.005216667 | 0.005666667 | 0.01645 |
| 2023-11-01 00:04:00 | 0.77365 | 0.6609 | 0.005116667 | 0.005633333 | 0.016466667 |

### `data\rewdp_sample\Multan\multan_House19.csv`

| datetime | Usage (kW) | Fridge (kW) | BR_2_AC (kW) | TVL_AC (kW) | BR_1_AC (kW) | UPS + Washing Machine (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.77135 | 0.187083333 | 0.007916667 | 0.0062 | 0.006933333 | 0.423533333 | 0.152016666 |
| 2023-11-01 00:01:00 | 0.751483333 | 0.1866 | 0.007916667 | 0.006083333 | 0.006866667 | 0.40325 | 0.152433333 |
| 2023-11-01 00:02:00 | 0.654166667 | 0.185866667 | 0.007483333 | 0.005333333 | 0.006216667 | 0.304433333 | 0.15435 |
| 2023-11-01 00:03:00 | 0.676266667 | 0.184216667 | 0.007283333 | 0.005666667 | 0.006216667 | 0.328583333 | 0.15365 |
| 2023-11-01 00:04:00 | 0.679483333 | 0.184033333 | 0.007416667 | 0.005716667 | 0.006283333 | 0.331166667 | 0.154399999 |

### `data\rewdp_sample\Multan\multan_House20.csv`

| datetime | Usage (kW) |
| --- | --- |
| 2023-11-01 | 0.5318 |
| 2023-11-01 00:01:00 | 0.533616668 |
| 2023-11-01 00:02:00 | 0.53585 |
| 2023-11-01 00:03:00 | 1.535033333 |
| 2023-11-01 00:04:00 | 1.075499999 |

### `data\rewdp_sample\Peshawar\House21.csv`

| datetime | Usage (kW) | Kitchen (kW) | UPS (kW) | Iron + Water Pump (kW) | BR_AC (kW) | DR_AC + Washing Machine (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 1.292666667 | 0.600333333 | 0.040516667 | 7e-04 | 0.000366667 | 0.003233333 |
| 2023-11-01 00:01:00 | 0.411966666 | 0.15825 | 0.041416667 | 0.00015 | 0.000683333 | 0.000483333 |
| 2023-11-01 00:02:00 | 0.410216666 | 0.15825 | 0.041033333 | 3.3333e-05 | 0.00035 | 0.000116667 |
| 2023-11-01 00:03:00 | 0.409633333 | 0.1572 | 0.041883333 | 2e-04 | 2e-04 | 0.000983333 |
| 2023-11-01 00:04:00 | 0.406366666 | 0.156233333 | 0.0417 | 0.000133333 | 2e-04 | 3e-04 |

### `data\rewdp_sample\Peshawar\House22.csv`

| datetime | Usage (kW) | Kitchen + Water Pump + Washing Machine (kW) | BR_2_AC (kW) | TVL_AC (kW) | DR_AC (kW) | BR_1_AC (kW) | UPS (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.2153 | 0.044416667 | 0.0237 | 0.003533333 | 0.09985 | 0.010283333 | 0.149216667 |
| 2023-11-01 00:01:00 | 0.214933334 | 0.044333333 | 0.024183333 | 0.0032 | 0.100116667 | 0.009883333 | 0.149116667 |
| 2023-11-01 00:02:00 | 0.21375 | 0.044333333 | 0.024183333 | 0.0034 | 0.100433333 | 0.010366667 | 0.147816667 |
| 2023-11-01 00:03:00 | 0.216933334 | 0.0444 | 0.024383333 | 0.003566667 | 0.100933333 | 0.010183333 | 0.151083333 |
| 2023-11-01 00:04:00 | 0.2158 | 0.045016667 | 0.024283333 | 0.0034 | 0.101233333 | 0.010533333 | 0.15045 |

### `data\rewdp_sample\Peshawar\House23.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | DR_AC (kW) | BR_2_AC (kW) | BF (kW) | Water Pump + Washing Machine (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0 | NA | NA | NA | NA | 0 | NA |
| 2023-11-01 00:01:00 | 0 | NA | NA | NA | NA | 0 | NA |
| 2023-11-01 00:02:00 | 0 | NA | NA | NA | NA | 0 | NA |
| 2023-11-01 00:03:00 | 0 | NA | NA | NA | NA | 0 | NA |
| 2023-11-01 00:04:00 | 0 | NA | NA | NA | NA | 0 | NA |

### `data\rewdp_sample\Peshawar\House24.csv`

| datetime | Usage (kW) | Kitchen (kW) | BR_AC (kW) |
| --- | --- | --- | --- |
| 2023-11-01 | 0.2383 | 0.077083333 | 0.002866667 |
| 2023-11-01 00:01:00 | 0.238833333 | 0.077483333 | 0.002316667 |
| 2023-11-01 00:02:00 | 0.23855 | 0.076383333 | 0.0027 |
| 2023-11-01 00:03:00 | 0.238216667 | 0.076616667 | 0.002733333 |
| 2023-11-01 00:04:00 | 0.238333333 | 0.07615 | 0.002433333 |

### `data\rewdp_sample\Peshawar\House25.csv`

| datetime | Usage (kW) | Fridge + Washing Machine + Water Pump (kW) | Freezer (kW) | Kitchen (kW) | UPS (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-10-01 | 1.182033334 | 0.69975 | 0.161733333 | 0.003066667 | 0.25875 |
| 2023-10-01 00:01:00 | 1.188166667 | 0.70215 | 0.163366667 | 0.00285 | 0.260933333 |
| 2023-10-01 00:02:00 | 1.190766666 | 0.7028 | 0.1638 | 0.003033333 | 0.262033333 |
| 2023-10-01 00:03:00 | 1.186783333 | 0.699233333 | 0.163816667 | 0.0029 | 0.2627 |
| 2023-10-01 00:04:00 | 1.174783333 | 0.690233333 | 0.163016667 | 0.002983333 | 0.2606 |

### `data\rewdp_sample\Peshawar\House26.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | Iron (kW) | Kitchen (kW) | BR_2_AC (kW) | Microwave (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.303433334 | 0.00135 | 0.092 | 0.00515 | 0.000483333 | 0.003866667 |
| 2023-11-01 00:01:00 | 0.261949999 | 0.001216667 | 0.093916667 | 0.004916667 | 0.0014 | 0.003516667 |
| 2023-11-01 00:02:00 | 0.262266666 | 0.001366667 | 0.094216667 | 0.004966667 | 0.001083333 | 0.003533333 |
| 2023-11-01 00:03:00 | 0.2628 | 0.001366667 | 0.095333333 | 0.004516667 | 0.001283333 | 0.003816667 |
| 2023-11-01 00:04:00 | 0.262483333 | 0.001183333 | 0.094166667 | 0.005 | 0.001166667 | 0.0038 |

### `data\rewdp_sample\Peshawar\House27.csv`

| datetime | Usage (kW) | Fridge (kW) | TV (kW) | TVL_AC (kW) | DR_AC (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.516166667 | 0.076033333 | 0.00095 | 0.00145 | 0.002816667 | 0.081116667 |
| 2023-11-01 00:01:00 | 0.498833333 | 0.07625 | 0.001716667 | 0.00045 | 0.000483333 | 0.074466667 |
| 2023-11-01 00:02:00 | 0.499633334 | 0.076433333 | 0.001433333 | 0.00045 | 0.000766667 | 0.075083333 |
| 2023-11-01 00:03:00 | 0.50025 | 0.076233333 | 0.0014 | 9e-04 | 0.000416667 | 0.074666667 |
| 2023-11-01 00:04:00 | 0.5 | 0.0765 | 0.0012 | 0.000616667 | 0.00015 | 0.074833333 |

### `data\rewdp_sample\Peshawar\House28.csv`

| datetime | Usage (kW) | DR (kW) | BR_1_AC (kW) | Fridge (kW) | BR_2_AC (kW) | BR_3_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0 | NA | NA | NA | NA | NA |
| 2023-11-01 00:01:00 | 0 | NA | NA | NA | NA | NA |
| 2023-11-01 00:02:00 | 0 | NA | NA | NA | NA | NA |
| 2023-11-01 00:03:00 | 0 | NA | NA | NA | NA | NA |
| 2023-11-01 00:04:00 | 0 | NA | NA | NA | NA | NA |

### `data\rewdp_sample\Peshawar\House29.csv`

| datetime | Usage (kW) | UPS + Freezer_1 (kW) | BR_1_AC (kW) | Kitchen (kW) | BR_2_AC (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.155916667 | 0.300216667 | 0.002166667 | 0.264466667 | 0.002466667 |
| 2023-11-01 00:01:00 | 0.15545 | 0.315566667 | 0.002066667 | 0.262066667 | 0.002533333 |
| 2023-11-01 00:02:00 | 0.1535 | 0.45055 | 0.003433333 | 0.337833333 | 0.002916667 |
| 2023-11-01 00:03:00 | 0.1532 | 0.302916667 | 0.00255 | 0.3933 | 0.002583333 |
| 2023-11-01 00:04:00 | 0.148233333 | 0.305133333 | 0.002766667 | 0.38995 | 0.00095 |

### `data\rewdp_sample\Peshawar\House30.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | Kitchen (kW) | TVL_AC (kW) | BR_2_AC (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.008416667 | 0.000016667 | 0.002116667 | 0 | 0.000033333 |
| 2023-11-01 00:01:00 | 0.008383333 | 0.000033333 | 0.002116667 | 0.000016667 | 0.000016667 |
| 2023-11-01 00:02:00 | 0.0084 | 0.000016667 | 0.002116667 | 0 | 0.000033333 |
| 2023-11-01 00:03:00 | 0.008383333 | 0.000033333 | 0.002133333 | 0.000016667 | 0.000033333 |
| 2023-11-01 00:04:00 | 0.008416667 | 0.000016667 | 0.002116667 | 0 | 0.000016667 |

### `data\rewdp_sample\Peshawar\peshawar_House21.csv`

| datetime | Usage (kW) | Kitchen (kW) | UPS (kW) | Iron + Water Pump (kW) | BR_AC (kW) | DR_AC + Washing Machine (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 1.292666667 | 0.600333333 | 0.040516667 | 7e-04 | 0.000366667 | 0.003233333 |
| 2023-11-01 00:01:00 | 0.411966666 | 0.15825 | 0.041416667 | 0.00015 | 0.000683333 | 0.000483333 |
| 2023-11-01 00:02:00 | 0.410216666 | 0.15825 | 0.041033333 | 3.3333e-05 | 0.00035 | 0.000116667 |
| 2023-11-01 00:03:00 | 0.409633333 | 0.1572 | 0.041883333 | 2e-04 | 2e-04 | 0.000983333 |
| 2023-11-01 00:04:00 | 0.406366666 | 0.156233333 | 0.0417 | 0.000133333 | 2e-04 | 3e-04 |

### `data\rewdp_sample\Peshawar\peshawar_House22.csv`

| datetime | Usage (kW) | Kitchen + Water Pump + Washing Machine (kW) | BR_2_AC (kW) | TVL_AC (kW) | DR_AC (kW) | BR_1_AC (kW) | UPS (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.2153 | 0.044416667 | 0.0237 | 0.003533333 | 0.09985 | 0.010283333 | 0.149216667 |
| 2023-11-01 00:01:00 | 0.214933334 | 0.044333333 | 0.024183333 | 0.0032 | 0.100116667 | 0.009883333 | 0.149116667 |
| 2023-11-01 00:02:00 | 0.21375 | 0.044333333 | 0.024183333 | 0.0034 | 0.100433333 | 0.010366667 | 0.147816667 |
| 2023-11-01 00:03:00 | 0.216933334 | 0.0444 | 0.024383333 | 0.003566667 | 0.100933333 | 0.010183333 | 0.151083333 |
| 2023-11-01 00:04:00 | 0.2158 | 0.045016667 | 0.024283333 | 0.0034 | 0.101233333 | 0.010533333 | 0.15045 |

### `data\rewdp_sample\Peshawar\peshawar_House23.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | DR_AC (kW) | BR_2_AC (kW) | BF (kW) | Water Pump + Washing Machine (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0 | NA | NA | NA | NA | 0 | NA |
| 2023-11-01 00:01:00 | 0 | NA | NA | NA | NA | 0 | NA |
| 2023-11-01 00:02:00 | 0 | NA | NA | NA | NA | 0 | NA |
| 2023-11-01 00:03:00 | 0 | NA | NA | NA | NA | 0 | NA |
| 2023-11-01 00:04:00 | 0 | NA | NA | NA | NA | 0 | NA |

### `data\rewdp_sample\Peshawar\peshawar_House24.csv`

| datetime | Usage (kW) | Kitchen (kW) | BR_AC (kW) |
| --- | --- | --- | --- |
| 2023-11-01 | 0.2383 | 0.077083333 | 0.002866667 |
| 2023-11-01 00:01:00 | 0.238833333 | 0.077483333 | 0.002316667 |
| 2023-11-01 00:02:00 | 0.23855 | 0.076383333 | 0.0027 |
| 2023-11-01 00:03:00 | 0.238216667 | 0.076616667 | 0.002733333 |
| 2023-11-01 00:04:00 | 0.238333333 | 0.07615 | 0.002433333 |

### `data\rewdp_sample\Peshawar\peshawar_House25.csv`

| datetime | Usage (kW) | Fridge + Washing Machine + Water Pump (kW) | Freezer (kW) | Kitchen (kW) | UPS (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-10-01 | 1.182033334 | 0.69975 | 0.161733333 | 0.003066667 | 0.25875 |
| 2023-10-01 00:01:00 | 1.188166667 | 0.70215 | 0.163366667 | 0.00285 | 0.260933333 |
| 2023-10-01 00:02:00 | 1.190766666 | 0.7028 | 0.1638 | 0.003033333 | 0.262033333 |
| 2023-10-01 00:03:00 | 1.186783333 | 0.699233333 | 0.163816667 | 0.0029 | 0.2627 |
| 2023-10-01 00:04:00 | 1.174783333 | 0.690233333 | 0.163016667 | 0.002983333 | 0.2606 |

### `data\rewdp_sample\Peshawar\peshawar_House26.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | Iron (kW) | Kitchen (kW) | BR_2_AC (kW) | Microwave (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.303433334 | 0.00135 | 0.092 | 0.00515 | 0.000483333 | 0.003866667 |
| 2023-11-01 00:01:00 | 0.261949999 | 0.001216667 | 0.093916667 | 0.004916667 | 0.0014 | 0.003516667 |
| 2023-11-01 00:02:00 | 0.262266666 | 0.001366667 | 0.094216667 | 0.004966667 | 0.001083333 | 0.003533333 |
| 2023-11-01 00:03:00 | 0.2628 | 0.001366667 | 0.095333333 | 0.004516667 | 0.001283333 | 0.003816667 |
| 2023-11-01 00:04:00 | 0.262483333 | 0.001183333 | 0.094166667 | 0.005 | 0.001166667 | 0.0038 |

### `data\rewdp_sample\Peshawar\peshawar_House27.csv`

| datetime | Usage (kW) | Fridge (kW) | TV (kW) | TVL_AC (kW) | DR_AC (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.516166667 | 0.076033333 | 0.00095 | 0.00145 | 0.002816667 | 0.081116667 |
| 2023-11-01 00:01:00 | 0.498833333 | 0.07625 | 0.001716667 | 0.00045 | 0.000483333 | 0.074466667 |
| 2023-11-01 00:02:00 | 0.499633334 | 0.076433333 | 0.001433333 | 0.00045 | 0.000766667 | 0.075083333 |
| 2023-11-01 00:03:00 | 0.50025 | 0.076233333 | 0.0014 | 9e-04 | 0.000416667 | 0.074666667 |
| 2023-11-01 00:04:00 | 0.5 | 0.0765 | 0.0012 | 0.000616667 | 0.00015 | 0.074833333 |

### `data\rewdp_sample\Peshawar\peshawar_House28.csv`

| datetime | Usage (kW) | DR (kW) | BR_1_AC (kW) | Fridge (kW) | BR_2_AC (kW) | BR_3_AC (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0 | NA | NA | NA | NA | NA |
| 2023-11-01 00:01:00 | 0 | NA | NA | NA | NA | NA |
| 2023-11-01 00:02:00 | 0 | NA | NA | NA | NA | NA |
| 2023-11-01 00:03:00 | 0 | NA | NA | NA | NA | NA |
| 2023-11-01 00:04:00 | 0 | NA | NA | NA | NA | NA |

### `data\rewdp_sample\Peshawar\peshawar_House29.csv`

| datetime | Usage (kW) | UPS + Freezer_1 (kW) | BR_1_AC (kW) | Kitchen (kW) | BR_2_AC (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.155916667 | 0.300216667 | 0.002166667 | 0.264466667 | 0.002466667 |
| 2023-11-01 00:01:00 | 0.15545 | 0.315566667 | 0.002066667 | 0.262066667 | 0.002533333 |
| 2023-11-01 00:02:00 | 0.1535 | 0.45055 | 0.003433333 | 0.337833333 | 0.002916667 |
| 2023-11-01 00:03:00 | 0.1532 | 0.302916667 | 0.00255 | 0.3933 | 0.002583333 |
| 2023-11-01 00:04:00 | 0.148233333 | 0.305133333 | 0.002766667 | 0.38995 | 0.00095 |

### `data\rewdp_sample\Peshawar\peshawar_House30.csv`

| datetime | Usage (kW) | BR_1_AC (kW) | Kitchen (kW) | TVL_AC (kW) | BR_2_AC (kW) |
| --- | --- | --- | --- | --- | --- |
| 2023-11-01 | 0.008416667 | 0.000016667 | 0.002116667 | 0 | 0.000033333 |
| 2023-11-01 00:01:00 | 0.008383333 | 0.000033333 | 0.002116667 | 0.000016667 | 0.000016667 |
| 2023-11-01 00:02:00 | 0.0084 | 0.000016667 | 0.002116667 | 0 | 0.000033333 |
| 2023-11-01 00:03:00 | 0.008383333 | 0.000033333 | 0.002133333 | 0.000016667 | 0.000033333 |
| 2023-11-01 00:04:00 | 0.008416667 | 0.000016667 | 0.002116667 | 0 | 0.000016667 |

### `data\rewdp_sample\Skardu\skardu_House51.csv`

| datetime | Usage (kW) | Kitchen + Store (kW) | Room_1 + Washroom (kW) | Room_2 + Washroom (kW) |
| --- | --- | --- | --- | --- |
| 2023-07-19 | 0 | NA | NA | NA |
| 2023-07-19 00:01:00 | 0 | NA | NA | NA |
| 2023-07-19 00:02:00 | 0.000016667 | NA | NA | NA |
| 2023-07-19 00:03:00 | 0 | NA | NA | NA |
| 2023-07-19 00:04:00 | 0 | NA | NA | NA |

### `data\rewdp_sample\Skardu\skardu_House52.csv`

| datetime | Usage (kW) | Special Line (kW) |
| --- | --- | --- |
| 2023-07-21 | 0.434066667 | 0.2042 |
| 2023-07-21 00:01:00 | 0.434083333 | 0.204383333 |
| 2023-07-21 00:02:00 | 0.4362 | 0.205266667 |
| 2023-07-21 00:03:00 | 0.436016667 | 0.205 |
| 2023-07-21 00:04:00 | 0.431883333 | 0.205133333 |

### `data\rewdp_sample\Skardu\skardu_House53.csv`

| datetime | Usage (kW) | Kitchen (kW) | BF (kW) |
| --- | --- | --- | --- |
| 2023-07-20 | 0.18665 | 0.152066667 | 3.3333e-05 |
| 2023-07-20 00:01:00 | 0.007116667 | 0.006916667 | 0 |
| 2023-07-20 00:02:00 | 0.007133333 | 0.006933333 | 0 |
| 2023-07-20 00:03:00 | 0.007116667 | 0.006916667 | 0 |
| 2023-07-20 00:04:00 | 0.007133333 | 0.006933333 | 0 |

### `data\rewdp_sample\Skardu\skardu_House54.csv`

| datetime | Usage..kW. | BR_2..kW. | Washroom_1...Geyser_1..kW. | BR_1...Geyser_2..kW. | TVL..kW. | Washroom_2...Geyser_3..kW. |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-07-22 00:01:00 | 0.353116667 | 0.023966667 | 0.004366667 | 0.00915 | 0.03975 | 0.010383333 |
| 2023-07-22 00:02:00 | 0.35285 | 0.0239 | 0.004383333 | 0.009116667 | 0.03965 | 0.010383333 |
| 2023-07-22 00:03:00 | 0.352516666 | 0.0239 | 0.004383333 | 0.009116667 | 0.039633333 | 0.010383333 |
| 2023-07-22 00:04:00 | 0.352483334 | 0.023883333 | 0.00435 | 0.00915 | 0.039616667 | 0.010366667 |
| 2023-07-22 00:05:00 | 0.352483333 | 0.023866667 | 0.004366667 | 0.0091 | 0.039683333 | 0.010383333 |

### `data\rewdp_sample\Skardu\skardu_House55.csv`

| datetime | Usage (kW) | GF (kW) | FF (kW) |
| --- | --- | --- | --- |
| 2023-07-22 16:08:00 | 0.0862 | 0.007783333 | 0.038916667 |
| 2023-07-22 16:09:00 | 0.0863 | 0.00785 | 0.038933333 |
| 2023-07-22 16:10:00 | 0.086066667 | 0.00775 | 0.038866667 |
| 2023-07-22 16:11:00 | 0.085933333 | 0.007766667 | 0.0388 |
| 2023-07-22 16:12:00 | 0.085666667 | 0.007683333 | 0.038716667 |

### `data\rewdp_sample\Skardu\skardu_House56.csv`

| datetime | Usage (kW) | GF (kW) | FF (kW) | Washroom (kW) | DR (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-07-19 | 0.153983333 | 0.0061 | 0.1033 | NA | NA | NA |
| 2023-07-19 00:01:00 | 0.2239 | 0.003483333 | 0.173066667 | NA | NA | NA |
| 2023-07-19 00:02:00 | 0.221966667 | 0.003516667 | 0.171166667 | NA | NA | NA |
| 2023-07-19 00:03:00 | 0.2202 | 0.00365 | 0.169366667 | NA | NA | NA |
| 2023-07-19 00:04:00 | 0.217483333 | 0.003633333 | 0.1666 | NA | NA | NA |

### `data\rewdp_sample\Skardu\skardu_House57.csv`

| datetime | Usage..kW. | GF (kW) | FF (kW) | Washroom_1 (kW) | Room_2 + Washroom (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-07-19 | 0 | NA | NA | NA | NA | NA |
| 2023-07-19 00:01:00 | 0 | NA | NA | NA | NA | NA |
| 2023-07-19 00:02:00 | 0 | NA | NA | NA | NA | NA |
| 2023-07-19 00:03:00 | 0 | NA | NA | NA | NA | NA |
| 2023-07-19 00:04:00 | 0 | NA | NA | NA | NA | NA |

### `data\rewdp_sample\Skardu\skardu_House58.csv`

| datetime | Usage (kW) | BR_1 (kW) | Kitchen (kW) | Washroom_1 (kW) | Washroom_2 (kW) | TVL (kW) |
| --- | --- | --- | --- | --- | --- | --- |
| 2023-07-16 | 1.67e-05 | 0 | 0 | 0 | 0 | 1.67e-05 |
| 2023-07-16 00:01:00 | 1.67e-05 | 1.67e-05 | 0 | 0 | 0 | 0 |
| 2023-07-16 00:02:00 | 1.67e-05 | 0 | 0 | 0 | 0 | 0 |
| 2023-07-16 00:03:00 | 0 | 0 | 0 | 0 | 0 | 0 |
| 2023-07-16 00:04:00 | 1.67e-05 | 1.67e-05 | 0 | 0 | 0 | 0 |

### `data\rewdp_sample\Skardu\skardu_House59.csv`

| datetime | Usage (kW) | BR_1 (kW) | BR_2 (kW) | Kitchen (kW) |
| --- | --- | --- | --- | --- |
| 2023-07-22 21:38:00 | 0.033816667 | 0.004216667 | 5e-05 | 0.0183 |
| 2023-07-22 21:39:00 | 0.034266667 | 0.00425 | 5e-05 | 0.018766667 |
| 2023-07-22 21:40:00 | 0.033533333 | 0.004233333 | 3.3333e-05 | 0.017983333 |
| 2023-07-22 21:41:00 | 0.034233333 | 0.004233333 | 3.3333e-05 | 0.018766667 |
| 2023-07-22 21:42:00 | 0.033433333 | 0.004216667 | 3.3333e-05 | 0.017883333 |
