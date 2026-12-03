import numpy as np
import pytest

import settings
from app.measurement_log import MeasurementLog
from app.models import AutoRoi
from app.probes import FastResult, ProbeOutcome, ShellResult
from app.rotation import RotationQueue
from app.slow_lane import SlowLane
from app.state import StateStore
from app.statuses import OK, UNKNOWN, VYPADEK
from app.visual import OUTCOME_BASELINE_INVALID, VisualMeasurement


class FakeThresholds:
    visual_warn_sec = 5.0
    visual_fail_sec = 20.0
    home_warn_sec = 4.0
    home_fail_sec = 15.0
    search_warn_sec = 6.0
    search_fail_sec = 20.0
    meta_warn_sec = 1.5
    meta_fail_sec = 5.0
    image_warn_sec = 3.0
    image_fail_sec = 8.0
    image_min_bytes = 2048


class FakeConfig:
    def __init__(self, entity_id, config_hash="h1"):
        self.id = entity_id
        self.label = entity_id.upper()
        self.tier = "major"
        self.weight = 2.0
        self.enabled = True
        self.thresholds = FakeThresholds()
        self.config_hash = config_hash
        self.roi_test = (0, 0, 40, 20)
        self.roi_main_spec = AutoRoi(
            mode="auto", w=40, h=40, viewport_rect=[0, 0, 200, 200], step=20
        )
        self.roi_main = self.roi_main_spec.resolve()
        self.doc_url = f"https://cdk.example.cz/view/{entity_id}"
        self.home_url = self.doc_url
        self.cdk_collection = entity_id
        self.short_label = entity_id.upper()
        self.logo_url = None
        self.site_url = None
        self.search_terms = ()


class FakeRegistry:
    def __init__(self, library_ids):
        self._libs = {lib: FakeConfig(lib) for lib in library_ids}
        self.shell = FakeConfig("__shell__")

    def get(self, entity_id):
        return self._libs.get(entity_id)

    def ids(self, include_disabled=False):
        return list(self._libs)

    def libraries(self, include_disabled=False):
        return list(self._libs.values())


def textured_image(w=200, h=200):
    rng = np.random.default_rng(3)
    return rng.integers(0, 255, size=(h, w, 3), dtype=np.uint8)


@pytest.fixture
def lane(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "BASELINE_DIR", str(tmp_path / "baselines"))
    registry = FakeRegistry(["mzk", "nkp"])
    store = StateStore(visual_ttl_sec=360)
    store.sync_registry(registry.libraries(), registry.shell)
    queue = RotationQueue(["mzk", "nkp", "__shell__"])
    log = MeasurementLog(str(tmp_path / "data"))
    lane = SlowLane(registry, store, queue, log)
    lane.page = object()
    lane.context = object()
    return lane


def set_fast(store, lib_id, status):
    ok = status == OK
    store.set_fast(
        lib_id,
        FastResult(
            ts=__import__("time").time(),
            metadata=ProbeOutcome(ok=ok, seconds=0.1),
            image=ProbeOutcome(ok=ok, seconds=0.1),
            status=status,
            fault="none" if ok else "imageserver",
        ),
    )


def patch_visual(monkeypatch, measurement, captures):
    import app.slow_lane as sl

    monkeypatch.setattr(sl, "capture_baseline", lambda page, url, *a, **k: (
        captures.append(url) or textured_image()
    ))
    monkeypatch.setattr(sl, "measure_once", lambda *a, **k: measurement)
    monkeypatch.setattr(sl, "clear_browser_data", lambda page, ctx: None)
    monkeypatch.setattr(sl, "load_image", lambda ref: textured_image())


def run_targets(lane, count):
    for _ in range(count):
        lane._run_target(lane.queue.next())


def test_first_run_captures_a_baseline_and_records_a_measurement(lane, monkeypatch):
    captures = []
    patch_visual(monkeypatch, VisualMeasurement(1.0, 2.0, OK, "ok",
                                                test_matched=True, main_matched=True), captures)
    set_fast(lane.store, "mzk", OK)
    lane._run_target(lane.queue.next())

    assert len(captures) == 1
    visual = lane.store.entity("mzk").visual
    assert visual.status == OK
    assert visual.t2 == 2.0


def test_healthy_instant_match_recaptures_and_reports_unknown(lane, monkeypatch):
    captures = []
    instant = VisualMeasurement(0.1, 0.2, OK, "ok", test_matched=True, main_matched=True)
    patch_visual(monkeypatch, instant, captures)
    set_fast(lane.store, "mzk", OK)

    lane.detector._low_consecutive = 3
    for _ in range(3):
        lane._run_target(lane.queue.next())
        lane.queue.sync(["mzk"])

    visual = lane.store.entity("mzk").visual
    assert visual.status == UNKNOWN
    assert visual.outcome == OUTCOME_BASELINE_INVALID
    assert len(captures) == 2


def test_instant_match_with_failing_probes_keeps_the_outage(lane, monkeypatch):
    captures = []
    instant = VisualMeasurement(0.1, 0.2, VYPADEK, "ok", test_matched=True, main_matched=True)
    patch_visual(monkeypatch, instant, captures)
    set_fast(lane.store, "mzk", VYPADEK)

    lane.detector._low_consecutive = 2
    lane.queue.sync(["mzk"])
    for _ in range(5):
        lane._run_target(lane.queue.next())

    visual = lane.store.entity("mzk").visual
    assert visual.status == VYPADEK
    assert visual.outcome != OUTCOME_BASELINE_INVALID
    assert len(captures) == 1


def test_a_forced_rebaseline_recaptures_once(lane, monkeypatch):
    captures = []
    patch_visual(monkeypatch, VisualMeasurement(1.0, 2.0, OK, "ok",
                                                test_matched=True, main_matched=True), captures)
    set_fast(lane.store, "mzk", OK)
    lane.queue.sync(["mzk"])

    lane._run_target(lane.queue.next())
    assert len(captures) == 1

    lane.request_rebaseline("mzk")
    lane._run_target(lane.queue.next())
    assert len(captures) == 2

    lane._run_target(lane.queue.next())
    assert len(captures) == 2


def test_portal_redesign_marks_every_entity_unknown(lane, monkeypatch):
    captures = []
    chrome_gone = VisualMeasurement(30.0, 30.0, VYPADEK, "roi_timeout",
                                    test_matched=False, main_matched=False)
    patch_visual(monkeypatch, chrome_gone, captures)
    for lib in ("mzk", "nkp"):
        set_fast(lane.store, lib, OK)

    shell_fast = ShellResult(ts=__import__("time").time(), status=OK)
    shell_fast.home_http = ProbeOutcome(ok=True, seconds=0.1)
    lane.store.shell.fast = shell_fast

    lane.detector._global_rotations = 2
    run_targets(lane, 6)

    for entity_id in ("mzk", "nkp", "__shell__"):
        visual = lane.store.entity(entity_id).visual
        assert visual.status == UNKNOWN
        assert visual.outcome == OUTCOME_BASELINE_INVALID
    assert set(lane._rebaseline) == {"mzk", "nkp", "__shell__"}


def test_portal_redesign_does_not_fire_while_the_shell_is_down(lane, monkeypatch):
    captures = []
    chrome_gone = VisualMeasurement(30.0, 30.0, VYPADEK, "roi_timeout",
                                    test_matched=False, main_matched=False)
    patch_visual(monkeypatch, chrome_gone, captures)
    for lib in ("mzk", "nkp"):
        set_fast(lane.store, lib, VYPADEK)

    shell_fast = ShellResult(ts=__import__("time").time(), status=VYPADEK)
    shell_fast.home_http = ProbeOutcome(ok=False, error="timeout")
    lane.store.shell.fast = shell_fast

    lane.detector._global_rotations = 2
    run_targets(lane, 6)

    assert lane._rebaseline == set()
    assert lane.store.entity("mzk").visual.status == VYPADEK


def test_measurements_are_written_to_the_log(lane, monkeypatch, tmp_path):
    captures = []
    patch_visual(monkeypatch, VisualMeasurement(1.0, 2.0, OK, "ok",
                                                test_matched=True, main_matched=True), captures)
    set_fast(lane.store, "mzk", OK)
    lane.queue.sync(["mzk"])
    lane._run_target(lane.queue.next())

    import json

    lines = []
    for path in lane.log.measurement_files():
        with open(path, encoding="utf-8") as f:
            lines.extend(json.loads(line) for line in f)
    visual_rows = [r for r in lines if r.get("k") == "vis"]
    assert len(visual_rows) == 1
    assert visual_rows[0]["lib"] == "mzk"
    assert visual_rows[0]["t2"] == 2.0


def test_browser_search_is_throttled_unless_preempted(lane):
    now = __import__("time").time()
    assert lane._browser_search_due(False)
    lane.store.set_shell_browser_metric("search", 1.2, None, "Kytice", ts=now)
    assert not lane._browser_search_due(False)
    assert lane._browser_search_due(True)
    lane.store.set_shell_browser_metric(
        "search", 1.2, None, "Kytice", ts=now - settings.BROWSER_SEARCH_INTERVAL_SEC - 1
    )
    assert lane._browser_search_due(False)
