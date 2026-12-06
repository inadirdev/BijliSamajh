# Dataset source notes

Source checked on 2026-12-05: [LUMS Energy Institute — Residential Energy and Weather Data Pakistan (REWD-P)](https://lei.lums.edu.pk/datasets/residential-energy-and-weather-data-pakistan.html).

The source page describes household electricity use from 60 households across six cities, measured at one-minute granularity for about one year, alongside a separate weather dataset. It provides city/household energy CSV downloads, weather CSV downloads, a metadata workbook, and a ZIP download. This is residential consumption/weather data; it is not electricity-bill PDFs or OCR labels.

The page describes the data as open-source, but this check did not identify a specific license text or redistribution terms. Before downloading or redistributing data, review the current metadata and linked terms, retain source attribution, and do not commit a large or restricted source dataset. No REWD-P file, schema, ground-truth anomaly labels, or experiment result has been assumed or included in this repository. When the team obtains a permitted subset, inspect its exact columns, units, timestamps, missingness and labels before passing the selected CSV column to `run_experiment.py`.

If access or suitable labels are unavailable, the automated tests run the full pipeline on small generated data solely to verify functionality. That synthetic run is not evidence of real-world anomaly-detection accuracy.