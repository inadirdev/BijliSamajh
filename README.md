# BijliSamajh — Electricity Bill Intelligence

BijliSamajh is a local, consumer-side prototype for reviewing electricity bills, comparing a household's own records, tracking cumulative meter readings against an optional unit target, and viewing explainable checks. A separate machine-learning experiment compares Isolation Forest with a simple baseline on a local consumption dataset.

## Current prototype scope

- Upload PDFs or PNG, JPEG, TIFF, and WebP bill images (up to 10 MB), extract selectable PDF text, and attempt OCR when Tesseract is installed.
- Review extracted suggestions or manually enter billing month, reading date, and due date; records remain unverified until explicitly confirmed.
- View a bill explanation, saved history, units/day comparisons, meter intervals, target progress, warnings and a dashboard chart.
- Register and log in with Werkzeug-hashed passwords; household bills, meter readings and preferences are isolated by account.
- Export a verified-bill PDF report and use Bijli Dost AI, a multilingual local assistant.
- Open the floating, account-scoped Bijli Dost AI assistant from signed-in pages; messages are processed locally and are not saved to the server.
- View a protected, read-only SQLite monitor when an account is explicitly allowlisted.
- View saved ML experiment results without training a model during web requests.

The parser recognizes a scanned LESCO net-metering layout when its provider and section labels are present. It extracts the payable-within-due-date amount only when OCR locates a value beside that label, and leaves reported units for review rather than combining separate import, export, and net registers. This supports the observed layout, not every LESCO bill variant; no real bill identifiers should be committed.

## Setup (Windows PowerShell)

Use Python 3.11 or 3.12 (64-bit):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Tesseract is a separate executable required for OCR. Install it separately and optionally set `TESSERACT_CMD` to its executable path. The rest of the app works with text-based PDFs without it.

## Run the web app

```powershell
$env:SECRET_KEY = (& python -c "import secrets; print(secrets.token_hex(32))")
python app.py
```

Open `http://127.0.0.1:5000` and create an account. Set `SECRET_KEY` to a stable, private value in your environment when you want sessions to survive application restarts; the generated command above is suitable for a local run. `FLASK_DEBUG` defaults to off. The server binds to localhost only.

The app creates `instance/bijlisamajh.db` automatically and migrates the existing schema without resetting records. Existing ownerless readings and settings are assigned to the first account registered after migration; no default account or password is created. Passwords are hashed, forms use CSRF tokens, and feature pages require login. Uploaded PDFs use random temporary names and are removed after extraction.

Routes: `/register`, `/login`, `/logout`, `/account`, `/` dashboard, `/upload`, `/review`, `/analysis` (latest verified bill), `/analysis/<bill_id>`, `/analysis/<bill_id>/report.pdf`, `/history`, `/alerts`, `/tracker`, `/assistant`, `/api/assistant/chat`, `/ml-results`, `/database-monitor` (allowlisted accounts only), and `/health`.

The shared interface uses a responsive navy sidebar and dashboard layout with a consistent navy footer. On mobile and tablet widths the sidebar becomes an accessible slide-in drawer with a backdrop and scroll lock. Bootstrap and Chart.js assets are stored locally, so the interface does not require a CDN connection. Bill upload supports drag-and-drop or file browsing; client-side checks improve feedback, while server-side file-type, image-readability, dimension, PDF and size validation remain authoritative. The dashboard, history, alerts and charts are derived from the signed-in user's verified bills and entered meter readings.

## Run module demos

```powershell
python -m modules.document_processing.run_demo data/sample_bills/sample_bill.pdf
python -m modules.analysis.run_demo data/sample_records/sample_case.json
python -m modules.ml.run_experiment --dataset data/rewdp_sample/consumption.csv --dataset-source "Dataset name or URL" --reuse-terms "Recorded license or reuse terms"
```

The provider-specific parser and dataset command need locally supplied inputs. To select nonstandard dataset columns, pass `--consumption-column`, and optionally `--timestamp-column` and `--label-column`. Record the dataset name/source and the verified license or reuse terms with `--dataset-source` and `--reuse-terms`; the experiment does not validate those claims. ML output is written to `reports/ml_results/` by default; use `--output-dir` to choose another folder. Results are not fabricated when there is no dataset.

## Tests

```powershell
python -m pytest -q
```

With the project's virtual environment activated, run the command above or use `.venv\Scripts\python.exe -m pytest -q`. Tests use synthetic PDFs/records and temporary output paths; no external dataset or Tesseract installation is needed for the standard suite.

## Account and demonstration workflow

1. Register an account and log in.
2. Upload a redacted or synthetic PDF or supported image bill, review the extracted fields, add any visible billing month/reading/due dates, correct values and explicitly confirm.
3. Open its analysis and download the PDF report; upload a second bill to compare periods in History.
4. Add dated cumulative meter readings and set an optional target.
5. Review rule-based alerts and adjust in-app alert preferences under Account settings.
6. Ask Bijli Dost AI about bill terms, the review flow, verified bills, daily use, amounts, comparisons, tracker values or warnings. Local Qwen explanations are optional.
7. Open ML Experiment for saved output, if available, then sign out and log back in.

## Assistant privacy and behavior

Bijli Dost runs Qwen2.5 1.5B Instruct locally through the Windows x64 llama.cpp CPU build (Python 3.12). Python calculates bill figures and Qwen uses constrained decoding to select a relevant explanation from reviewed multilingual responses. Choose English, Urdu or Roman Urdu, or let the app infer the language. The response label distinguishes generated answers from rules. Verify suggestions against the original bill. The small model can misclassify a question. Only supported response choices are accepted. The model cannot supply monetary amounts.

Use **Ask Bijli Dost** on a dashboard bill or choose a record in the assistant page. Only confirmed records from the signed-in account are eligible. The chat endpoint accepts question, language (auto, en, ur, roman) and optional bill_id. Each question stands alone. The widget stores recent messages in the browser tab, scoped by account and selection. Use New chat to clear this history. No remote inference or API key is needed.

### Local model setup for another Windows computer

Run these commands from the repository root after the usual Python setup.

```powershell
.\setup_bijli_model.ps1
```

The script downloads the [official Qwen GGUF model](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) into instance and checks its SHA-256 against the publisher metadata. The weights are excluded from Git. First use may take longer while the model loads. Inference is serialized per process. A temporary local prompt file is removed after each request. Without weights or the optional CPU runtime the app provides a multilingual calculated summary and rule-based advice. Tests default to offline summaries. Set LOCAL_LLM to True in the Flask test config for an inference smoke test.


## Database information and monitoring

The default database engine is **SQLite**, accessed with Python's standard-library `sqlite3` module (there is no ORM). The default file is `instance/bijlisamajh.db` under the project root; `DATABASE_PATH` can override it. The five application tables are:

| Table | Purpose |
|---|---|
| `users` | Account name, email, password hash, and creation time. Password hashes are never shown by the monitor. |
| `verified_bills` | User-confirmed bill fields, verification flag, JSON payload, owner, and creation time. |
| `meter_readings` | Dated cumulative readings and account owner. |
| `user_settings` | Per-account targets, cycle dates, and alert preferences. |
| `app_settings` | Legacy/global settings retained during migration; monitor values are redacted. |

`/database-monitor` is disabled unless `DATABASE_MONITOR_ADMINS` contains one or more registered email addresses (comma-separated). For a local developer account, set the variable before starting the app, for example:

```powershell
$env:DATABASE_MONITOR_ADMINS = "developer@example.test"
```

The allowlisted account can see schema, relationships, aggregate totals, connection status, file size, and activity timestamps. Record browsing is read-only and restricted to that signed-in account; account emails/password hashes and saved bill JSON payloads are not exposed. The alert total is for the current account because alerts are generated from rules on demand and are not stored in a table. The most recent successful health check is held in process memory and resets when the app restarts. SQLite operation failures are logged with a SQLite error code, not query parameters or bill contents.

Inspect schema and counts manually without printing bill data:

```powershell
@'
import sqlite3
path = r"instance\bijlisamajh.db"
with sqlite3.connect(path) as db:
    for (name,) in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ):
        count = db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
        print(f"{name}: {count} records")
'@ | .\.venv\Scripts\python.exe -
```

Uploaded PDFs and supported images are saved temporarily in `uploads/` by default (override with `UPLOAD_FOLDER`), extracted, and removed in a `finally` cleanup path. They are not retained in the database. ML experiment files, when generated, are stored under `reports/ml_results/`, also outside SQLite.

## Extraction and meter-review limits

Selectable PDF text is tried first; scanned PDF pages and supported bill images use Tesseract OCR. OCR uses 300-DPI grayscale PDF pages with contrast normalization when selectable text is insufficient and for detected LESCO net-metering bills that need spatial payable matching. Generic labels are used for other bills; LESCO net-metering registers are not assumed to be one consumption total. Confidence labels describe rule-based label matching and are not calibrated OCR accuracy. Every value must be checked and confirmed by the user before it becomes verified.

Meter readings are sorted chronologically for analysis. Valid intervals and inconsistent intervals are shown separately with dates and endpoint readings. A decreasing or duplicate-date sequence prevents full-cycle totals, target progress, and daily allowance; a daily average is calculated only from valid intervals. Stored historical readings are never automatically changed or deleted.

## Data contracts and interpretation

Bill dates use ISO `YYYY-MM-DD`; unknown fields remain null; parsed records remain unverified until the user confirms the review form. Bill comparison shows total units and units per billing day. Meter usage is calculated from later minus earlier cumulative readings; duplicate dates and decreases are flagged and invalid sequences are not silently counted. Daily target allowance uses date difference from the latest reading to cycle end and is available only when remaining days are positive.

Deterministic alerts show codes, reasons and evidence. The 20% personal daily-rate change threshold is a prototype setting, not an official standard. An alert is a prompt to review, not proof of overbilling, a meter fault, theft or provider error. A bill amount may change independently from energy use because of tariffs, taxes, arrears or adjustments.

The ML experiment is separate from bill parsing and rule checks. Saved summaries include run name/time, source and reuse-term fields, features, train/test row counts, and held-out metrics only when genuine labels are supplied. Without genuine ground-truth labels, it reports anomaly counts/rates and does not report predictive accuracy metrics. REWD-P is a dataset source, not a bill/OCR dataset; its exact reuse terms were not established in the source check, so do not imply that redistribution is permitted. See `modules/ml/DATASET_NOTES.md`. The project currently contains no REWD-P CSV data or recorded real-dataset results; no real experiment has been run.

## Team ownership

| Member | Student ID | Area |
|---|---:|---|
| Noman Akhtar | 242748 | Flask app, frontend, persistence and integration |
| Nadir Hussain | 242754 | PDF validation, extraction, OCR and bill parsing |
| Ayesha Khan | 242760 | Analysis, history, meter tracking and rule alerts |
| Aleeza Noor | 242802 | Dataset preparation, ML experiment and evaluation |

## Limitations

- The LESCO parser is calibrated only to one observed net-metering layout; other bill variants require validation.
- OCR can misread digits, punctuation and dates. Human review is required.
- Meter readings are entered manually and cannot identify appliance-level usage.
- There is no live utility connection, payment or complaint feature, or proof of bill correctness.
- Bijli Dost AI uses local inference with a rules fallback. No external LLM, email or SMS notification service is configured.
- ML results depend on the selected dataset and do not establish household-specific anomaly accuracy.

## Phase 5 household forecasting

The dashboard and ML Experiment page read reports/ml_results/panel/results.json. Open the LUMS research section and choose a city and evaluation group. The single-household pilot is available separately.

To rebuild from the six local city folders, run these commands in the project virtual environment.

```powershell
python -m modules.ml.clean_panel
python -m modules.ml.train_panel
```

The local data/processed/rewdp folder holds audit.csv, hourly.csv, prediction files, household scores and the three final model files. The source CSVs remain unchanged. Only aggregate results are used by Flask. See [the study notes](reports/ml_results/panel/README.md) for assumptions and limitations.

## Personal 30-day outlook

Run `python -m modules.ml.monthly` after building the hourly panel to reproduce models/monthly_ridge.json. Flask reads these numeric coefficients. No model fitting runs during a web request.

The training target is the total kWh in a 30-day window. Each day needs at least 22 hourly observations. Average observed kW multiplied by 24 estimates the day's energy. Windows start weekly, require 30 complete days before and after the boundary, and simulate day 0, 7, 14 and 21 readings. Ridge learns a seasonal correction to a blend of recent daily use and meter pace. The evaluation excludes two homes per city from fitting. Overlapping windows are correlated. The final fit uses all eligible homes. The day-14 switch was chosen from this benchmark and has no independent test score.

The dashboard forecasts the 30 days after the selected reading or period end. Month-end and prior period length assumptions are displayed. For meter updates use one consistent cumulative register with the same opening value and date. A meter-only cycle uses the configured end date minus 30 days. Incomplete or decreasing sequences cannot determine a reliable meter pace. From day 14 use simple observed pace when available. The slider affects remaining energy only.

The rupee scenario multiplies predicted energy by the median effective cost of up to three comparable bills excluding recorded arrears. It does not calculate future tariff changes, slab rates or taxes. For net metering, project imports at the prior daily pace and show past median payable as a budget reference. No solar credit or household load is inferred. All outlooks are estimates and do not modify bill records.
