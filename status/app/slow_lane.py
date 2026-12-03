import threading
import time
from typing import Optional

from playwright.sync_api import sync_playwright

import settings
from app.baselines import is_stale, load_baseline, load_image, save_baseline
from app.measurement_log import KIND_VISUAL, MeasurementLog
from app.portal_search import measure_portal_search
from app.rotation import RotationQueue
from app.staleness import StaleBaselineDetector
from app.state import StateStore, VisualResult
from app.statuses import OK, UNKNOWN
from app.visual import (
    OUTCOME_BASELINE_ERROR,
    OUTCOME_BASELINE_INVALID,
    capture_baseline,
    clear_browser_data,
    close_browser,
    launch_browser,
    measure_once,
)


class SlowLane(threading.Thread):
    daemon = True

    def __init__(
        self,
        registry,
        store: StateStore,
        queue: RotationQueue,
        log: MeasurementLog,
        on_baseline_event=None,
    ):
        super().__init__(name="slow-lane")
        self.registry = registry
        self.store = store
        self.queue = queue
        self.log = log
        self.on_baseline_event = on_baseline_event
        self.detector = StaleBaselineDetector()
        self._stop = threading.Event()
        self._recycle_requested = threading.Event()
        self._rebaseline: set = set()
        self._lock = threading.Lock()
        self.last_recycle_ts: Optional[float] = None
        self.measurements = 0
        self.current: Optional[tuple] = None
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

    def stop(self) -> None:
        self._stop.set()

    def request_recycle(self) -> None:
        self._recycle_requested.set()

    def request_rebaseline(self, entity_id: str) -> None:
        with self._lock:
            self._rebaseline.add(entity_id)

    def recycle_status(self) -> dict:
        last = self.last_recycle_ts
        return {
            "last_recycle_ts": last,
            "next_recycle_ts": (last + settings.RECYCLE_INTERVAL_SEC) if last else None,
            "interval_sec": settings.RECYCLE_INTERVAL_SEC,
            "pending": self._recycle_requested.is_set(),
            "server_time": time.time(),
        }

    def run(self) -> None:
        try:
            self.playwright = sync_playwright().start()
        except Exception as exc:
            self.log.diagnostic(f"SlowLane could not start Playwright: {exc}")
            return

        try:
            self._open_browser()
            while not self._stop.is_set():
                try:
                    self._maybe_recycle()
                    target = self.queue.next()
                    if target is None:
                        self._stop.wait(2.0)
                        continue
                    self.current = (target.entity_id, time.time())
                    try:
                        self._run_target(target)
                    finally:
                        self.current = None
                    self.store.clear_lane_failures()
                except Exception as exc:
                    failures = self.store.record_lane_failure()
                    self.log.diagnostic(
                        f"SlowLane failure {failures}/{settings.MAX_CONSECUTIVE_LANE_FAILURES}: "
                        f"{type(exc).__name__}: {exc}"
                    )
                    if failures >= settings.MAX_CONSECUTIVE_LANE_FAILURES:
                        self.log.diagnostic("SlowLane giving up; stopping visual verification.")
                        return
                    self._recycle_browser()
        finally:
            close_browser(self.playwright, self.browser, self.context, self.page)
            self.playwright = None

    def _open_browser(self) -> None:
        self.browser, self.context, self.page = launch_browser(self.playwright)
        self.last_recycle_ts = time.time()

    def _recycle_browser(self) -> None:
        close_browser(None, self.browser, self.context, self.page)
        self.browser = self.context = self.page = None
        try:
            self._open_browser()
        except Exception as exc:
            self.log.diagnostic(f"SlowLane could not relaunch the browser: {exc}")

    def _maybe_recycle(self) -> None:
        due = (
            self.last_recycle_ts
            and time.time() - self.last_recycle_ts >= settings.RECYCLE_INTERVAL_SEC
        )
        if self._recycle_requested.is_set() or due:
            self.log.diagnostic("Recycling browser session.")
            self._recycle_requested.clear()
            self._recycle_browser()

    def _config_for(self, entity_id: str):
        shell = self.registry.shell
        if entity_id == shell.id:
            return shell, shell.home_url
        lib = self.registry.get(entity_id)
        return (lib, lib.doc_url) if lib else (None, None)

    def _run_target(self, target) -> None:
        config, url = self._config_for(target.entity_id)
        if config is None:
            return

        forced = target.entity_id in self._rebaseline
        if forced:
            with self._lock:
                self._rebaseline.discard(target.entity_id)

        ref = load_baseline(target.entity_id)
        reason = "forced" if forced else is_stale(ref, config)
        if reason:
            ref = self._capture(target.entity_id, config, url, reason)
            if ref is None:
                return

        image = load_image(ref)
        if image is None:
            ref = self._capture(target.entity_id, config, url, "unreadable")
            image = load_image(ref) if ref else None
            if image is None:
                self._record(
                    target.entity_id,
                    VisualResult(ts=time.time(), status=UNKNOWN, outcome=OUTCOME_BASELINE_ERROR),
                )
                return

        measurement = measure_once(
            self.page, url, image, ref.roi_test, ref.roi_main, config.thresholds
        )

        status = measurement.status
        outcome = measurement.outcome
        decision = self.detector.evaluate(
            target.entity_id, measurement, self._fast_healthy(target.entity_id)
        )
        if decision.status_override is not None:
            status = decision.status_override
            outcome = OUTCOME_BASELINE_INVALID
        if decision.reason:
            self.log.diagnostic(f"{target.entity_id}: {decision.reason}")
        if decision.recapture:
            new_ref = self._capture(target.entity_id, config, url, decision.reason)
            if new_ref is not None:
                ref = new_ref

        self.detector.record_test_match(target.entity_id, measurement.test_matched)
        self._record(
            target.entity_id,
            VisualResult(
                ts=time.time(),
                t1=measurement.t1,
                t2=measurement.t2,
                status=status,
                outcome=outcome,
                baseline_path=ref.path,
            ),
            preempted=target.preempted,
        )
        if target.entity_id == self.registry.shell.id and self._browser_search_due(target.preempted):
            self._measure_shell_search(config)
        self._check_portal_redesign()
        clear_browser_data(self.page, self.context)
        self.measurements += 1

    def _browser_search_due(self, preempted: bool) -> bool:
        if preempted:
            return True
        shell_state = self.store.shell
        last = shell_state.browser_search if shell_state else None
        return last is None or time.time() - last.ts >= settings.BROWSER_SEARCH_INTERVAL_SEC

    def _measure_shell_search(self, shell) -> None:
        term = self.store.next_search_term("browser", shell.search_terms)
        if term is None:
            return
        clear_browser_data(self.page, self.context)
        measurement = measure_portal_search(
            self.page,
            shell.home_url,
            term,
            settings.VISUAL_TIMEOUT_SEC,
        )
        self.store.set_shell_browser_metric(
            "home",
            measurement.home_seconds,
            measurement.home_error or None,
            term,
        )
        self.store.set_shell_browser_metric(
            "search",
            measurement.search_seconds,
            measurement.search_error or None,
            term,
        )
        if measurement.home_error:
            self.log.diagnostic(
                f"Portal home browser check failed: {measurement.home_error}."
            )
        if measurement.search_error:
            self.log.diagnostic(
                f"Portal search browser check failed for {term!r}: {measurement.search_error}."
            )

    def _fast_healthy(self, entity_id: str) -> bool:
        state = self.store.entity(entity_id)
        return bool(state and state.fast is not None and state.fast.status == OK)

    def _check_portal_redesign(self) -> None:
        shell_state = self.store.shell
        shell_ok = bool(
            shell_state and shell_state.fast is not None and shell_state.fast.home_http.ok
        )
        entity_ids = self.registry.ids() + [self.registry.shell.id]
        decision = self.detector.evaluate_global(entity_ids, shell_ok)
        if not decision.recapture_all:
            return

        self.log.diagnostic(
            f"Portal chrome failed to match for every entity while the shell is up; "
            f"assuming the portal was redeployed. Recapturing {len(decision.entities)} baselines."
        )
        for entity_id in decision.entities:
            self.request_rebaseline(entity_id)
            self.store.set_visual(
                entity_id,
                VisualResult(ts=time.time(), status=UNKNOWN, outcome=OUTCOME_BASELINE_INVALID),
            )
        if self.on_baseline_event:
            self.on_baseline_event("__all__", decision.reason, None)

    def _capture(self, entity_id: str, config, url: str, reason: str):
        self.log.diagnostic(f"Capturing baseline for {entity_id} ({reason}).")
        image = capture_baseline(self.page, url)
        if image is None:
            self.log.diagnostic(f"Baseline capture failed for {entity_id}.")
            return None
        ref = save_baseline(entity_id, image, config)
        self.log.diagnostic(
            f"Baseline for {entity_id} stored at {ref.path} "
            f"(main_roi={ref.roi_main}, std={ref.main_std})."
        )
        if self.on_baseline_event:
            self.on_baseline_event(entity_id, reason, ref)
        return ref

    def _record(self, entity_id: str, result: VisualResult, preempted: bool = False) -> None:
        self.store.set_visual(entity_id, result)
        self.log.write(
            {
                "k": KIND_VISUAL,
                "lib": entity_id,
                "t1": result.t1,
                "t2": result.t2,
                "st": result.status,
                "out": result.outcome,
                "pre": preempted,
            }
        )
