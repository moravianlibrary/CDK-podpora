import pytest
from fastapi.testclient import TestClient

import settings
from app.auth import require_admin_token
from main import app

FORM = "formular-pro-nahlaseni-obsahove-chyby"
VALID = {
    "formKey": FORM,
    "name": "Jana Nováková",
    "email": "jana@example.org",
    "documentUrl": "https://ceskadigitalniknihovna.cz/view/uuid:0a1b2c3d-0000-1111-2222-333344445555",
    "reason": "Chybí strana 12.",
}


@pytest.fixture()
def client():
    app.dependency_overrides[require_admin_token] = lambda: "Admin Test"
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health(client):
    assert client.get("/health").json() == {"ok": True}


def test_submit_stores_the_submission(client):
    response = client.post("/submit", json=VALID)
    assert response.status_code == 200
    submission_id = response.json()["submission_id"]

    assert client.get(f"/submission-status/{submission_id}").json() == {"exists": True}
    assert client.get("/submission-status/unknown").json() == {"exists": False}

    stored = client.get("/admin/submissions").json()["submissions"]
    assert len(stored) == 1
    assert stored[0]["form"] == FORM
    assert stored[0]["status"] == "neřešeno"
    assert stored[0]["data"] == {key: value for key, value in VALID.items() if key != "formKey"}


@pytest.mark.parametrize(
    "change",
    [
        {"formKey": "no-such-form"},
        {"email": "not-an-email"},
        {"documentUrl": "javascript:alert(1)"},
        {"reason": ""},
        {"extra": "field"},
        {"reason": "x" * 2001},
    ],
)
def test_invalid_submissions_are_rejected(client, change):
    response = client.post("/submit", json={**VALID, **change})
    assert response.status_code in (400, 422)
    assert client.get("/admin/submissions").json()["submissions"] == []


def test_resolving_a_submission(client):
    submission_id = client.post("/submit", json=VALID).json()["submission_id"]
    url = f"/admin/submissions/{submission_id}/status"

    assert client.post(url, json={"status": "vyřešeno"}).status_code == 400
    assert client.post(url, json={"status": "hotovo"}).status_code == 400

    response = client.post(
        url, json={"status": "vyřešeno", "resolver": "Admin", "resolution_method": "E-mailem"}
    )
    assert response.status_code == 200
    assert response.json()["resolved_at"]

    assert client.get("/admin/submissions", params={"status": "neřešeno"}).json()["submissions"] == []
    resolved = client.get("/admin/submissions", params={"status": "vyřešeno"}).json()["submissions"]
    assert resolved[0]["resolver"] == "Admin"

    assert client.post(
        "/admin/submissions/unknown/status",
        json={"status": "vyřešeno", "resolver": "Admin", "resolution_method": "x"},
    ).status_code == 404


def test_submit_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "SUBMIT_RATE_LIMIT_MAX_REQUESTS", 2)
    assert client.post("/submit", json=VALID).status_code == 200
    assert client.post("/submit", json=VALID).status_code == 200
    limited = client.post("/submit", json=VALID)
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1

    other = client.post("/submit", json=VALID, headers={"X-Forwarded-For": "203.0.113.9"})
    assert other.status_code == 200
