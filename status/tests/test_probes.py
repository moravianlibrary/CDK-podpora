import asyncio
import time

import httpx
import pytest

from app.models import Thresholds
from app.probes import (
    FAULT_IMAGESERVER,
    FAULT_NONE,
    FAULT_SLOW_BACKEND,
    FAULT_SLOW_IMAGESERVER,
    FAULT_SOURCE_BACKEND,
    FAULT_TIMEOUT,
    ProbeOutcome,
    classify,
    probe_all,
    probe_library,
)
from app.statuses import MOZNY_PROBLEM, OK, VYPADEK

T = Thresholds()


def outcome(ok=True, seconds=0.1, http=200, size=50000, error=None):
    return ProbeOutcome(ok=ok, seconds=seconds, http_status=http, size_bytes=size, error=error)


def test_both_fast_is_ok_with_no_fault():
    assert classify(outcome(), outcome(), T) == (OK, FAULT_NONE)


def test_metadata_failure_is_source_backend():
    status, fault = classify(outcome(ok=False, http=500, error="http_500"), outcome(), T)
    assert status == VYPADEK
    assert fault == FAULT_SOURCE_BACKEND


def test_image_failure_is_imageserver():
    status, fault = classify(outcome(), outcome(ok=False, http=502, error="http_502"), T)
    assert status == VYPADEK
    assert fault == FAULT_IMAGESERVER


def test_metadata_failure_wins_over_image_failure():
    _, fault = classify(
        outcome(ok=False, error="http_500"), outcome(ok=False, error="http_502"), T
    )
    assert fault == FAULT_SOURCE_BACKEND


def test_metadata_timeout_is_reported_as_timeout():
    _, fault = classify(outcome(ok=False, error="timeout"), outcome(), T)
    assert fault == FAULT_TIMEOUT


def test_slow_image_is_slow_imageserver():
    status, fault = classify(outcome(seconds=0.1), outcome(seconds=4.0), T)
    assert status == MOZNY_PROBLEM
    assert fault == FAULT_SLOW_IMAGESERVER


def test_slow_metadata_is_slow_backend():
    status, fault = classify(outcome(seconds=2.0), outcome(seconds=0.5), T)
    assert status == MOZNY_PROBLEM
    assert fault == FAULT_SLOW_BACKEND


def test_the_worse_of_the_two_slow_probes_names_the_fault():
    _, fault = classify(outcome(seconds=2.0), outcome(seconds=9.0), T)
    assert fault == FAULT_SLOW_IMAGESERVER


def test_slow_image_crossing_fail_threshold_is_vypadek():
    status, _ = classify(outcome(), outcome(seconds=9.0), T)
    assert status == VYPADEK


def _transport(handler):
    return httpx.MockTransport(handler)


def _client(handler):
    return httpx.AsyncClient(transport=_transport(handler), timeout=5.0)


class FakeLibrary:
    def __init__(self, item_key="pid"):
        from app.models import Probes

        self.id = "test"
        self.label = "Test"
        self.thresholds = T
        self.probes = Probes(
            item_url="https://api.example.cz/item",
            image_url="https://api.example.cz/image.jpg",
            item_expect_json_key=item_key,
        )


def run(coro):
    return asyncio.run(coro)


def test_probe_library_happy_path():
    def handler(request):
        if request.url.path == "/item":
            return httpx.Response(200, json={"pid": "uuid:1"})
        return httpx.Response(200, content=b"x" * 50000, headers={"content-type": "image/jpeg"})

    async def go():
        async with _client(handler) as client:
            return await probe_library(client, FakeLibrary())

    result = run(go())
    assert result.status == OK
    assert result.fault == FAULT_NONE
    assert result.metadata.ok and result.image.ok


def test_probe_library_rejects_non_image_content_type():
    def handler(request):
        if request.url.path == "/item":
            return httpx.Response(200, json={"pid": "uuid:1"})
        return httpx.Response(200, content=b"<html/>", headers={"content-type": "text/html"})

    async def go():
        async with _client(handler) as client:
            return await probe_library(client, FakeLibrary())

    result = run(go())
    assert result.status == VYPADEK
    assert result.fault == FAULT_IMAGESERVER
    assert result.image.error.startswith("not_an_image")


def test_probe_library_rejects_a_suspiciously_small_image():
    def handler(request):
        if request.url.path == "/item":
            return httpx.Response(200, json={"pid": "uuid:1"})
        return httpx.Response(200, content=b"tiny", headers={"content-type": "image/jpeg"})

    async def go():
        async with _client(handler) as client:
            return await probe_library(client, FakeLibrary())

    result = run(go())
    assert result.image.error.startswith("too_small")
    assert result.fault == FAULT_IMAGESERVER


def test_probe_library_rejects_metadata_missing_the_expected_key():
    def handler(request):
        if request.url.path == "/item":
            return httpx.Response(200, json={"unexpected": True})
        return httpx.Response(200, content=b"x" * 50000, headers={"content-type": "image/jpeg"})

    async def go():
        async with _client(handler) as client:
            return await probe_library(client, FakeLibrary())

    result = run(go())
    assert result.metadata.error == "missing_key:pid"
    assert result.fault == FAULT_SOURCE_BACKEND


def test_probe_library_supports_a_dotted_expected_key():
    def handler(request):
        if request.url.path == "/item":
            return httpx.Response(200, json={"data": {"metadata": {"mods": True}}})
        return httpx.Response(200, content=b"x" * 50000, headers={"content-type": "image/jpeg"})

    async def go():
        async with _client(handler) as client:
            return await probe_library(client, FakeLibrary(item_key="data.metadata"))

    assert run(go()).status == OK


def test_probe_library_rejects_html_served_as_json():
    def handler(request):
        if request.url.path == "/item":
            return httpx.Response(200, content=b"<!doctype html>")
        return httpx.Response(200, content=b"x" * 50000, headers={"content-type": "image/jpeg"})

    async def go():
        async with _client(handler) as client:
            return await probe_library(client, FakeLibrary())

    result = run(go())
    assert result.metadata.error == "invalid_json"


def test_probe_all_marks_libraries_past_the_deadline_without_raising():
    class SlowShell:
        id = "__shell__"
        label = "Shell"
        home_url = "https://api.example.cz/home"
        search_api_url = None
        search_results_json_path = None
        search_min_results = 1
        thresholds = T

    async def handler(request):
        await asyncio.sleep(2.0)
        return httpx.Response(200, json={"pid": "uuid:1"})

    async def go():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), timeout=5.0
        ) as client:
            deadline = time.monotonic() + 0.2
            return await probe_all(client, [FakeLibrary()], SlowShell(), deadline, 4)

    results, shell = run(go())
    assert results[0][1].status == VYPADEK
    assert results[0][1].fault == FAULT_TIMEOUT
    assert results[0][1].metadata.error == "deadline"
    assert shell.status == VYPADEK


def test_probe_all_returns_one_result_per_library():
    class Shell:
        id = "__shell__"
        label = "Shell"
        home_url = "https://api.example.cz/home"
        search_api_url = None
        search_results_json_path = None
        search_min_results = 1
        thresholds = T

    def handler(request):
        if request.url.path.endswith(".jpg"):
            return httpx.Response(200, content=b"x" * 50000,
                                  headers={"content-type": "image/jpeg"})
        return httpx.Response(200, json={"pid": "uuid:1"})

    libs = [FakeLibrary(), FakeLibrary(), FakeLibrary()]

    async def go():
        async with _client(handler) as client:
            return await probe_all(client, libs, Shell(), time.monotonic() + 5, 4)

    results, shell = run(go())
    assert len(results) == 3
    assert all(r.status == OK for _, r in results)
    assert shell.status == OK


def test_parse_facet_reads_the_flat_solr_list():
    from app.probes import parse_facet

    payload = {"facet_counts": {"facet_fields": {"cdk.collection": ["mzk", 75, "nkp", 82, "knav", 6]}}}
    assert parse_facet(payload, "cdk.collection") == {"mzk": 75, "nkp": 82, "knav": 6}


def test_parse_facet_returns_empty_for_a_missing_field():
    from app.probes import parse_facet

    assert parse_facet({"facet_counts": {"facet_fields": {}}}, "cdk.collection") == {}
    assert parse_facet({}, "cdk.collection") == {}


def test_classify_index_flags_a_library_that_vanished():
    from app.probes import classify_index

    assert classify_index(0, 75_000_000, 0.5) == VYPADEK


def test_classify_index_flags_a_collapse():
    from app.probes import classify_index

    assert classify_index(10_000_000, 75_000_000, 0.5) == MOZNY_PROBLEM


def test_classify_index_tolerates_normal_churn():
    from app.probes import classify_index

    assert classify_index(74_000_000, 75_000_000, 0.5) == OK
    assert classify_index(80_000_000, 75_000_000, 0.5) == OK


def test_classify_index_without_a_reference_is_ok_when_present():
    from app.probes import classify_index
    from app.statuses import UNKNOWN

    assert classify_index(500, None, 0.5) == OK
    assert classify_index(None, None, 0.5) == UNKNOWN


def test_probe_index_parses_a_real_shaped_response():
    def handler(request):
        return httpx.Response(200, json={
            "response": {"numFound": 154776188},
            "facet_counts": {"facet_fields": {"cdk.collection": ["nkp", 82279012, "mzk", 75125761]}},
        })

    async def go():
        async with _client(handler) as client:
            from app.probes import probe_index
            return await probe_index(client, "https://api.example.cz/search", "cdk.collection")

    result = run(go())
    assert result.ok
    assert result.total == 154776188
    assert result.counts["mzk"] == 75125761


def test_probe_index_reports_a_missing_facet():
    def handler(request):
        return httpx.Response(200, json={"response": {"numFound": 5}})

    async def go():
        async with _client(handler) as client:
            from app.probes import probe_index
            return await probe_index(client, "https://api.example.cz/search", "cdk.collection")

    result = run(go())
    assert not result.ok
    assert result.error == "no_facet:cdk.collection"
