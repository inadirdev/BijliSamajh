"""Flask routes and local SQLite integration for BijliSamajh."""

import json
import hmac
import io
import math
import os
import re
import secrets
import sqlite3
import uuid
from datetime import date, datetime, timezone

import pymupdf
from flask import Flask, abort, current_app, flash, g, jsonify, redirect, render_template, request, send_file, send_from_directory, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from config import BASE_DIR, DATABASE_MONITOR_ADMINS, DATABASE_PATH, DEBUG, MAX_UPLOAD_BYTES, SECRET_KEY, UPLOAD_FOLDER
from modules.analysis.bill_analysis import analyze_bill
from modules.analysis.history_comparison import compare_bills
from modules.analysis.meter_tracker import analyze_meter_readings
from modules.document_processing.bill_parser import parse_bill
from modules.document_processing.statement import CHARGES, breakdown, submitted_charges
from modules.document_processing.validation import SUPPORTED_BILL_EXTENSIONS
from services.panel_report import load_panel
from services.tariff_estimator import estimate as estimate_bill
from services.energy_coach import coach
from services.personal_forecast import forecast
from services.printed_history import report, reviewed_history
from services.dashboard import dashboard, month
from services import review_preview as previews
from services import bijli_llm
from services.ai_assistant import answer_question, assistant_status
from services.ai_context import build_user_context
from services.consumption_forecast import ForecastServiceError, load_forecast_page_data
from services.database_monitor import build_monitor_report


REVIEW_FIELD_LABELS = (
    ("billing_month", "Billing month"),
    ("reading_date", "Reading date"),
    ("due_date", "Due date"),
    ("billing_start", "Billing period start"),
    ("billing_end", "Billing period end"),
    ("billing_days", "Billing days"),
    ("previous_reading", "Previous meter reading"),
    ("current_reading", "Current meter reading"),
    ("reported_units", "Reported units"),
    ("payable_amount", "Payable amount"),
    ("tariff_label", "Tariff label"),
)
REVIEW_FIELD_CATEGORIES = ("extracted", "uncertain", "missing", "user_confirmed")
REVIEW_CATEGORY_LABELS = {
    "extracted": "Extracted",
    "uncertain": "Uncertain",
    "missing": "Missing",
    "user_confirmed": "User-confirmed",
}


def classify_review_fields(bill, field_evidence):
    """Classify every reviewable bill value exactly once from the record and evidence."""
    counts = {category: 0 for category in REVIEW_FIELD_CATEGORIES}
    fields = []
    for field, label in REVIEW_FIELD_LABELS:
        value = bill.get(field)
        evidence = field_evidence.get(field) or {}
        confidence = str(evidence.get("confidence") or "").lower()

        if bill.get("verified") and value is not None:
            category = "user_confirmed"
            confidence_label = "User-confirmed"
            reason = "The user explicitly confirmed this saved value."
        elif confidence == "uncertain":
            category = "uncertain"
            confidence_label = "Uncertain"
            reason = evidence.get("reason") or "The available extraction evidence is inconclusive."
        elif value is not None:
            category = "extracted"
            confidence_label = confidence.title() if confidence else "Not recorded"
            reason = evidence.get("reason") or "A value is present in the extracted bill record."
        else:
            category = "missing"
            confidence_label = "Not detected"
            reason = evidence.get("reason") or "No supported label was detected for this field."

        counts[category] += 1
        fields.append({
            "field": field,
            "label": label,
            "value": value,
            "category": category,
            "category_label": REVIEW_CATEGORY_LABELS[category],
            "confidence": confidence_label,
            "reason": reason,
            "requires_confirmation": category != "user_confirmed",
        })
    return {"fields": fields, "counts": counts}


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=SECRET_KEY,
        MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES,
        DATABASE_PATH=DATABASE_PATH,
        UPLOAD_FOLDER=UPLOAD_FOLDER,
        ML_RESULTS_FOLDER=os.path.join(BASE_DIR, "reports", "ml_results"),
        DATABASE_MONITOR_ADMINS=DATABASE_MONITOR_ADMINS,
        AUTH_ENABLED=True,
        CSRF_ENABLED=True,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "").lower() in {"1", "true", "yes"},
        DEBUG=DEBUG,
    )
    test_config = test_config or {}
    app.config.update(test_config)
    app.config["DATABASE_MONITOR_ADMINS"] = frozenset(
        str(email).strip().casefold()
        for email in app.config["DATABASE_MONITOR_ADMINS"]
        if str(email).strip()
    )
    app.extensions["database_monitor_state"] = {"last_successful_check": None}
    if app.testing:
        if "AUTH_ENABLED" not in test_config:
            app.config["AUTH_ENABLED"] = False
        if "CSRF_ENABLED" not in test_config:
            app.config["CSRF_ENABLED"] = False

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(app.config["DATABASE_PATH"])), exist_ok=True)
    initialize_database(app.config["DATABASE_PATH"])

    @app.before_request
    def load_user_and_enforce_security():
        g.current_user = None
        user_id = session.get("user_id")
        if user_id is not None:
            user = _database().execute(
                "SELECT id, full_name, email FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if user:
                g.current_user = dict(user)
            else:
                session.clear()

        if request.method == "POST" and app.config["CSRF_ENABLED"]:
            expected = session.get("_csrf_token")
            submitted = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
            if not expected or not submitted or not hmac.compare_digest(expected, submitted):
                return "Invalid or expired form token. Reload the page and try again.", 400

        endpoint = request.endpoint
        if not app.config["AUTH_ENABLED"] or endpoint is None:
            return None
        if endpoint in {"login", "register", "health", "static"}:
            if g.current_user and endpoint in {"login", "register"}:
                return redirect(url_for("index"))
            return None
        if g.current_user is None:
            flash("Log in to access your household records.", "info")
            return redirect(url_for("login"))
        return None

    @app.context_processor
    def inject_template_state():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)
        return {
            "csrf_token_value": session["_csrf_token"],
            "assistant_service_status": assistant_status(),
        }

    @app.teardown_appcontext
    def close_database(_error=None):
        database = g.pop("database", None)
        if database is not None:
            database.close()

    @app.errorhandler(413)
    def upload_too_large(_error):
        flash("The selected file is larger than the 10 MB limit.", "danger")
        return redirect(url_for("upload"))

    @app.errorhandler(sqlite3.Error)
    def database_operation_failed(error):
        error_code = getattr(error, "sqlite_errorcode", "unavailable")
        app.logger.error("Database operation failed (SQLite error code %s).", error_code)
        if isinstance(error_code, int) and (error_code & 255) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            return ("Database busy. Finish any pending edits in DB Browser, then return "
                    "to the previous page and retry.", 503, {"Retry-After": "5"})
        return "A database operation failed. No changes were reported as successful; try again later.", 500

    @app.route("/")
    def index():
        bills = _bills()
        view = dashboard(bills, request.args.get("bill", type=int))
        latest = view["latest"]
        analysis = analyze_bill(latest, [b for b in view["bills"] if month(b) and month(b)<month(latest)]) if latest else None
        readings = _readings()
        settings = _settings()
        tracker = analyze_meter_readings(readings, _float_or_none(settings.get("target_units")), settings.get("cycle_end_date")) if readings else None
        warnings = (analysis["warnings"] if analysis else []) + (tracker["warnings"] if tracker else [])
        warnings = _filter_alerts(warnings, settings)
        outlook = forecast(bills, latest, readings, settings)
        return render_template(
            "index.html", ledger=report(latest or {}), outlook=outlook, plan=coach(bills,latest,outlook), panel=load_panel(app.config["ML_RESULTS_FOLDER"]), **view, month=month,
            tracker=tracker, settings=settings, warnings=warnings,
            notification_count=len(warnings),
        )

    @app.route("/api/bill-estimate", methods=["POST"])
    def bill_estimate():
        try:
            return jsonify(estimate_bill(request.get_json(silent=True) or {}))
        except (ValueError, TypeError, OverflowError) as exc:
            return jsonify({"error": str(exc) or "Please check the estimate inputs."}), 400

    @app.route("/health")
    def health():
        return jsonify({"status": "running", "project": "BijliSamajh"})

    @app.route("/database-monitor")
    def database_monitor():
        if (
            not g.current_user
            or g.current_user["email"].casefold() not in app.config["DATABASE_MONITOR_ADMINS"]
        ):
            abort(403)
        search = request.args.get("search", "").strip()
        if len(search) > 100:
            abort(400, description="Search text must be 100 characters or fewer.")
        try:
            page = int(request.args.get("page", "1"))
        except ValueError:
            abort(400, description="Page must be a positive number.")
        if page < 1:
            abort(400, description="Page must be a positive number.")

        state = app.extensions["database_monitor_state"]
        try:
            report = build_monitor_report(
                _database(),
                app.config["DATABASE_PATH"],
                g.current_user["id"],
                len(_current_user_alerts()),
                selected_table=request.args.get("table") or None,
                search=search,
                page=page,
                last_successful_check=state["last_successful_check"],
            )
        except ValueError as error:
            abort(400, description=str(error))
        state["last_successful_check"] = report["last_successful_check"]
        return render_template("database_monitor.html", report=report, search=search)

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "GET":
            return render_template("register.html")

        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().casefold()
        password = request.form.get("password", "")
        password_confirmation = request.form.get("password_confirmation", "")
        if not full_name or len(full_name) > 100:
            flash("Enter a name between 1 and 100 characters.", "danger")
            return render_template("register.html"), 400
        if not _valid_email(email):
            flash("Enter a valid email address.", "danger")
            return render_template("register.html"), 400
        if not 10 <= len(password) <= 128:
            flash("Choose a password between 10 and 128 characters.", "danger")
            return render_template("register.html"), 400
        if password != password_confirmation:
            flash("The password confirmation does not match.", "danger")
            return render_template("register.html"), 400

        database = _database()
        try:
            with database:
                is_first_user = database.execute("SELECT 1 FROM users LIMIT 1").fetchone() is None
                cursor = database.execute(
                    "INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?)",
                    (full_name, email, generate_password_hash(password)),
                )
                if is_first_user:
                    _claim_legacy_records(database, cursor.lastrowid)
        except sqlite3.IntegrityError:
            flash("An account with that email address already exists.", "danger")
            return render_template("register.html"), 409

        flash("Account created. Log in to continue.", "success")
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return render_template("login.html")

        email = request.form.get("email", "").strip().casefold()
        password = request.form.get("password", "")
        user = _database().execute(
            "SELECT id, password_hash FROM users WHERE email = ? COLLATE NOCASE",
            (email,),
        ).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Email or password is incorrect.", "danger")
            return render_template("login.html"), 401

        session.clear()
        session["user_id"] = user["id"]
        session["_csrf_token"] = secrets.token_urlsafe(32)
        return redirect(url_for("index"))

    @app.route("/logout", methods=["POST"])
    def logout():
        previews.discard(session.pop("preview_key", None))
        session.clear()
        flash("You have been logged out.", "success")
        return redirect(url_for("login"))

    @app.route("/account", methods=["GET", "POST"])
    def account():
        settings = _settings()
        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().casefold()
            target_value = request.form.get("target_units", "").strip()
            cycle_end = request.form.get("cycle_end_date", "").strip()
            if not full_name or len(full_name) > 100:
                flash("Enter a name between 1 and 100 characters.", "danger")
                return render_template("account.html", settings=settings), 400
            if not _valid_email(email):
                flash("Enter a valid email address.", "danger")
                return render_template("account.html", settings=settings), 400
            target_units = None
            if target_value:
                try:
                    target_units = float(target_value)
                    if not math.isfinite(target_units) or target_units < 0:
                        raise ValueError
                except ValueError:
                    flash("Target units must be a non-negative number.", "danger")
                    return render_template("account.html", settings=settings), 400
            if cycle_end:
                try:
                    cycle_end = date.fromisoformat(cycle_end).isoformat()
                except ValueError:
                    flash("Cycle end date must use YYYY-MM-DD format.", "danger")
                    return render_template("account.html", settings=settings), 400

            database = _database()
            try:
                with database:
                    database.execute(
                        "UPDATE users SET full_name = ?, email = ? WHERE id = ?",
                        (full_name, email, g.current_user["id"]),
                    )
                    _save_setting("target_units", target_units, database=database)
                    _save_setting("cycle_end_date", cycle_end or "", database=database)
                    for key in ("notify_bill_alerts", "notify_meter_alerts", "notify_missing_fields"):
                        _save_setting(key, "1" if request.form.get(key) == "1" else "0", database=database)
            except sqlite3.IntegrityError:
                flash("An account with that email address already exists.", "danger")
                return render_template("account.html", settings=settings), 409
            flash("Account settings saved.", "success")
            return redirect(url_for("account"))

        return render_template("account.html", settings=settings)

    @app.route("/account/password", methods=["POST"])
    def change_password():
        old_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirmation = request.form.get("password_confirmation", "")
        row = _database().execute(
            "SELECT password_hash FROM users WHERE id = ?", (g.current_user["id"],)
        ).fetchone()
        if not check_password_hash(row["password_hash"], old_password):
            flash("Current password is incorrect.", "danger")
        elif not 10 <= len(new_password) <= 128:
            flash("Choose a password between 10 and 128 characters.", "danger")
        elif new_password != confirmation:
            flash("The new password confirmation does not match.", "danger")
        else:
            _database().execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new_password), g.current_user["id"]),
            )
            _database().commit()
            flash("Password changed successfully.", "success")
        return redirect(url_for("account"))

    @app.route("/analysis")
    def analysis_overview():
        bills = compare_bills(_bills())
        if not bills:
            flash("Confirm a bill before viewing its analysis.", "info")
            return redirect(url_for("history"))
        return redirect(url_for("bill_analysis", bill_id=bills[-1]["id"]))

    @app.route("/alerts")
    def alerts():
        return render_template("alerts.html", alerts=_current_user_alerts())

    @app.route("/upload", methods=["GET", "POST"])
    def upload():
        if request.method == "GET":
            return render_template("upload.html")
        uploaded = request.files.get("bill_pdf")
        if uploaded is None or not uploaded.filename:
            flash("Choose a PDF or image bill to upload.", "danger")
            return redirect(url_for("upload"))
        extension = os.path.splitext(uploaded.filename)[1].lower()
        if extension not in SUPPORTED_BILL_EXTENSIONS:
            flash("Choose a PDF, PNG, JPEG, TIFF, or WebP bill.", "danger")
            return redirect(url_for("upload"))

        path = os.path.join(app.config["UPLOAD_FOLDER"], f"{uuid.uuid4().hex}{extension}")
        try:
            uploaded.save(path)
            hint = request.form.get("provider", "").strip()
            extraction = parse_bill(path, hint) if hint else parse_bill(path)
            previews.discard(session.pop("preview_key", None))
            try:
                session["preview_key"] = previews.create(path, _current_user_id())
            except (OSError, ValueError, RuntimeError):
                flash("Preview unavailable. Check the original document separately.", "warning")
            session["bill_review"] = extraction
            session.pop("bill_review_values", None)
            return redirect(url_for("review"))
        except ValueError as error:
            flash(str(error), "danger")
        except Exception as error:
            app.logger.exception("Bill upload processing failed")
            flash("The bill could not be processed. Check that it is a readable PDF and try again.", "danger")
        finally:
            if os.path.exists(path):
                os.remove(path)
        return redirect(url_for("upload"))

    @app.get("/review/preview/<key>")
    def review_preview(key):
        if not session.get("bill_review") or key != session.get("preview_key"):
            abort(404)
        data = previews.read(key, _current_user_id())
        if not data:
            abort(404)
        response = send_file(io.BytesIO(data), mimetype="image/jpeg")
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.route("/review")
    def review():
        extraction = session.get("bill_review")
        if not extraction:
            flash("Upload a bill before reviewing extracted fields.", "info")
            return redirect(url_for("upload"))
        bill = extraction["bill"]
        review_fields = (
            "billing_month", "reading_date", "due_date", "billing_start", "billing_end",
            "billing_days", "previous_reading", "current_reading", "reported_units",
            "payable_amount", "tariff_label", "provider_format",
        )
        review_values = {field: bill.get(field) for field in review_fields}
        submitted_values = session.get("bill_review_values", {})
        review_values.update({
            field: submitted_values[field]
            for field in review_fields
            if field in submitted_values
        })
        evidence = extraction["extraction_metadata"].get("field_evidence", {})
        field_classification = classify_review_fields(bill, evidence)
        review_field_rows = field_classification["fields"]
        review_fields_by_name = {row["field"]: row for row in review_field_rows}
        return render_template(
            "review.html",
            extraction=extraction,
            bill=bill,
            review_values=review_values,
            register_values={k: submitted_values.get("solar_"+k, v) for k,v in extraction.get("extraction_metadata", {}).get("registers", {}).items()},
            charge_labels=CHARGES,
            charge_values={k: submitted_values.get("charge_" + k, bill.get("charges", {}).get(k, "")) for k in CHARGES},
            review_field_rows=review_field_rows,
            review_fields_by_name=review_fields_by_name,
            field_counts=field_classification["counts"],
        )

    @app.route("/confirm", methods=["POST"])
    def confirm_bill():
        extraction = session.get("bill_review")
        if not extraction:
            flash("Your review session expired. Upload the bill again.", "warning")
            return redirect(url_for("upload"))
        if request.form.get("preview_key", session.get("preview_key")) == session.get("preview_key"):
            session["bill_review_values"] = request.form.to_dict(flat=True)
        if request.form.get("confirm_review") != "yes":
            flash("Review the extracted values and confirm before saving.", "danger")
            return redirect(url_for("review"))

        if request.form.get("preview_key", session.get("preview_key")) != session.get("preview_key"):
            flash("This bill has been replaced. Review the most recent upload.", "warning")
            return redirect(url_for("review"))
        bill = dict(extraction["bill"])
        registers = {}
        for key in extraction.get("extraction_metadata", {}).get("registers", {}):
            raw = request.form.get("solar_" + key, "").strip()
            if raw:
                if not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,3})?", raw):
                    flash("Check the grid register values in kWh.", "danger")
                    return redirect(url_for("review"))
                registers[key] = float(raw)
        if registers:
            bill["registers"] = registers
        if "offpeak" in extraction.get("extraction_metadata", {}).get("registers", {}):
            bill["reading_register"] = "Off-peak import"
        for field in ("previous_reading", "current_reading", "reported_units", "payable_amount", "billing_days"):
            value = request.form.get(field, "").strip()
            if not value:
                bill[field] = None
                continue
            try:
                number = float(value.replace(",", ""))
                if not math.isfinite(number) or number < 0 or (field == "billing_days" and (not number.is_integer() or number == 0)):
                    raise ValueError
                bill[field] = int(number) if field == "billing_days" else number
            except ValueError:
                flash(f"Enter a valid non-negative value for {field.replace('_', ' ')}; billing days must be a positive whole number.", "danger")
                return redirect(url_for("review"))

        previous, current = bill["previous_reading"], bill["current_reading"]
        if previous is not None and current is not None and current >= previous:
            delta = round(current - previous, 6)
            if bill.get("reading_register"):
                if "offpeak" in registers and abs(registers["offpeak"] - delta) > 0.0005:
                    flash("Off-peak import differs from the meter change. Check both readings and the register.", "danger")
                    return redirect(url_for("review"))
                if request.form.get("unit_mode") == "auto":
                    bill["registers"] = dict(registers, offpeak=delta)
                    bill["offpeak_meter_delta"] = delta
            elif (not registers and "net_metering" not in (bill.get("provider_format") or "")
                  and extraction["bill"].get("reported_units") is None
                  and request.form.get("unit_mode") == "auto"):
                bill["reported_units"] = delta
                bill["units_source"] = "meter_difference"

        for field in ("billing_start", "billing_end"):
            value = request.form.get(field, "").strip()
            if value:
                try:
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                        raise ValueError
                    bill[field] = date.fromisoformat(value).isoformat()
                except ValueError:
                    flash(f"{field.replace('_', ' ').capitalize()} must use YYYY-MM-DD format.", "danger")
                    return redirect(url_for("review"))
            else:
                bill[field] = None
        if bill["billing_start"] and bill["billing_end"] and bill["billing_end"] < bill["billing_start"]:
            flash("Billing end date cannot be before billing start date.", "danger")
            return redirect(url_for("review"))

        billing_month = request.form.get("billing_month", "").strip()
        if billing_month:
            try:
                if not re.fullmatch(r"\d{4}-\d{2}", billing_month):
                    raise ValueError
                bill["billing_month"] = datetime.strptime(billing_month, "%Y-%m").strftime("%Y-%m")
            except ValueError:
                flash("Billing month must use YYYY-MM format.", "danger")
                return redirect(url_for("review"))
        else:
            bill["billing_month"] = None

        for field in ("reading_date", "due_date"):
            value = request.form.get(field, "").strip()
            if value:
                try:
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                        raise ValueError
                    bill[field] = date.fromisoformat(value).isoformat()
                except ValueError:
                    flash(f"{field.replace('_', ' ').capitalize()} must use YYYY-MM-DD format.", "danger")
                    return redirect(url_for("review"))
            else:
                bill[field] = None
        if bill["reading_date"] and bill["due_date"] and bill["due_date"] < bill["reading_date"]:
            flash("Due date cannot be before the reading date.", "danger")
            return redirect(url_for("review"))

        if bill["billing_days"] is None and bill["billing_start"] and bill["billing_end"]:
            start = date.fromisoformat(bill["billing_start"])
            end = date.fromisoformat(bill["billing_end"])
            bill["billing_days"] = (end - start).days + 1
        bill["provider_format"] = request.form.get("provider_format", bill.get("provider_format") or "unselected_demo_format").strip() or "unselected_demo_format"
        bill["tariff_label"] = request.form.get("tariff_label", "").strip() or None
        try:
            if bill.pop("printed_history", None):
                rows = reviewed_history(extraction["bill"], request.form, billing_month)
                if rows:
                    bill["printed_history"] = rows
            bill["charges"] = submitted_charges(request.form)
        except ValueError as error:
            flash(str(error), "danger")
            return redirect(url_for("review"))
        bill.pop("charge_conflicts", None)
        bill["verified"] = True
        database = _database()
        cursor = database.execute(
            "INSERT INTO verified_bills (provider_format, billing_month, reading_date, due_date, billing_start, billing_end, billing_days, previous_reading, current_reading, reported_units, payable_amount, tariff_label, verified, payload, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (bill["provider_format"], bill["billing_month"], bill["reading_date"], bill["due_date"], bill["billing_start"], bill["billing_end"], bill["billing_days"], bill["previous_reading"], bill["current_reading"], bill["reported_units"], bill["payable_amount"], bill["tariff_label"], json.dumps(bill), _current_user_id()),
        )
        database.commit()
        previews.discard(session.pop("preview_key", None))
        session.pop("bill_review", None)
        session.pop("bill_review_values", None)
        flash("Bill saved as verified after your confirmation.", "success")
        return redirect(url_for("bill_analysis", bill_id=cursor.lastrowid))

    @app.route("/analysis/<int:bill_id>")
    def bill_analysis(bill_id):
        bills = _bills()
        bill = next((item for item in bills if item["id"] == bill_id), None)
        if bill is None:
            flash("That verified bill was not found.", "warning")
            return redirect(url_for("history"))
        previous = [item for item in bills if item["id"] != bill_id and (not bill.get("billing_end") or (item.get("billing_end") or "") < bill["billing_end"])]
        analysis = analyze_bill(bill, previous)
        return render_template("analysis.html", bill=bill, analysis=analysis, charges=breakdown(bill))

    @app.route("/analysis/<int:bill_id>/report.pdf")
    def bill_report(bill_id):
        bills = _bills()
        bill = next((item for item in bills if item["id"] == bill_id), None)
        if bill is None:
            flash("That verified bill was not found.", "warning")
            return redirect(url_for("history"))
        previous = [
            item for item in bills
            if item["id"] != bill_id
            and (not bill.get("billing_end") or (item.get("billing_end") or "") < bill["billing_end"])
        ]
        analysis = analyze_bill(bill, previous)
        lines = [
            "BijliSamajh - Verified Bill Report",
            f"Bill record: #{bill['id']}",
            f"Billing month: {_report_value(bill.get('billing_month'))}",
            f"Reading date: {_report_value(bill.get('reading_date'))}",
            f"Due date: {_report_value(bill.get('due_date'))}",
            f"Billing period: {bill.get('billing_start') or 'Not recorded'} to {bill.get('billing_end') or 'Not recorded'}",
            f"Provider format: {bill.get('provider_format') or 'Not recorded'}",
            *([f"Meter register: {bill['reading_register']}"] if bill.get("reading_register") else []),
            f"Previous reading: {_report_value(bill.get('previous_reading'))}",
            f"Current reading: {_report_value(bill.get('current_reading'))}",
            f"Units consumed: {_report_value(bill.get('reported_units'))}",
            f"Billing days: {_report_value(bill.get('billing_days'))}",
            f"Payable amount (Rs.): {_report_value(bill.get('payable_amount'))}",
            f"Units per day: {_report_value(analysis['units_per_day'])}",
            f"Unit change vs previous bill (%): {_report_value(analysis['unit_change_percent'])}",
            f"Change vs previous bill (amount, Rs.): {_report_value(analysis['amount_change'])}",
            "",
            "Rule-based review notes:",
        ]
        if analysis["warnings"]:
            lines.extend(
                f"- {item['code']}: {item['message']}" for item in analysis["warnings"]
            )
        else:
            lines.append("- No rule-based warnings were triggered.")
        if bill.get("charges"):
            summary = breakdown(bill)
            lines.extend(["", "Charge breakdown (Rs.)"])
            lines.extend(f"{label}: {amount}" for label, amount, _, _ in summary["items_list"])
            lines.append("Itemized subtotal: " + summary["total"])
            if summary["difference"] is not None:
                lines.append(f"Payable minus itemized subtotal: {summary['difference']}")
        lines.extend(("", "This report summarizes user-confirmed values. It is not an official utility bill or verdict."))

        document = pymupdf.open()
        page = document.new_page()
        y = 52
        for line in lines:
            if y > 780:
                page = document.new_page()
                y = 52
            page.insert_text((50, y), line[:120], fontsize=11, fontname="helv")
            y += 18
        output = io.BytesIO(document.tobytes())
        document.close()
        output.seek(0)
        return send_file(
            output,
            mimetype="application/pdf",
            as_attachment=True,
            download_name=f"bijlisamajh-bill-{bill_id}.pdf",
        )

    @app.route("/history")
    def history():
        bills = compare_bills(_bills())
        start_period = request.args.get("start_period", "").strip()
        end_period = request.args.get("end_period", "").strip()
        for field, value in (("start", start_period), ("end", end_period)):
            if value:
                try:
                    date.fromisoformat(value)
                except ValueError:
                    flash(f"Billing period {field} must use YYYY-MM-DD format.", "danger")
                    return redirect(url_for("history"))
        filtered_bills = [
            bill for bill in bills
            if (not start_period or (bill.get("billing_end") or "") >= start_period)
            and (not end_period or (bill.get("billing_start") or "") <= end_period)
        ]
        comparison = _compare_selected_bills(
            filtered_bills,
            request.args.get("first_bill", ""),
            request.args.get("second_bill", ""),
        )
        return render_template(
            "history.html",
            bills=filtered_bills,
            comparison=comparison,
            start_period=start_period,
            end_period=end_period,
            first_bill=request.args.get("first_bill", ""),
            second_bill=request.args.get("second_bill", ""),
        )

    @app.route("/tracker", methods=["GET", "POST"])
    def tracker():
        database = _database()
        if request.method == "POST":
            timestamp = request.form.get("timestamp", "").strip()
            reading_value = request.form.get("cumulative_reading", "").strip()
            target_value = request.form.get("target_units", "").strip()
            cycle_end = request.form.get("cycle_end_date", "").strip() or None
            try:
                reading_date = date.fromisoformat(timestamp)
                reading = float(reading_value)
                if not math.isfinite(reading) or reading < 0:
                    raise ValueError
            except (TypeError, ValueError):
                flash("Enter a valid date and a non-negative cumulative meter reading.", "danger")
                return redirect(url_for("tracker"))
            target = None
            if target_value:
                try:
                    target = float(target_value)
                    if not math.isfinite(target) or target < 0:
                        raise ValueError
                except ValueError:
                    flash("Target units must be a non-negative number.", "danger")
                    return redirect(url_for("tracker"))
            if cycle_end:
                try:
                    date.fromisoformat(cycle_end)
                except ValueError:
                    flash("Cycle end date must use YYYY-MM-DD format.", "danger")
                    return redirect(url_for("tracker"))
            owner_id = _current_user_id()
            reading_date_text = reading_date.isoformat()
            already_exists = database.execute(
                "SELECT 1 FROM meter_readings WHERE user_id IS ? AND timestamp = ?",
                (owner_id, reading_date_text),
            ).fetchone()
            if already_exists:
                flash("A meter reading already exists for that date. Choose a unique date.", "danger")
                return redirect(url_for("tracker"))
            current_readings = _readings()
            earlier = [
                item for item in current_readings
                if item["timestamp"] < reading_date_text
            ]
            later = [
                item for item in current_readings
                if item["timestamp"] > reading_date_text
            ]
            if earlier and reading < earlier[-1]["cumulative_reading"]:
                flash("The reading cannot be lower than the previous dated cumulative reading.", "danger")
                return redirect(url_for("tracker"))
            if later and reading > later[0]["cumulative_reading"]:
                flash("The reading cannot exceed a later dated cumulative reading.", "danger")
                return redirect(url_for("tracker"))
            try:
                database.execute(
                    "INSERT INTO meter_readings (timestamp, cumulative_reading, user_id) VALUES (?, ?, ?)",
                    (reading_date_text, reading, owner_id),
                )
            except sqlite3.IntegrityError:
                flash("A meter reading already exists for that date. Edit the existing value outside the prototype or choose a unique date.", "danger")
                return redirect(url_for("tracker"))
            _save_setting("target_units", "" if target is None else str(target))
            _save_setting("cycle_end_date", cycle_end or "")
            database.commit()
            flash("Meter reading and target settings saved.", "success")
            return redirect(url_for("tracker"))

        readings = _readings()
        settings = _settings()
        result = analyze_meter_readings(readings, _float_or_none(settings.get("target_units")), settings.get("cycle_end_date")) if readings else None
        return render_template("tracker.html", readings=readings, result=result, settings=settings)

    @app.route("/ml-results")
    def ml_results():
        summary_path = os.path.join(app.config["ML_RESULTS_FOLDER"], "summary.json")
        summary = None
        dataset_directory = os.path.join(BASE_DIR, "data", "rewdp_sample")
        dataset_files = sorted(
            filename for filename in os.listdir(dataset_directory)
            if filename.lower().endswith(".csv")
        ) if os.path.isdir(dataset_directory) else []
        if os.path.isfile(summary_path):
            try:
                with open(summary_path, encoding="utf-8") as summary_file:
                    summary = json.load(summary_file)
            except (OSError, json.JSONDecodeError):
                flash("The saved ML summary could not be read as valid JSON.", "warning")
        plot_exists = os.path.isfile(os.path.join(app.config["ML_RESULTS_FOLDER"], "anomaly_plot.png"))
        return render_template(
            "ml_results.html", panel=load_panel(app.config["ML_RESULTS_FOLDER"]),
            summary=summary,
            plot_exists=plot_exists,
            dataset_files=dataset_files,
        )

    @app.route("/ml-results/<path:filename>")
    def ml_result_file(filename):
        if filename not in ("anomaly_plot.png", "anomaly_results.csv"):
            return "Not found", 404
        return send_from_directory(app.config["ML_RESULTS_FOLDER"], filename)

    @app.route("/consumption-forecast")
    def consumption_forecast():
        try:
            forecast_data = load_forecast_page_data()
        except ForecastServiceError as error:
            current_app.logger.error("Consumption forecast page unavailable: %s", error)
            return render_template(
                "consumption_forecast.html",
                forecast_data=None,
                forecast_error=str(error),
            ), 503
        return render_template(
            "consumption_forecast.html",
            forecast_data=forecast_data,
            forecast_error=None,
        )

    def chat_reply(data):
        question = data.get("question")
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1000:
            raise ValueError("Enter a question between 1 and 1000 characters.")
        lang = data.get("language", "auto")
        if lang not in ("auto", "ur", "roman", "en"):
            raise ValueError("Invalid language.")
        raw = data.get("bill_id")
        if raw not in (None, "") and not re.fullmatch(r"[1-9][0-9]{0,17}", str(raw)):
            raise ValueError("Invalid bill.")
        selected = int(raw) if raw else None
        enabled = app.config.get("LOCAL_LLM", not app.testing)
        if not enabled and not selected and "language" not in data and bijli_llm.language(question, "auto") == "en":
            return answer_question(question, _assistant_context()), assistant_status(), None
        records = _bills()
        if selected is not None and not any(b["id"] == selected for b in records):
            raise ValueError("Choose a verified bill from your account.")
        if bijli_llm.language(question, lang) == "en" and re.search(
            r"\b(ocr|extraction|tracker|allowance|alerts?|warnings?|ml experiment|review screen)\b", question, re.I
        ):
            context = _assistant_context()
            if selected:
                context["alerts"] = [
                    item for item in _current_user_alerts()
                    if item.get("bill_id") in (None, selected)
                ]
                context["latest_bill"] = next(b for b in records if b["id"] == selected)
            status = dict(assistant_status(), label="Local checks / Rules")
            return answer_question(question, context).replace("latest verified bill", "selected verified bill"), status, selected
        answer, used, source = bijli_llm.explain(question.strip(), records, selected, lang, enabled)
        status = {"available": True, "provider": "qwen_local" if used else "local_rule_based",
                  "label": "Qwen 2.5 / Local AI" if used else "Local summary / Rules",
                  "llm_connected": used}
        return answer, status, source

    @app.route("/assistant", methods=["GET", "POST"])
    def assistant():
        question = request.form.get("question", "")
        answer = source = None
        status = assistant_status()
        if request.method == "POST":
            try:
                answer, status, source = chat_reply(request.form)
            except ValueError as error:
                flash(str(error), "danger")
        records = sorted(_bills(), key=lambda b: (month(b), b["id"]), reverse=True)
        return render_template("assistant.html", question=question, answer=answer,
                               records=records, month=month, source=source, status=status)

    @app.route("/api/assistant/chat", methods=["POST"])
    def assistant_chat():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Send a JSON object containing a question."}), 400
        try:
            answer, status, source = chat_reply(payload)
        except ValueError as error:
            return jsonify({"error": str(error)}), 400
        return jsonify({"answer": answer, "bill_id": source,
                        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        "status": status})

    return app


def _schema_ready(database):
    objects = set(database.execute("SELECT type, name FROM sqlite_master"))
    tables = {"users", "verified_bills", "meter_readings", "app_settings", "user_settings"}
    if not all(("table", name) in objects for name in tables):
        return False
    bills = {row[1] for row in database.execute("PRAGMA table_info(verified_bills)")}
    readings = {row[1] for row in database.execute("PRAGMA table_info(meter_readings)")}
    return ({"user_id", "billing_month", "reading_date", "due_date"} <= bills
            and "user_id" in readings
            and ("index", "idx_verified_bills_user_period") in objects)


def initialize_database(path):
    from contextlib import closing

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with closing(sqlite3.connect(path, timeout=15)) as database, database:
        database.execute("PRAGMA foreign_keys = ON")
        if _schema_ready(database):
            return
        database.execute("BEGIN IMMEDIATE")
        database.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL CHECK(length(full_name) BETWEEN 1 AND 100),
            email TEXT NOT NULL COLLATE NOCASE UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        database.execute("""CREATE TABLE IF NOT EXISTS verified_bills (
            id INTEGER PRIMARY KEY AUTOINCREMENT, provider_format TEXT NOT NULL,
            billing_month TEXT, reading_date TEXT, due_date TEXT,
            billing_start TEXT, billing_end TEXT, billing_days INTEGER,
            previous_reading REAL, current_reading REAL, reported_units REAL,
            payable_amount REAL, tariff_label TEXT, verified INTEGER NOT NULL,
            payload TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            user_id INTEGER REFERENCES users(id)
        )""")
        bill_columns = {row[1] for row in database.execute("PRAGMA table_info(verified_bills)")}
        if "user_id" not in bill_columns:
            database.execute("ALTER TABLE verified_bills ADD COLUMN user_id INTEGER REFERENCES users(id)")
        for column in ("billing_month", "reading_date", "due_date"):
            if column not in bill_columns:
                database.execute(f"ALTER TABLE verified_bills ADD COLUMN {column} TEXT")
        database.execute(
            "CREATE INDEX IF NOT EXISTS idx_verified_bills_user_period "
            "ON verified_bills(user_id, billing_end)"
        )

        tables = {
            row[0] for row in database.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        if "meter_readings" in tables:
            reading_columns = {
                row[1] for row in database.execute("PRAGMA table_info(meter_readings)")
            }
            if "user_id" not in reading_columns:
                database.execute("ALTER TABLE meter_readings RENAME TO meter_readings_legacy")
                _create_meter_readings_table(database)
                database.execute(
                    "INSERT INTO meter_readings (id, timestamp, cumulative_reading, created_at) "
                    "SELECT id, timestamp, cumulative_reading, created_at FROM meter_readings_legacy"
                )
                database.execute("DROP TABLE meter_readings_legacy")
        else:
            _create_meter_readings_table(database)

        database.execute("CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        database.execute("""CREATE TABLE IF NOT EXISTS user_settings (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            key TEXT NOT NULL,
            value TEXT NOT NULL,
            PRIMARY KEY (user_id, key)
        )""")


def _create_meter_readings_table(database):
    database.execute("""CREATE TABLE meter_readings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT NOT NULL,
        cumulative_reading REAL NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        user_id INTEGER REFERENCES users(id),
        UNIQUE (user_id, timestamp)
    )""")


def _database():
    if "database" not in g:
        database = sqlite3.connect(current_app_config_path(), timeout=10)
        database.row_factory = sqlite3.Row
        database.execute("PRAGMA foreign_keys = ON")
        g.database = database
    return g.database


def current_app_config_path():
    from flask import current_app
    return current_app.config["DATABASE_PATH"]


def _bills():
    user_id = _current_user_id()
    if user_id is None:
        rows = _database().execute(
            "SELECT * FROM verified_bills WHERE user_id IS NULL AND verified = 1 "
            "ORDER BY COALESCE(billing_end, created_at), id"
        )
    else:
        rows = _database().execute(
            "SELECT * FROM verified_bills WHERE user_id = ? AND verified = 1 "
            "ORDER BY COALESCE(billing_end, created_at), id",
            (user_id,),
        )
    return [dict(row) | json.loads(row["payload"]) for row in rows]


def _readings():
    user_id = _current_user_id()
    if user_id is None:
        rows = _database().execute(
            "SELECT timestamp, cumulative_reading FROM meter_readings "
            "WHERE user_id IS NULL ORDER BY timestamp"
        )
    else:
        rows = _database().execute(
            "SELECT timestamp, cumulative_reading FROM meter_readings "
            "WHERE user_id = ? ORDER BY timestamp",
            (user_id,),
        )
    return [dict(row) for row in rows]


def _settings():
    user_id = _current_user_id()
    if user_id is None:
        rows = _database().execute("SELECT key, value FROM app_settings")
    else:
        rows = _database().execute(
            "SELECT key, value FROM user_settings WHERE user_id = ?", (user_id,)
        )
    return {row["key"]: row["value"] for row in rows}


def _save_setting(key, value, database=None):
    database = database or _database()
    value = "" if value is None else str(value)
    user_id = _current_user_id()
    if user_id is None:
        database.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
    else:
        database.execute(
            "INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id, key) DO UPDATE SET value=excluded.value",
            (user_id, key, value),
        )


def _current_user_id():
    current_user = getattr(g, "current_user", None)
    return current_user["id"] if current_user else None


def _claim_legacy_records(database, user_id):
    database.execute(
        "UPDATE verified_bills SET user_id = ? WHERE user_id IS NULL", (user_id,)
    )
    database.execute(
        "UPDATE meter_readings SET user_id = ? WHERE user_id IS NULL", (user_id,)
    )
    legacy_settings = database.execute("SELECT key, value FROM app_settings").fetchall()
    database.executemany(
        "INSERT OR IGNORE INTO user_settings (user_id, key, value) VALUES (?, ?, ?)",
        [(user_id, row[0], row[1]) for row in legacy_settings],
    )
    database.executemany(
        "INSERT OR IGNORE INTO user_settings (user_id, key, value) VALUES (?, ?, ?)",
        [
            (user_id, "notify_bill_alerts", "1"),
            (user_id, "notify_meter_alerts", "1"),
            (user_id, "notify_missing_fields", "1"),
        ],
    )


def _valid_email(value):
    return len(value) <= 254 and bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]{2,}", value))


def _filter_alerts(items, settings):
    filtered = []
    for item in items:
        if item.get("source") == "Meter tracker":
            enabled = settings.get("notify_meter_alerts", "1") == "1"
        elif item.get("code") == "MISSING_FIELD":
            enabled = settings.get("notify_missing_fields", "1") == "1"
        else:
            enabled = settings.get("notify_bill_alerts", "1") == "1"
        if enabled:
            filtered.append(item)
    return filtered


def _current_user_alerts(bills=None, readings=None, settings=None):
    bills = compare_bills(_bills()) if bills is None else bills
    readings = _readings() if readings is None else readings
    settings = _settings() if settings is None else settings
    items = []
    for index, bill in enumerate(bills):
        result = analyze_bill(bill, bills[:index])
        items.extend({
            **item,
            "bill_id": bill["id"],
            "source": f"Bill ending {bill.get('billing_end') or 'date unavailable'}",
        } for item in result["warnings"])

    if readings:
        result = analyze_meter_readings(
            readings,
            _float_or_none(settings.get("target_units")),
            settings.get("cycle_end_date"),
        )
        items.extend(
            {**item, "bill_id": None, "source": "Meter tracker"}
            for item in result["warnings"]
        )

    unique = []
    seen = set()
    for item in _filter_alerts(items, settings):
        fingerprint = json.dumps(
            [item.get("code"), item.get("bill_id"), item.get("source"), item.get("evidence")],
            sort_keys=True,
            default=str,
        )
        if fingerprint not in seen:
            seen.add(fingerprint)
            unique.append(item)
    return unique


def _assistant_context():
    bills = compare_bills(_bills())
    readings = _readings()
    settings = _settings()
    summary = None
    summary_path = os.path.join(current_app.config["ML_RESULTS_FOLDER"], "summary.json")
    if os.path.isfile(summary_path):
        try:
            with open(summary_path, encoding="utf-8") as summary_file:
                summary = json.load(summary_file)
        except (OSError, json.JSONDecodeError):
            current_app.logger.warning("Saved ML summary is unavailable or invalid; omitting it from assistant context.")
    return build_user_context(
        bills,
        readings,
        settings,
        _current_user_alerts(bills, readings, settings),
        summary,
    )


def _compare_selected_bills(bills, first_id, second_id):
    if not first_id or not second_id:
        return None
    try:
        first_id, second_id = int(first_id), int(second_id)
    except (TypeError, ValueError):
        return None
    first = next((bill for bill in bills if bill["id"] == first_id), None)
    second = next((bill for bill in bills if bill["id"] == second_id), None)
    if first is None or second is None or first_id == second_id:
        return None

    def difference(field):
        left, right = first.get(field), second.get(field)
        return round(right - left, 2) if left is not None and right is not None else None

    first_daily = first.get("units_per_day")
    second_daily = second.get("units_per_day")
    return {
        "first": first,
        "second": second,
        "unit_change": difference("reported_units"),
        "units_per_day_change": (
            round(second_daily - first_daily, 2)
            if first_daily is not None and second_daily is not None else None
        ),
        "amount_change": difference("payable_amount"),
        "billing_days_change": difference("billing_days"),
    }


def _report_value(value):
    return "Not recorded" if value is None else str(value)


def _float_or_none(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=app.config["DEBUG"])
