import json
import re
import sqlite3

from app import create_app


def create_auth_app(tmp_path, csrf=False, database_path=None):
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-auth-secret",
        "AUTH_ENABLED": True,
        "CSRF_ENABLED": csrf,
        "DATABASE_PATH": str(database_path or tmp_path / "instance" / "auth.db"),
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        "ML_RESULTS_FOLDER": str(tmp_path / "reports" / "ml_results"),
    })


def register(client, email="nadia@example.test", password="correct-horse-42", **extra):
    return client.post("/register", data={
        "full_name": "Nadia Test",
        "email": email,
        "password": password,
        "password_confirmation": password,
        **extra,
    })


def login(client, email="nadia@example.test", password="correct-horse-42", **extra):
    return client.post("/login", data={"email": email, "password": password, **extra})


def test_registration_login_logout_hash_and_validation(tmp_path):
    app = create_auth_app(tmp_path)
    client = app.test_client()

    assert client.get("/").status_code == 302
    assert "/login" in client.get("/").location
    assert register(client, email="not-an-email").status_code == 400
    assert client.post("/register", data={
        "full_name": "Nadia",
        "email": "nadia@example.test",
        "password": "long-enough-password",
        "password_confirmation": "different-password",
    }).status_code == 400
    assert register(client, password="short").status_code == 400

    assert register(client).status_code == 302
    assert register(client).status_code == 409
    with sqlite3.connect(app.config["DATABASE_PATH"]) as database:
        password_hash = database.execute(
            "SELECT password_hash FROM users WHERE email = ?",
            ("nadia@example.test",),
        ).fetchone()[0]
    assert password_hash != "correct-horse-42"

    assert login(client, password="wrong-password").status_code == 401
    assert login(client).status_code == 302
    assert client.get("/").status_code == 200
    assert client.post("/logout").status_code == 302
    assert client.get("/").status_code == 302


def test_existing_local_data_is_migrated_to_first_registered_account(tmp_path):
    database_path = tmp_path / "legacy.db"
    with sqlite3.connect(database_path) as database:
        database.execute("""CREATE TABLE verified_bills (
            id INTEGER PRIMARY KEY AUTOINCREMENT, provider_format TEXT NOT NULL,
            billing_start TEXT, billing_end TEXT, billing_days INTEGER,
            previous_reading REAL, current_reading REAL, reported_units REAL,
            payable_amount REAL, tariff_label TEXT, verified INTEGER NOT NULL,
            payload TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        database.execute("""CREATE TABLE meter_readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL UNIQUE,
            cumulative_reading REAL NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        database.execute("CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        database.execute(
            "INSERT INTO verified_bills (provider_format, verified, payload) VALUES (?, 1, ?)",
            ("synthetic_demo_format", '{"verified": true, "reported_units": 42}'),
        )
        database.execute(
            "INSERT INTO meter_readings (timestamp, cumulative_reading) VALUES (?, ?)",
            ("2026-12-01", 1000),
        )
        database.execute(
            "INSERT INTO app_settings (key, value) VALUES ('target_units', '200')"
        )

    app = create_auth_app(tmp_path, database_path=database_path)
    client = app.test_client()
    assert register(client, email="first@example.test").status_code == 302
    assert login(client, email="first@example.test").status_code == 302
    tracker_page = client.get("/tracker")
    assert b"200" in tracker_page.data
    with sqlite3.connect(database_path) as database:
        assert database.execute(
            "SELECT COUNT(*) FROM verified_bills WHERE user_id = 1"
        ).fetchone()[0] == 1
        migrated_bill = database.execute(
            "SELECT billing_month, reading_date, due_date, payload FROM verified_bills WHERE id = 1"
        ).fetchone()
        columns = {row[1] for row in database.execute("PRAGMA table_info(verified_bills)")}
        assert database.execute(
            "SELECT COUNT(*) FROM meter_readings WHERE user_id = 1"
        ).fetchone()[0] == 1
    assert {"billing_month", "reading_date", "due_date"}.issubset(columns)
    assert migrated_bill[:3] == (None, None, None)
    assert json.loads(migrated_bill[3])["reported_units"] == 42


def test_accounts_cannot_view_each_others_bill_or_meter_readings(tmp_path):
    app = create_auth_app(tmp_path)
    first = app.test_client()
    second = app.test_client()
    register(first, email="first@example.test")
    login(first, email="first@example.test")

    with first.session_transaction() as session:
        session["bill_review"] = {"bill": {
            "provider_format": "synthetic_demo_format",
            "billing_start": "2026-11-01",
            "billing_end": "2026-11-30",
            "billing_days": 30,
            "previous_reading": 100,
            "current_reading": 200,
            "reported_units": 100,
            "payable_amount": 3000,
            "tariff_label": None,
        }}
    response = first.post("/confirm", data={"confirm_review": "yes"})
    assert response.status_code == 302
    first.post("/tracker", data={
        "timestamp": "2026-12-01",
        "cumulative_reading": "1000",
        "target_units": "200",
    })

    register(second, email="second@example.test")
    login(second, email="second@example.test")
    assert b"No verified bills yet" in second.get("/history").data
    assert b"No readings have been saved" in second.get("/tracker").data
    private_bill = second.get("/analysis/1")
    assert private_bill.status_code == 302
    assert "/history" in private_bill.location

    second.post("/tracker", data={
        "timestamp": "2026-12-01",
        "cumulative_reading": "50",
        "target_units": "80",
    })
    assistant_reply = second.post(
        "/api/assistant/chat",
        json={"question": "How much electricity did I consume?"},
    )
    assert "no verified bill" in assistant_reply.json["answer"]
    with sqlite3.connect(app.config["DATABASE_PATH"]) as database:
        assert database.execute(
            "SELECT COUNT(DISTINCT user_id) FROM meter_readings WHERE timestamp = '2026-12-01'"
        ).fetchone()[0] == 2
    assert b"80" in second.get("/tracker").data
    assert b"200" not in second.get("/tracker").data


def test_csrf_token_is_required_for_state_changing_forms(tmp_path):
    client = create_auth_app(tmp_path, csrf=True).test_client()
    page = client.get("/register")
    token = re.search(rb'name="csrf_token" value="([^"]+)"', page.data).group(1).decode()

    assert register(client, csrf_token="invalid").status_code == 400
    response = register(client, email="csrf@example.test", csrf_token=token)
    assert response.status_code == 302


def test_account_preferences_and_password_change(tmp_path):
    client = create_auth_app(tmp_path).test_client()
    register(client)
    login(client)

    response = client.post("/account", data={
        "full_name": "Nadia Updated",
        "email": "nadia.updated@example.test",
        "target_units": "175",
        "cycle_end_date": "2026-12-31",
        "notify_meter_alerts": "1",
    })
    assert response.status_code == 302
    settings = client.get("/account")
    assert b"Nadia Updated" in settings.data
    assert b'value="175.0"' in settings.data
    assert b'name="notify_bill_alerts" type="checkbox" value="1"' in settings.data
    assert b'name="notify_meter_alerts" type="checkbox" value="1" checked' in settings.data

    wrong_password = client.post("/account/password", data={
        "current_password": "wrong-password",
        "new_password": "new-correct-password",
        "password_confirmation": "new-correct-password",
    }, follow_redirects=True)
    assert b"Current password is incorrect" in wrong_password.data
    changed = client.post("/account/password", data={
        "current_password": "correct-horse-42",
        "new_password": "new-correct-password",
        "password_confirmation": "new-correct-password",
    })
    assert changed.status_code == 302
    client.post("/logout")
    assert login(client, email="nadia.updated@example.test").status_code == 401
    assert login(client, email="nadia.updated@example.test", password="new-correct-password").status_code == 302


def test_chat_widget_and_api_require_an_authenticated_local_account(tmp_path):
    app = create_auth_app(tmp_path)
    client = app.test_client()
    assert client.post("/api/assistant/chat", json={"question": "hello"}).status_code == 302

    register(client)
    login(client)
    dashboard = client.get("/")
    assert b"assistantLauncher" in dashboard.data
    assert b"Bijli Dost AI" in dashboard.data
    response = client.post("/api/assistant/chat", json={"question": "How much did I use?"})
    assert response.status_code == 200
    assert "no verified bill" in response.json["answer"]
    assert response.json["status"]["llm_connected"] is False
    assert client.post("/api/assistant/chat", json={"question": "x" * 1001}).status_code == 400


def test_chat_api_requires_csrf_header_when_csrf_is_enabled(tmp_path):
    client = create_auth_app(tmp_path, csrf=True).test_client()
    registration_page = client.get("/register")
    token = re.search(rb'name="csrf_token" value="([^"]+)"', registration_page.data).group(1).decode()
    assert register(client, email="chat-csrf@example.test", csrf_token=token).status_code == 302
    login_page = client.get("/login")
    token = re.search(rb'name="csrf_token" value="([^"]+)"', login_page.data).group(1).decode()
    assert login(client, email="chat-csrf@example.test", csrf_token=token).status_code == 302

    with client.session_transaction() as session:
        token = session["_csrf_token"]
    assert client.post("/api/assistant/chat", json={"question": "hello"}).status_code == 400
    response = client.post(
        "/api/assistant/chat",
        json={"question": "hello"},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 200
