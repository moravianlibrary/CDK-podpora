import asyncio
from urllib.parse import parse_qs, urlsplit

import httpx

from app.models import SearchProbeTemplate, Thresholds
from app.probes import (
    ProbeOutcome,
    SearchApiResult,
    build_search_request,
    portal_search_term,
    probe_search_api,
    strip_diacritics,
)
from app.state import StateStore
from app.statuses import OK


TEMPLATE = SearchProbeTemplate(
    url="https://api.example.cz/search",
    q_template="(title.search:({term})^3 OR title.search:({ascii_term})^1.5)",
    fq="(model:monograph OR model:article)",
    fl="pid,title.search",
    facet_fields=["model", "cdk.collection"],
    sort="score desc",
    rows=60,
)


def test_search_terms_rotate_without_repeating_until_exhausted():
    store = StateStore(360)
    terms = ["Babička", "Máchův Máj", "Karel Čapek"]
    first_cycle = [store.next_search_term("api", terms) for _ in range(3)]
    assert sorted(first_cycle) == sorted(terms)
    assert store.next_search_term("api", terms) == first_cycle[0]


def test_search_term_rotation_starts_at_a_random_term():
    terms = [f"term{i}" for i in range(20)]
    starts = {StateStore(360).next_search_term("api", terms) for _ in range(30)}
    assert len(starts) > 1


def test_search_term_rotation_restarts_when_configured_terms_change():
    store = StateStore(360)
    store.next_search_term("browser", ["one", "two"])
    new_terms = ["new", "terms"]
    cycle = [store.next_search_term("browser", new_terms) for _ in range(2)]
    assert sorted(cycle) == sorted(new_terms)


def test_portal_term_lowercases_and_strips_diacritics_for_ascii_variant():
    assert portal_search_term("Máchův Máj") == "máchův AND máj"
    assert strip_diacritics(portal_search_term("Máchův Máj")) == "machuv AND maj"


def test_search_request_reproduces_fields_facets_sort_and_rows():
    url = build_search_request(TEMPLATE, "Máchův Máj")
    parsed = urlsplit(url)
    params = parse_qs(parsed.query)
    query = params["q"][0]
    assert parsed.scheme == "https"
    assert parsed.netloc == "api.example.cz"
    assert "title.search:(máchův AND máj)^3" in query
    assert "title.search:(machuv AND maj)^1.5" in query
    assert params["fq"] == [TEMPLATE.fq]
    assert params["fl"] == ["pid,title.search"]
    assert params["facet.field"] == ["model", "cdk.collection"]
    assert params["sort"] == ["score desc"]
    assert params["rows"] == ["60"]


def test_search_api_probe_checks_json_result_count_and_timing():
    class Shell:
        search_request_template = TEMPLATE
        thresholds = Thresholds()

    def handler(request):
        query = parse_qs(request.url.query.decode())
        assert "Babička" not in query["q"][0]
        assert "babička" in query["q"][0]
        assert request.url.params.get("rows") == "60"
        return httpx.Response(200, json={"response": {"numFound": 219}})

    async def run_probe():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await probe_search_api(client, Shell(), "Babička")

    result = asyncio.run(run_probe())
    assert result.outcome.ok
    assert result.results == 219
    assert result.status == OK
    assert result.term == "Babička"
    assert result.outcome.seconds is not None
