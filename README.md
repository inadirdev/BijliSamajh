BijliSamajh

BijliSamajh is a local Flask app for reviewing Pakistani electricity bills. Upload a PDF or image, check the extracted figures against the original bill, and confirm them to update your household dashboard.

## Features

- Detect LESCO, MEPCO, IESCO, FESCO and K-Electric bills, or select the provider manually.
- Review highlighted readings, charges, solar registers and up to 12 months of printed history when available.
- Compare consumption and costs, track meter readings and investigate unusual usage.
- Estimate the next 30 days of usage and cost, explore tariff scenarios and simulate appliance savings.
- Ask Bijli Dost about confirmed bills in English, Urdu or Roman Urdu.

## Run on Windows

Install 64-bit Python 3.11 or 3.12. Open PowerShell in the folder containing `app.py` and run the setup commands once.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For images and scanned PDFs, install [Tesseract OCR for Windows](https://github.com/stweil/tesseract/wiki) separately with English language data. PDFs with readable embedded text can work without OCR.

If Tesseract is installed in the default folder, verify it in the same PowerShell window you use to start the app.

```powershell
$env:TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"
& $env:TESSERACT_CMD --list-langs
```

Check that `eng` appears. Adjust the path if needed. The variable applies to the current PowerShell session.

### Start the app

```powershell
.\.venv\Scripts\python.exe app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000), create a local account and select **Upload bill**. The default upload limit is 10 MB. Correct any OCR errors before saving. Press **Ctrl+C** to stop the server.

## Optional local AI

Bijli Dost can answer using built-in rules. To enable local Qwen2.5 1.5B Instruct topic selection on Windows x64, run the setup script once with an internet connection, then restart the app.

```powershell
.\setup_bijli_model.ps1
```

Python calculates the bill figures. Qwen selects a relevant explanation.

## Data and forecasts

- SQLite stores local accounts and confirmed records in `instance/bijlisamajh.db`. Keep this file private. See the [SQLite guide](SQLITE_GUIDE.md) for database management.
- Personal forecasts use available bill history and meter readings. Estimates can differ from the utility's final bill. Grid imports exclude solar electricity used directly at home.
- **Model comparison** shows saved hourly forecasting results from the LUMS REWD-P dataset. Running the app with the supplied results requires no raw dataset or retraining.

## Run tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q