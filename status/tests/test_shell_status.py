import time

from app.models import Thresholds
from app.probes import ProbeOutcome, SearchApiResult, ShellResult, compose_shell_status
from app.state import StateStore
from app.statuses import MOZNY_PROBLEM, OK, VYPADEK


class Shell:
    id = "__shell__"
    label = "Portál CDK"
    home_url = "https://ceskadigitalniknihovna.cz/"
    search_api_url = "https://api.example.cz/index"
    search_min_results = 1
    search_results_json_path = "response.numFound"
    search_request_template = None
    search_terms = ()
    thresholds = Thresholds()


def healthy_probe():
    return ShellResult(
        ts=time.time(),
        home_http=ProbeOutcome(ok=True, seconds=0.1, http_status=200),
        index=ProbeOutcome(ok=True, seconds=0.03, http_status=200),
        results=100,
        status=OK,
    )


def test_shell_composition_uses_availability_liveness_and_every_fresh_metric():
    store = StateStore(visual_ttl_sec=360)
    store.sync_registry([], Shell())
    now = time.time()
    for _ in range(2):
        store.set_search_api(
            SearchApiResult(
                ts=now,
                term="Babička",
                outcome=ProbeOutcome(ok=True, seconds=7.0, http_status=200),
                status=MOZNY_PROBLEM,
            )
        )
        store.set_shell_browser_metric("home", 0.5, None, ts=now)
        store.set_shell_browser_metric("search", 25.0, None, "Máchův Máj", ts=now)

    store.set_shell_fast(healthy_probe())

    assert store.shell.raw_status == VYPADEK
    assert store.shell.status == VYPADEK
    assert store.shell.search_term == "Máchův Máj"


def test_shell_composition_fails_when_home_or_index_liveness_fails():
    assert compose_shell_status(False, True) == VYPADEK
    assert compose_shell_status(True, False) == VYPADEK
    assert compose_shell_status(True, True) == OK


def test_stale_browser_and_api_metrics_do_not_affect_shell_raw_status():
    store = StateStore(visual_ttl_sec=360)
    store.sync_registry([], Shell())
    stale = time.time() - 1000
    store.set_search_api(
        SearchApiResult(
            ts=stale,
            term="Babička",
            outcome=ProbeOutcome(ok=False, error="timeout"),
            status=VYPADEK,
        )
    )
    store.set_shell_browser_metric("home", 25.0, "timeout", ts=stale)
    store.set_shell_browser_metric("search", 25.0, "timeout", "Máj", ts=stale)

    store.set_shell_fast(healthy_probe())

    assert store.shell.raw_status == OK
    assert store.shell.status == OK


def _search_api(status, ok=True, error=None):
    return SearchApiResult(
        ts=time.time(),
        term="Máj",
        outcome=ProbeOutcome(ok=ok, seconds=3.0, http_status=200 if ok else None, error=error),
        status=status,
    )


def test_single_failed_search_api_check_does_not_mark_portal_down():
    store = StateStore(visual_ttl_sec=360)
    store.sync_registry([], Shell())
    store.set_search_api(_search_api(VYPADEK, ok=False, error="timeout"))
    for _ in range(12):
        store.set_shell_fast(healthy_probe())
    assert store.shell.raw_status == OK
    assert store.shell.status == OK


def test_repeated_failures_still_mark_portal_down():
    store = StateStore(visual_ttl_sec=360)
    store.sync_registry([], Shell())
    store.set_search_api(_search_api(VYPADEK, ok=False, error="timeout"))
    store.set_search_api(_search_api(VYPADEK, ok=False, error="timeout"))
    for _ in range(3):
        store.set_shell_fast(healthy_probe())
    assert store.shell.raw_status == VYPADEK
    assert store.shell.status == VYPADEK


def test_single_failed_browser_check_is_ignored_and_ok_resets_the_streak():
    store = StateStore(visual_ttl_sec=360)
    store.sync_registry([], Shell())
    store.set_shell_browser_metric("home", None, "home_search_input_timeout")
    store.set_shell_fast(healthy_probe())
    assert store.shell.raw_status == OK
    store.set_shell_browser_metric("home", 0.5, None)
    store.set_shell_browser_metric("home", None, "home_search_input_timeout")
    store.set_shell_fast(healthy_probe())
    assert store.shell.raw_status == OK
    store.set_shell_browser_metric("home", None, "home_search_input_timeout")
    store.set_shell_fast(healthy_probe())
    assert store.shell.raw_status == VYPADEK


def test_failure_restored_after_restart_is_not_a_confirmed_outage():
    import datetime
    store = StateStore(visual_ttl_sec=360)
    store.sync_registry([], Shell())
    store.load_history(Shell.id, [{
        "timestamp": datetime.datetime.now().replace(microsecond=0).isoformat(),
        "searchApi": 3.0, "searchApiStatus": VYPADEK, "searchApiError": "timeout",
    }])
    for _ in range(12):
        store.set_shell_fast(healthy_probe())
    assert store.shell.status == OK
    store.set_search_api(_search_api(VYPADEK, ok=False, error="timeout"))
    for _ in range(3):
        store.set_shell_fast(healthy_probe())
    assert store.shell.status == VYPADEK
