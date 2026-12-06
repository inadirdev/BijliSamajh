import json
import sqlite3

from app import create_app


def register_and_login(client, full_name, email):
    response = client.post("/register", data={
        "full_name": full_name,
        "email": email,
        "password": "valid-test-password",
        "password_confirmation": "valid-test-password",
    })
    assert response.status_code == 302
    response = client.post("/login", data={
        "email": email,
        "password": "valid-test-password",
    })
    assert response.status_code == 302


def test_monitor_requires_allowlisted_account_and_limits_records_to_owner(tmp_path):
    database_path = tmp_path / "instance" / "monitor.db"
    app = create_app({
        "TESTING": True,
        "SECRET_KEY": "monitor-test-secret",
        "AUTH_ENABLED": True,
        "CSRF_ENABLED": False,
        "DATABASE_PATH": str(database_path),
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        "ML_RESULTS_FOLDER": str(tmp_path / "reports" / "ml_results"),
        "DATABASE_MONITOR_ADMINS": ("developer@example.test",),
    })
    developer = app.test_client()
    customer = app.test_client()
    register_and_login(developer, "Developer Account", "developer@example.test")
    register_and_login(customer, "Other Customer", "customer@example.test")

    with sqlite3.connect(database_path) as database:
        customer_id = database.execute(
            "SELECT id FROM users WHERE email = ?", ("customer@example.test",)
        ).fetchone()[0]
        database.execute(
            "INSERT INTO verified_bills "
            "(provider_format, verified, payload, payable_amount, user_id) "
            "VALUES (?, 1, ?, ?, ?)",
            ("synthetic", json.dumps({"verified": True}), 7654.32, customer_id),
        )
        database.execute(
            "INSERT INTO app_settings (key, value) VALUES (?, ?)",
            ("private_test_setting", "DO_NOT_LEAK_SETTING"),
        )

    assert customer.get("/database-monitor").status_code == 403
    response = developer.get("/database-monitor?table=verified_bills")
    assert response.status_code == 200
    assert b"SQLite" in response.data
    assert b"Connected" in response.data
    assert b"1" in response.data
    assert b"7654.32" not in response.data
    assert b"customer@example.test" not in response.data
    assert b"Other Customer" not in response.data

    settings = developer.get("/database-monitor?table=app_settings")
    assert settings.status_code == 200
    assert b"private_test_setting" in settings.data
    assert b"DO_NOT_LEAK_SETTING" not in settings.data

    users = developer.get("/database-monitor?table=users")
    assert b"developer@example.test" not in users.data
    assert b"customer@example.test" not in users.data
    assert developer.get("/database-monitor?table=users%22%20OR%201%3D1").status_code == 400
