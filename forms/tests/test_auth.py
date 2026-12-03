import httpx
import pytest
from fastapi.testclient import TestClient

import settings
from main import app

USERS = {
    "admin-token": {"authenticated": True, "name": "Admin", "roles": ["kramerius_admin"]},
    "user-token": {"authenticated": True, "name": "Reader", "roles": []},
}


@pytest.fixture()
def kramerius(monkeypatch):
    calls = []

    async def fetch(self, url, headers=None, **_):
        calls.append(url)
        token = headers["Authorization"].removeprefix("Bearer ")
        request = httpx.Request("GET", url)
        if token == "broken":
            raise httpx.ConnectError("down", request=request)
        if token in USERS:
            return httpx.Response(200, json=USERS[token], request=request)
        return httpx.Response(401, json={"authenticated": False}, request=request)

    monkeypatch.setattr(settings, "KRAMERIUS_API_URL", "http://kramerius.test")
    monkeypatch.setattr(httpx.AsyncClient, "get", fetch)
    return calls


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def get(client, token=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return client.get("/admin/submissions", headers=headers)


def test_admin_role_is_required(client, kramerius):
    assert get(client).status_code == 401
    assert get(client, "wrong").status_code == 401
    assert get(client, "user-token").status_code == 403
    assert get(client, "admin-token").status_code == 200


def test_login_check_is_cached(client, kramerius):
    get(client, "admin-token")
    get(client, "admin-token")
    assert len(kramerius) == 1


def test_unreachable_kramerius_is_503_and_not_cached(client, kramerius):
    assert get(client, "broken").status_code == 503
    assert get(client, "broken").status_code == 503
    assert len(kramerius) == 2


def test_admin_api_is_off_without_kramerius(client, monkeypatch):
    monkeypatch.setattr(settings, "KRAMERIUS_API_URL", "")
    assert get(client, "admin-token").status_code == 503
    assert client.get("/content").status_code == 200


