import settings
from app.scheduler import FastLane


def lane():
    return FastLane(registry=None, store=None, log=None)


def test_runs_on_first_tick_then_every_interval(monkeypatch):
    monkeypatch.setattr(settings, "INDEX_FACET_INTERVAL_SEC", 300.0)
    fast = lane()
    assert fast._index_facet_due(1000.0)
    fast._schedule_index_facet(True, 1000.0)
    assert not any(fast._index_facet_due(1000.0 + 10 * i) for i in range(1, 30))
    assert fast._index_facet_due(1300.0)


def test_failed_query_retries_sooner(monkeypatch):
    monkeypatch.setattr(settings, "INDEX_FACET_INTERVAL_SEC", 300.0)
    monkeypatch.setattr(settings, "INDEX_FACET_RETRY_SEC", 60.0)
    fast = lane()
    fast._schedule_index_facet(False, 1000.0)
    assert not fast._index_facet_due(1050.0)
    assert fast._index_facet_due(1060.0)
