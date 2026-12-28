import io
import json
import sqlite3
from unittest.mock import patch

import pymupdf
from PIL import Image

from app import classify_review_fields, create_app


def pdf_bytes(text):
    document = pymupdf.open()
    page = document.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 550, 750), text)
    content = document.tobytes()
    document.close()
    return content


def png_bytes():
    image = Image.new("RGB", (200, 100), "white")
    content = io.BytesIO()
    image.save(content, format="PNG")
    return content.getvalue()


def bill_text(start, end, previous, current, units, amount):
    return (
        f"Previous Reading: {previous}\nCurrent Reading: {current}\nUnits Consumed: {units}\n"
        f"Billing Start Date: {start}\nBilling End Date: {end}\nBilling Days: 30\n"
        f"Payable Amount: Rs. {amount}"
    )


def upload_and_confirm(client, text):
    response = client.post("/upload", data={"bill_pdf": (io.BytesIO(pdf_bytes(text)), "bill.pdf")}, content_type="multipart/form-data")
    assert response.status_code == 302
    response = client.get(response.location)
    assert response.status_code == 200
    assert b"<h1>Bill Review</h1>" in response.data
    return client.post("/confirm", data={
        "confirm_review": "yes",
        "provider_format": "synthetic_demo_format",
        "billing_start": "2026-10-01" if "01/10/2026" in text else "2026-11-01",
        "billing_end": "2026-10-30" if "30/10/2026" in text else "2026-11-30",
        "billing_days": "30",
        "previous_reading": "12320" if "180" in text else "12500",
        "current_reading": "12500" if "180" in text else "12740",
        "reported_units": "180" if "180" in text else "240",
        "payable_amount": "6900" if "180" in text else "8650",
    })


def create_test_app(tmp_path):
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-secret",
        "DATABASE_PATH": str(tmp_path / "instance" / "test.db"),
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        "ML_RESULTS_FOLDER": str(tmp_path / "reports" / "ml_results"),
    })


def test_dashboard_bill_upload_review_confirmation_history_and_chart(tmp_path):
    app = create_test_app(tmp_path)
    client = app.test_client()
    assert client.get("/").status_code == 200
    assert b"Start with your first bill" in client.get("/").data

    first = bill_text("01/10/2026", "30/10/2026", 12320, 12500, 180, 6900)
    response = upload_and_confirm(client, first)
    assert response.status_code == 302
    assert "/analysis/1" in response.location

    second = bill_text("01/11/2026", "30/11/2026", 12500, 12740, 240, 8650)
    response = upload_and_confirm(client, second)
    assert "/analysis/2" in response.location
    analysis = client.get(response.location)
    assert b"8.0 units/day" in analysis.data
    history = client.get("/history")
    assert b"33.33" not in history.data  # period table shows rates, not change percentages
    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert b"Billing trends" in dashboard.data
    assert b"Electricity Bill Intelligence" in dashboard.data
    assert b"Smart Bill Analysis" in dashboard.data
    assert b"Bijli Dost AI" in dashboard.data
    assert b"180.0" in dashboard.data
    assert b"240.0" in dashboard.data

    comparison = client.get("/history?first_bill=1&second_bill=2")
    assert b"+60.00 units" in comparison.data
    assert b"+1750.00" in comparison.data
    report = client.get("/analysis/2/report.pdf")
    assert report.status_code == 200
    assert report.mimetype == "application/pdf"
    report_document = pymupdf.open(stream=report.data, filetype="pdf")
    assert "Units consumed: 240.0" in report_document[0].get_text()
    report_document.close()

    answer = client.post("/assistant", data={"question": "How many units per day?"})
    assert answer.status_code == 200
    assert b"8.0 units/day" in answer.data
    chat = client.post("/api/assistant/chat", json={"question": "How much electricity did I consume?"})
    assert chat.status_code == 200
    assert "240.0 units" in chat.json["answer"]
    assert chat.json["status"]["provider"] == "local_rule_based"
    assert chat.json["status"]["llm_connected"] is False
    extraction_help = client.post(
        "/api/assistant/chat",
        json={"question": "What does OCR extracted information mean?"},
    )
    assert "OCR values are suggestions" in extraction_help.json["answer"]
    assert "utility systems" in extraction_help.json["answer"]
    assert "Possible explanations" in client.post(
        "/api/assistant/chat",
        json={"question": "Why is my electricity bill so high?"},
    ).json["answer"]
    assert client.post("/api/assistant/chat", json={"question": " "}).status_code == 400


def test_upload_rejects_unsupported_file_and_confirmation_requires_review(tmp_path):
    client = create_test_app(tmp_path).test_client()
    response = client.post("/upload", data={"bill_pdf": (io.BytesIO(b"text"), "bill.txt")}, content_type="multipart/form-data", follow_redirects=True)
    assert b"Choose a PDF, PNG, JPEG, TIFF, or WebP bill" in response.data

    text = bill_text("01/11/2026", "30/11/2026", 12500, 12740, 240, 8650)
    response = client.post("/upload", data={"bill_pdf": (io.BytesIO(pdf_bytes(text)), "bill.pdf")}, content_type="multipart/form-data")
    review = client.get(response.location)
    assert b"confirm_review" in review.data
    response = client.post("/confirm", data={"reported_units": "240"}, follow_redirects=True)
    assert b"Review the extracted values and confirm" in response.data


def test_image_upload_uses_ocr_and_renders_review(tmp_path):
    client = create_test_app(tmp_path).test_client()
    with patch(
        "modules.document_processing.bill_parser.ocr_image_with_layout",
        return_value=[{
            "text": "Units Consumed: 75\nPayable Amount: Rs. 1200",
            "words": [],
            "width": 200,
            "height": 100,
        }],
    ):
        response = client.post(
            "/upload",
            data={"bill_pdf": (io.BytesIO(png_bytes()), "bill.png")},
            content_type="multipart/form-data",
        )
    assert response.status_code == 302
    review = client.get(response.location)
    assert review.status_code == 200
    assert b"<h1>Bill Review</h1>" in review.data
    assert b"data-category=\"extracted\" data-field-count=\"2\"" in review.data
    assert b"data-category=\"missing\" data-field-count=\"9\"" in review.data
    assert b"Not verified" in review.data
    assert b'name="billing_month"' in review.data
    assert b'name="reading_date"' in review.data
    assert b'name="due_date"' in review.data
    assert b"Technical extraction details" in review.data
    assert b"Not detected" in review.data


def test_review_classifies_uncertain_fields_separately_and_counts_user_confirmed_values():
    bill = {
        "verified": False,
        "reported_units": None,
        "payable_amount": 8650,
    }
    evidence = {
        "reported_units": {
            "confidence": "uncertain",
            "reason": "Separate import, export, and net-metering registers do not identify one total.",
        },
        "payable_amount": {
            "confidence": "medium",
            "reason": "Matched the payable-within-due-date amount.",
        },
    }
    classification = classify_review_fields(bill, evidence)
    assert classification["counts"] == {
        "extracted": 1,
        "uncertain": 1,
        "missing": 9,
        "user_confirmed": 0,
    }
    assert len(classification["fields"]) == 11
    assert sum(classification["counts"].values()) == len(classification["fields"])
    reported_units = next(row for row in classification["fields"] if row["field"] == "reported_units")
    assert reported_units["category"] == "uncertain"
    assert reported_units["requires_confirmation"] is True
    assert len({row["field"] for row in classification["fields"]}) == len(classification["fields"])

    confirmed = classify_review_fields(
        {"verified": True, "reported_units": 240},
        {"reported_units": {"confidence": "uncertain", "reason": "Original extraction was uncertain."}},
    )
    assert confirmed["counts"]["user_confirmed"] == 1
    assert confirmed["counts"]["uncertain"] == 0
    assert next(row for row in confirmed["fields"] if row["field"] == "reported_units")["category"] == "user_confirmed"


def test_review_page_renders_each_bill_field_once_with_distinct_statuses(tmp_path):
    client = create_test_app(tmp_path).test_client()
    bill = {
        "provider_format": "lesco_net_metering",
        "verified": False,
        "reported_units": None,
        "payable_amount": 8650,
    }
    extraction = {
        "bill": bill,
        "review_required": ["reported_units"],
        "errors": [],
        "extraction_metadata": {
            "method": "ocr",
            "provider_format": "lesco_net_metering",
            "field_evidence": {
                "reported_units": {
                    "confidence": "uncertain",
                    "reason": "Separate import, export, and net-metering registers do not identify one total.",
                },
                "payable_amount": {
                    "confidence": "medium",
                    "reason": "Matched the payable-within-due-date amount.",
                },
            },
            "confidence_note": "Rule-based evidence, not calibrated OCR accuracy.",
            "notes": ["Separate net-metering registers were not combined into reported units."],
        },
    }
    with client.session_transaction() as browser_session:
        browser_session["bill_review"] = extraction

    page = client.get("/review")
    assert b'data-category="extracted" data-field-count="1"' in page.data
    assert b'data-category="uncertain" data-field-count="1"' in page.data
    assert b'data-category="missing" data-field-count="9"' in page.data
    assert b'data-category="user_confirmed" data-field-count="0"' in page.data
    assert b'<tr data-field="reported_units" data-category="uncertain">' in page.data
    assert page.data.count(b'data-field="reported_units"') == 1
    assert b"Not determined" in page.data
    assert b"Not detected" in page.data
    assert b'name="provider_format"' not in page.data
    technical_details = page.data.split(b'<details class="review-technical-details', 1)[1].split(b"</details>", 1)[0]
    assert b"lesco_net_metering" in technical_details


def test_bill_review_dates_are_validated_and_saved_after_confirmation(tmp_path):
    app = create_test_app(tmp_path)
    client = app.test_client()
    response = client.post(
        "/upload",
        data={"bill_pdf": (io.BytesIO(pdf_bytes(bill_text(
            "01/11/2026", "30/11/2026", 12500, 12740, 240, 8650
        ))), "bill.pdf")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 302
    invalid = client.post("/confirm", data={
        "confirm_review": "yes",
        "billing_month": "2026-13",
        "reading_date": "2026-11-14",
        "due_date": "2026-11-27",
    }, follow_redirects=True)
    assert b"Billing month must use YYYY-MM format" in invalid.data
    assert b'value="2026-13"' in invalid.data
    with sqlite3.connect(app.config["DATABASE_PATH"]) as database:
        assert database.execute("SELECT COUNT(*) FROM verified_bills").fetchone()[0] == 0

    invalid_due_date = client.post("/confirm", data={
        "confirm_review": "yes",
        "billing_month": "2026-11",
        "reading_date": "2026-11-14",
        "due_date": "2026-11-13",
    }, follow_redirects=True)
    assert b"Due date cannot be before the reading date" in invalid_due_date.data
    with sqlite3.connect(app.config["DATABASE_PATH"]) as database:
        assert database.execute("SELECT COUNT(*) FROM verified_bills").fetchone()[0] == 0

    saved = client.post("/confirm", data={
        "confirm_review": "yes",
        "billing_month": "2026-11",
        "reading_date": "2026-11-14",
        "due_date": "2026-11-27",
        "billing_start": "2026-11-01",
        "billing_end": "2026-11-30",
        "billing_days": "30",
        "previous_reading": "12500",
        "current_reading": "12740",
        "reported_units": "240",
        "payable_amount": "8650",
        "provider_format": "synthetic_demo_format",
    })
    assert saved.status_code == 302
    with sqlite3.connect(app.config["DATABASE_PATH"]) as database:
        row = database.execute(
            "SELECT billing_month, reading_date, due_date, verified FROM verified_bills"
        ).fetchone()
    assert row == ("2026-11", "2026-11-14", "2026-11-27", 1)


def test_tracker_rejects_non_finite_meter_values(tmp_path):
    client = create_test_app(tmp_path).test_client()
    response = client.post("/tracker", data={
        "timestamp": "2026-12-01",
        "cumulative_reading": "NaN",
        "target_units": "50",
    }, follow_redirects=True)
    assert b"non-negative cumulative meter reading" in response.data
    assert b"No readings have been saved" in client.get("/tracker").data


def test_tracker_duplicate_dates_dashboard_empty_ml_and_ml_file_safety(tmp_path):
    client = create_test_app(tmp_path).test_client()
    assert client.get("/ml-results").status_code == 200
    empty_ml = client.get("/ml-results")
    assert b"Experiment not run" in empty_ml.data
    assert b"There is no local CSV dataset" in empty_ml.data
    assert b"No real-dataset experiment has been run" in empty_ml.data
    assert b"Model information" not in empty_ml.data
    assert b"Evaluation metrics" not in empty_ml.data
    assert b"Saved experiment visualization" not in empty_ml.data
    assert client.get("/ml-results/../../app.py").status_code == 404
    base = {"cumulative_reading": "100", "target_units": "50", "cycle_end_date": "2026-12-30"}
    client.post("/tracker", data={**base, "timestamp": "2026-12-01"})
    client.post("/tracker", data={**base, "timestamp": "2026-12-05", "cumulative_reading": "120"})
    tracker = client.get("/tracker")
    assert b"20.0 units" in tracker.data
    duplicate = client.post("/tracker", data={**base, "timestamp": "2026-12-05"}, follow_redirects=True)
    assert b"already exists for that date" in duplicate.data


def test_tracker_rejects_decreasing_readings_and_historical_inconsistency(tmp_path):
    client = create_test_app(tmp_path).test_client()
    common = {"target_units": "", "cycle_end_date": ""}
    client.post("/tracker", data={**common, "timestamp": "2026-12-02", "cumulative_reading": "100"})
    later_decrease = client.post(
        "/tracker",
        data={**common, "timestamp": "2026-12-03", "cumulative_reading": "90"},
        follow_redirects=True,
    )
    assert b"cannot be lower than the previous dated" in later_decrease.data

    client.post("/tracker", data={**common, "timestamp": "2026-12-04", "cumulative_reading": "120"})
    historical_increase = client.post(
        "/tracker",
        data={**common, "timestamp": "2026-12-03", "cumulative_reading": "130"},
        follow_redirects=True,
    )
    assert b"cannot exceed a later dated" in historical_increase.data
    assert b"90.0" not in client.get("/tracker").data


def test_ml_results_page_reads_saved_summary_and_plot(tmp_path):
    ml_folder = tmp_path / "reports" / "ml_results"
    ml_folder.mkdir(parents=True)
    (ml_folder / "summary.json").write_text(json.dumps({
        "dataset": {"path": "test.csv", "prepared_rows": 12},
        "model": {"name": "IsolationForest", "parameters": {"random_state": 42}},
        "baseline": {"name": "rolling_mean_plus_2_std"},
        "anomaly_summary": {"rows": 12, "model_anomalies": 1, "baseline_anomalies": 2},
        "metrics": None,
        "limitations": ["Synthetic test only."],
        "output_files": ["summary.json", "anomaly_results.csv", "anomaly_plot.png"],
    }), encoding="utf-8")
    (ml_folder / "anomaly_plot.png").write_bytes(b"not-an-image")
    client = create_test_app(tmp_path).test_client()
    page = client.get("/ml-results")
    assert page.status_code == 200
    assert b"test.csv" in page.data
    assert b"Synthetic test only" in page.data
    assert b"Training rows" in page.data
    assert b"No genuine ground-truth labels and held-out evaluation results are recorded" in page.data
    assert client.get("/ml-results/anomaly_plot.png").status_code == 200


def test_ml_results_page_displays_saved_provenance_and_test_metrics(tmp_path):
    ml_folder = tmp_path / "reports" / "ml_results"
    ml_folder.mkdir(parents=True)
    (ml_folder / "summary.json").write_text(json.dumps({
        "experiment": {"name": "Demo run", "run_at_utc": "2026-12-01T10:00:00+00:00"},
        "provenance": {"dataset_source": "Local test fixture", "reuse_terms": "Test-only"},
        "dataset": {
            "path": "test.csv",
            "prepared_rows": 20,
            "features": ["consumption", "rolling_mean"],
            "label_column": "ground_truth",
        },
        "preprocessing": {"evaluation_split": "first 70% train, final 30% test", "train_rows": 14, "test_rows": 6},
        "model": {"name": "IsolationForest", "parameters": {"random_state": 42}},
        "baseline": {"name": "rolling_mean_plus_2_std"},
        "anomaly_summary": {"rows": 20, "model_anomalies": 2, "baseline_anomalies": 1},
        "metrics": {
            "isolation_forest": {
                "precision": 0.5,
                "recall": 1.0,
                "f1": 0.67,
                "confusion_matrix": [[3, 1], [0, 2]],
            },
            "baseline": {
                "precision": 1.0,
                "recall": 0.5,
                "f1": 0.67,
                "confusion_matrix": [[4, 0], [1, 1]],
            },
        },
        "limitations": ["Synthetic test only."],
        "output_files": [],
    }), encoding="utf-8")
    page = create_test_app(tmp_path).test_client().get("/ml-results")
    assert page.status_code == 200
    assert b"Demo run" in page.data
    assert b"Local test fixture" in page.data
    assert b"Test-only" in page.data
    assert b"Training rows" in page.data and b"14" in page.data
    assert b"Held-out rows" in page.data and b"6" in page.data
    assert b"<h2>Evaluation metrics</h2>" in page.data
    assert b"Confusion matrix" in page.data
    assert b"0.5" in page.data and b"1.0" in page.data


def test_analysis_alert_routes_and_responsive_navigation(tmp_path):
    client = create_test_app(tmp_path).test_client()
    empty_analysis = client.get("/analysis")
    assert empty_analysis.status_code == 302
    assert "/history" in empty_analysis.location
    assert b"No alerts to review" in client.get("/alerts").data

    text = bill_text("01/11/2026", "30/11/2026", 12500, 12740, 240, 8650)
    response = client.post(
        "/upload",
        data={"bill_pdf": (io.BytesIO(pdf_bytes(text)), "bill.pdf")},
        content_type="multipart/form-data",
    )
    response = client.post("/confirm", data={
        "confirm_review": "yes",
        "provider_format": "synthetic_demo_format",
    })
    assert response.status_code == 302
    assert "/analysis/1" in response.location
    assert client.get("/analysis").location.endswith("/analysis/1")

    dashboard = client.get("/")
    assert b"Verified bills" in dashboard.data
    assert b"Alerts" in dashboard.data
    alerts = client.get("/alerts")
    assert alerts.status_code == 200
    assert b"Missing Field" in alerts.data
    assert b"Open bill analysis" in alerts.data


def test_upload_page_provides_dropzone_and_safe_processing_error(tmp_path):
    client = create_test_app(tmp_path).test_client()
    page = client.get("/upload")
    assert b"Drag and drop your bill here" in page.data
    assert b"upload.js" in page.data

    response = client.post(
        "/upload",
        data={"bill_pdf": (io.BytesIO(b"not a pdf"), "bill.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"The file is not a readable PDF" in response.data
    assert b"Traceback" not in response.data

def test_statement_review_and_report(tmp_path):
    client = create_test_app(tmp_path).test_client()
    text = """Bill Month: NOV 2026
Reading Date: 22 NOV 2026
Due Date: 05 DEC 2026
Units Consumed: 200
Cost of Electricity: 5,000
GST: 800
FPA: (120.50)
Payable Within Due Date: 5679.50"""
    response = client.post("/upload", data={"bill_pdf": (io.BytesIO(pdf_bytes(text)), "sample.pdf")}, follow_redirects=True)
    for value in (b'2026-11', b'2026-12-05', b'2026-11-22', b'-120.50', b'5000', b'5679.5'):
        assert value in response.data
    form = {"confirm_review": "yes", "charge_energy": "5000", "charge_gst": "810",
            "charge_fuel": "-120.50", "payable_amount": "5679.50"}
    assert client.post("/confirm", data=dict(form, charge_gst="nan")).location.endswith("/review")
    html = client.post("/confirm", data=form, follow_redirects=True).data
    assert b"5,689.50" in html and b"-10.00" in html
    with pymupdf.open(stream=client.get("/analysis/1/report.pdf").data, filetype="pdf") as pdf:
        assert "General sales tax: 810.00" in "".join(page.get_text() for page in pdf)


def test_preview_is_private_and_released(tmp_path):
    app = create_test_app(tmp_path)
    client = app.test_client()
    def upload():
        pdf = pdf_bytes("Units Consumed: 120\nBilling Days: 31\nPayable Amount: 4500")
        page = client.post("/upload", data={"bill_pdf": (io.BytesIO(pdf), "test.pdf")}, follow_redirects=True)
        assert b'data-source="reported_units"' in page.data
        with client.session_transaction() as session:
            return "/review/preview/" + session["preview_key"]

    url = upload()
    response = client.get(url)
    assert response.mimetype == "image/jpeg" and "no-store" in response.headers["Cache-Control"]
    assert app.test_client().get(url).status_code == 404
    replacement = upload()
    assert client.get(url).status_code == 404
    client.post("/confirm", data={"confirm_review": "yes", "payable_amount": "4500"})
    assert client.get(replacement).status_code == 404


def test_dashboard_chat_scoped_bill_and_language(tmp_path):
    app = create_test_app(tmp_path)
    client = app.test_client()
    upload_and_confirm(client, bill_text("01/10/2026", "30/10/2026", 12320, 12500, 180, 6900))
    upload_and_confirm(client, bill_text("01/11/2026", "30/11/2026", 12500, 12740, 240, 8650))
    payload = {"question":"Mera bill samjhao", "bill_id":"1", "language":"auto"}
    reply = client.post("/api/assistant/chat", json=payload).json
    assert reply["bill_id"] == 1 and "Adaigi" in reply["answer"]
    assert "6900" in reply["answer"] and "8650" not in reply["answer"]
    assert client.post("/api/assistant/chat", json=dict(payload, bill_id=999)).status_code == 400
    assert client.post("/api/assistant/chat", json=dict(payload, language="xyz")).status_code == 400
    page = client.post("/assistant", data=dict(payload, language="ur"))
    assert "واجب الادا" in page.get_data(as_text=True)
