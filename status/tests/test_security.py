import ipaddress

import httpx
import pytest
from fastapi import HTTPException

import settings
from app import kramerius_auth
from app.security import client_ip, require_admin


class Req:
    def __init__(self, host="127.0.0.1", headers=None):
        self.headers = headers or {}
        self.client = type("C", (), {"host": host})()


@pytest.fixture
def open_allowlist(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "s3cret")
    monkeypatch.setattr(settings, "WHITELISTED_IPS", [])
    monkeypatch.setattr(settings, "WHITELISTED_NETS", [])
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", 0)


def test_a_valid_bearer_token_is_accepted(open_allowlist):
    require_admin(Req(headers={"Authorization": "Bearer s3cret"}))


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer nope"}, {"Authorization": "Bearer "}, {"Authorization": "s3cret"}],
)
def test_a_missing_or_wrong_token_is_rejected(open_allowlist, headers):
    with pytest.raises(HTTPException) as exc:
        require_admin(Req(headers=headers))
    assert exc.value.status_code == 401


def test_the_admin_api_is_closed_when_no_token_is_configured(open_allowlist, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_TOKEN", None)
    with pytest.raises(HTTPException) as exc:
        require_admin(Req())
    assert exc.value.status_code == 503


def test_the_ip_allowlist_is_enforced(open_allowlist, monkeypatch):
    monkeypatch.setattr(settings, "WHITELISTED_IPS", [ipaddress.ip_address("10.0.0.1")])
    auth = {"Authorization": "Bearer s3cret"}
    require_admin(Req("10.0.0.1", auth))
    with pytest.raises(HTTPException) as exc:
        require_admin(Req("10.0.0.9", auth))
    assert exc.value.status_code == 403


def test_forwarded_for_is_ignored_without_trusted_proxies(open_allowlist):
    assert client_ip(Req("10.0.0.9", {"X-Forwarded-For": "10.0.0.1"})) == "10.0.0.9"


def test_a_spoofed_forwarded_for_prefix_cannot_bypass_the_allowlist(open_allowlist, monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", 1)
    request = Req("172.18.0.5", {"X-Forwarded-For": "10.0.0.1, 203.0.113.7"})
    assert client_ip(request) == "203.0.113.7"


def test_missing_forwarded_hops_fall_back_to_the_peer(open_allowlist, monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", 2)
    assert client_ip(Req("172.18.0.5", {"X-Forwarded-For": "203.0.113.7"})) == "172.18.0.5"


class KrameriusStub:
    def __init__(self, status=200, body=None):
        self.calls = 0
        self.status = status
        self.body = body

    def __call__(self, url, headers=None, timeout=None):
        self.calls += 1
        request = httpx.Request("GET", url, headers=headers)
        return httpx.Response(self.status, json=self.body, request=request)


@pytest.fixture
def kramerius(open_allowlist, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_TOKEN", None)
    monkeypatch.setattr(settings, "KRAMERIUS_API_URL", "https://cdk.example/api")
    monkeypatch.setattr(settings, "KRAMERIUS_ADMIN_ROLES", frozenset({"kramerius_admin", "k4_admins"}))
    monkeypatch.setattr(settings, "KRAMERIUS_AUTH_CACHE_SEC", 60.0)
    kramerius_auth.clear_cache()

    def install(stub):
        monkeypatch.setattr(kramerius_auth.httpx, "get", stub)
        return stub

    yield install
    kramerius_auth.clear_cache()


def test_a_kramerius_admin_is_accepted(kramerius):
    stub = kramerius(KrameriusStub(body={"authenticated": True, "uid": "a", "roles": ["k4_admins"]}))
    require_admin(Req(headers={"Authorization": "Bearer kc-token"}))
    require_admin(Req(headers={"Authorization": "Bearer kc-token"}))
    assert stub.calls == 1


def test_a_kramerius_user_without_an_admin_role_is_forbidden(kramerius):
    kramerius(KrameriusStub(body={"authenticated": True, "uid": "a", "roles": ["common_users"]}))
    with pytest.raises(HTTPException) as exc:
        require_admin(Req(headers={"Authorization": "Bearer kc-token"}))
    assert exc.value.status_code == 403


@pytest.mark.parametrize(
    "stub",
    [KrameriusStub(status=401), KrameriusStub(body={"authenticated": False, "roles": ["kramerius_admin"]})],
)
def test_an_invalid_kramerius_login_is_rejected(kramerius, stub):
    kramerius(stub)
    with pytest.raises(HTTPException) as exc:
        require_admin(Req(headers={"Authorization": "Bearer kc-token"}))
    assert exc.value.status_code == 401


def test_an_unreachable_kramerius_is_reported_as_unavailable(kramerius):
    kramerius(KrameriusStub(status=502))
    with pytest.raises(HTTPException) as exc:
        require_admin(Req(headers={"Authorization": "Bearer kc-token"}))
    assert exc.value.status_code == 503


def test_the_static_token_still_works_next_to_kramerius(kramerius, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "s3cret")
    stub = kramerius(KrameriusStub(status=401))
    require_admin(Req(headers={"Authorization": "Bearer s3cret"}))
    assert stub.calls == 0
