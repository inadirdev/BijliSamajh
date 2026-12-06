from app import create_app


def create_auth_app(tmp_path):
    return create_app({
        "TESTING": True,
        "SECRET_KEY": "test-consumption-forecast-secret",
        "AUTH_ENABLED": True,
        "CSRF_ENABLED": False,
        "DATABASE_PATH": str(tmp_path / "instance" / "forecast.db"),
        "UPLOAD_FOLDER": str(tmp_path / "uploads"),
        "ML_RESULTS_FOLDER": str(tmp_path / "reports" / "ml_results"),
    })


def authorize(client):
    registration = client.post("/register", data={
        "full_name": "Forecast Test",
        "email": "forecast@example.test",
        "password": "correct-horse-42",
        "password_confirmation": "correct-horse-42",
    })
    assert registration.status_code == 302
    login = client.post("/login", data={
        "email": "forecast@example.test",
        "password": "correct-horse-42",
    })
    assert login.status_code == 302


def test_forecast_route_requires_authentication_and_renders_for_authorized_user(tmp_path):
    app = create_auth_app(tmp_path)
    client = app.test_client()

    denied = client.get("/consumption-forecast")
    assert denied.status_code == 302
    assert "/login" in denied.location

    authorize(client)
    page = client.get("/consumption-forecast")
    assert page.status_code == 200
    assert b"AI Consumption Forecast" in page.data
    assert b"Random Forest Regressor" in page.data
    assert b"REWD-P Lahore House 1" in page.data
    assert b"0.087060" in page.data
    assert b"forecast-chart" in page.data
    assert b"not a live forecast" in page.data
    assert b"AI consumption forecast" in page.data


def test_existing_ml_results_route_remains_available(tmp_path):
    app = create_auth_app(tmp_path)
    client = app.test_client()
    authorize(client)

    response = client.get("/ml-results")

    assert response.status_code == 200
    assert b"ML Experiment" in response.data
