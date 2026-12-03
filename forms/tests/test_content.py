import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.auth import require_admin_token
from main import app

VALID = {
    "strings": {"cs": {"home.title": "Jak vám můžeme pomoci?"}, "en": {}},
    "blocks": {"cs": {"dnnt.md#n": "**Nový text**"}, "en": {}},
    "topics": [
        {"key": "pristup", "icon": "lock", "to": "/pristup-k-dokumentu", "hidden": False},
        {"key": "katalog", "icon": "external", "to": "https://www.mzk.cz/", "hidden": False},
    ],
}


@pytest.fixture()
def client():
    app.dependency_overrides[require_admin_token] = lambda: "Kurátor Test"
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def publish(client, data, base):
    return client.post("/admin/content", json={"base_version": base, "data": data})


def test_empty_content_before_first_publish(client):
    body = client.get("/content").json()
    assert body["version"] == 0
    assert body["data"]["topics"] is None
    assert body["data"]["strings"] == {"cs": {}, "en": {}}


def test_publish_then_public_read(client):
    response = publish(client, VALID, 0)
    assert response.status_code == 200
    assert response.json()["version"] == 1
    body = client.get("/content").json()
    assert body["version"] == 1
    assert body["data"]["strings"]["cs"]["home.title"] == "Jak vám můžeme pomoci?"
    assert body["data"]["topics"][1]["to"] == "https://www.mzk.cz/"


def test_stale_base_version_is_rejected(client):
    assert publish(client, VALID, 0).status_code == 200
    response = publish(client, VALID, 0)
    assert response.status_code == 409
    assert client.get("/content").json()["version"] == 1


def test_history_and_restore(client):
    publish(client, VALID, 0)
    publish(client, {"strings": {}, "blocks": {}, "topics": None}, 1)
    history = client.get("/admin/content/history").json()["versions"]
    assert [item["version"] for item in history] == [2, 1]
    assert history[0]["author"] == "Kurátor Test"
    assert history[1]["changes"] == 3

    old = client.get("/admin/content/versions/1").json()
    restored = publish(client, old["data"], 2)
    assert restored.status_code == 200
    assert client.get("/content").json()["data"]["blocks"]["cs"]["dnnt.md#n"] == "**Nový text**"
    assert client.get("/admin/content/versions/99").status_code == 404


@pytest.mark.parametrize(
    "data",
    [
        {"strings": {"de": {"a": "b"}}},
        {"strings": {"cs": {"bad key!": "x"}}},
        {"strings": {"cs": {"home.title": 5}}},
        {"strings": {"cs": {"home.title": "x" * 2001}}},
        {"blocks": {"cs": {"dnnt.md": "missing section"}}},
        {"topics": [{"key": "a", "icon": "lock", "to": "javascript:alert(1)"}]},
        {"topics": [{"key": "a", "icon": "lock", "to": "http://insecure.example"}]},
        {"topics": [{"key": "a", "icon": "lock", "to": "//evil.example"}]},
        {"topics": [{"key": "a", "icon": "lock", "to": "/admin"}]},
        {"topics": [{"key": "a", "icon": "lock", "to": "/x"}, {"key": "a", "icon": "lock", "to": "/y"}]},
        {"other": 1},
    ],
)
def test_invalid_content_is_rejected(client, data):
    assert publish(client, data, 0).status_code == 400
    assert client.get("/content").json()["version"] == 0


def test_admin_endpoints_require_admin():
    def deny():
        raise HTTPException(status_code=401, detail="Unauthorized")

    app.dependency_overrides[require_admin_token] = deny
    try:
        with TestClient(app) as test_client:
            assert publish(test_client, VALID, 0).status_code == 401
            assert test_client.get("/admin/content/history").status_code == 401
            assert test_client.get("/content").status_code == 200
    finally:
        app.dependency_overrides.clear()
