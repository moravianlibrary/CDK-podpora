from types import SimpleNamespace

from app.rotation import RotationQueue
from app.routers import admin
from app.state import VisualResult


class FakeStore:
    def __init__(self):
        self.visual = {}

    def entity(self, entity_id):
        if entity_id not in self.visual:
            return None
        return SimpleNamespace(visual=self.visual[entity_id])


def make_request(queue, lane, store):
    state = SimpleNamespace(queue=queue, slow_lane=lane, store=store)
    return SimpleNamespace(app=SimpleNamespace(state=state))


def setup(monkeypatch):
    monkeypatch.setattr(admin, "_entity_config", lambda request, entity_id: object())
    queue = RotationQueue(["mzk", "nkp", "knav"], cooldown_sec=60, max_consecutive_preempts=3)
    lane = SimpleNamespace(current=None)
    store = FakeStore()
    return queue, lane, store, make_request(queue, lane, store)


def test_measure_now_reports_queue_position_then_running_then_done(monkeypatch):
    queue, lane, store, request = setup(monkeypatch)
    lane.current = ("knav", 100.0)

    first = admin.measure_now(request, "nkp")
    assert first["queued"] is True and first["reason"] == "queued"
    admin.measure_now(request, "mzk")

    status = admin.measure_status(request, "mzk", since=first["requestedAt"])
    assert status["state"] == "queued"
    assert status["position"] == 2
    assert status["busyWith"] == "knav"

    target = queue.next()
    assert target.entity_id == "nkp"
    lane.current = ("nkp", 200.0)
    status = admin.measure_status(request, "nkp", since=first["requestedAt"])
    assert status["state"] == "running" and status["startedAt"] == 200.0

    lane.current = None
    store.visual["nkp"] = VisualResult(ts=first["requestedAt"] + 5, t1=1.2, t2=2.5, status="OK", outcome="ok")
    status = admin.measure_status(request, "nkp", since=first["requestedAt"])
    assert status["state"] == "done"
    assert status["result"] == {"at": first["requestedAt"] + 5, "status": "OK", "outcome": "ok", "loadSec": 2.5}


def test_old_result_is_not_reported_as_done(monkeypatch):
    queue, lane, store, request = setup(monkeypatch)
    store.visual["mzk"] = VisualResult(ts=10.0, status="OK")
    status = admin.measure_status(request, "mzk", since=50.0)
    assert status["state"] == "idle" and status["result"] is None


def test_measure_now_explains_why_not_queued(monkeypatch):
    queue, lane, store, request = setup(monkeypatch)

    lane.current = ("mzk", 1.0)
    assert admin.measure_now(request, "mzk")["reason"] == "running"

    lane.current = None
    admin.measure_now(request, "nkp")
    assert admin.measure_now(request, "nkp")["reason"] == "already_queued"

    queue.next()
    again = admin.measure_now(request, "nkp")
    assert again["reason"] == "cooldown" and again["queued"] is False
    assert 0 < again["retryInSec"] <= 60
