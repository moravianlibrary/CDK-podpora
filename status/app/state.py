import datetime
import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import settings
from app.aggregate import AggregateResult, LibrarySnapshot, aggregate
from app.measurement_log import UptimeAccumulator
from app.models import LibraryConfig, ShellConfig
from app.probes import FastResult, SearchApiResult, ShellResult, compose_shell_status
from app.statuses import OK, UNKNOWN, VYPADEK, AggregateConfirmer, StatusDebouncer, status_from_seconds, worse_of


@dataclass
class VisualResult:
    ts: float
    t1: Optional[float] = None
    t2: Optional[float] = None
    status: str = UNKNOWN
    outcome: str = "ok"
    baseline_path: Optional[str] = None


@dataclass
class TimedMetric:
    ts: float
    seconds: Optional[float]
    status: str
    error: Optional[str] = None
    http_status: Optional[int] = None
    term: Optional[str] = None
    bad_streak: int = 0


def _bad_streak(previous: Optional[TimedMetric], status: str) -> int:
    if status == OK:
        return 0
    return (previous.bad_streak if previous is not None else 0) + 1


@dataclass
class EntityState:
    config: object
    fast: Optional[object] = None
    visual: Optional[VisualResult] = None
    raw_status: str = UNKNOWN
    since: Optional[float] = None
    index_count: Optional[int] = None
    index_reference: Optional[int] = None
    index_status: str = UNKNOWN
    index_ts: Optional[float] = None
    visual_logged_ts: Optional[float] = None
    search_api: Optional[TimedMetric] = None
    browser_home: Optional[TimedMetric] = None
    browser_search: Optional[TimedMetric] = None
    search_term: Optional[str] = None
    shell_metric_logged_at: dict = field(default_factory=dict)
    uptime: UptimeAccumulator = field(default_factory=UptimeAccumulator)
    retired: bool = False
    added_at: float = field(default_factory=time.time)
    history: deque = field(default_factory=lambda: deque(maxlen=720))
    debouncer: StatusDebouncer = field(default_factory=StatusDebouncer)

    @property
    def status(self) -> str:
        return self.debouncer.official


def combine(
    fast_status: Optional[str],
    visual: Optional[VisualResult],
    now: float,
    ttl: float,
    index_status: str = UNKNOWN,
) -> str:
    if fast_status is None:
        return UNKNOWN
    status = fast_status
    if visual is not None and visual.status != UNKNOWN and now - visual.ts <= ttl:
        status = worse_of(status, visual.status)
    if index_status != UNKNOWN:
        status = worse_of(status, index_status)
    return status


class StateStore:
    def __init__(
        self,
        visual_ttl_sec: float,
        history_max: int = 720,
        uptime_bucket_ms: int = settings.UPTIME_BUCKET_MS,
        uptime_bucket_count: int = settings.UPTIME_BUCKET_COUNT,
    ):
        self._lock = threading.RLock()
        self._visual_ttl = visual_ttl_sec
        self._history_max = history_max
        self._uptime_bucket_ms = uptime_bucket_ms
        self._uptime_bucket_count = uptime_bucket_count
        self.libraries: Dict[str, EntityState] = {}
        self.shell: Optional[EntityState] = None
        self.aggregate: Optional[AggregateResult] = None
        self.aggregate_history: deque = deque(maxlen=history_max)
        self.aggregate_since: Optional[float] = None
        self.aggregate_confirmer = AggregateConfirmer()
        self.started_at = time.time()
        self.last_tick_at: Optional[float] = None
        self.lane_failures = 0
        self.monitoring_active = True
        self._search_rotation: Dict[str, tuple] = {}

    def sync_registry(self, libraries: List[LibraryConfig], shell: ShellConfig) -> None:
        with self._lock:
            incoming = {lib.id: lib for lib in libraries}
            for lib_id, config in incoming.items():
                existing = self.libraries.get(lib_id)
                if existing is None:
                    self.libraries[lib_id] = EntityState(
                        config=config,
                        history=deque(maxlen=self._history_max),
                        uptime=UptimeAccumulator(self._uptime_bucket_ms, self._uptime_bucket_count),
                    )
                else:
                    existing.config = config
                    existing.retired = False
            for lib_id, state in self.libraries.items():
                if lib_id not in incoming:
                    state.retired = True
            if self.shell is None:
                self.shell = EntityState(
                    config=shell,
                    history=deque(maxlen=self._history_max),
                    uptime=UptimeAccumulator(self._uptime_bucket_ms, self._uptime_bucket_count),
                )
            else:
                self.shell.config = shell

    def set_fast(self, lib_id: str, result: FastResult) -> Optional[tuple]:
        with self._lock:
            state = self.libraries.get(lib_id)
            if state is None:
                return None
            state.fast = result
            raw = combine(
                result.status, state.visual, time.time(), self._visual_ttl, state.index_status
            )
            state.raw_status = raw
            previous = state.debouncer.official
            _, transition = state.debouncer.feed(raw)
            if state.debouncer.official != previous or state.since is None:
                state.since = time.time()
            return transition

    def set_shell_fast(self, result: ShellResult) -> Optional[tuple]:
        with self._lock:
            state = self.shell
            if state is None:
                return None
            state.fast = result
            now = time.time()
            search_api_status = self._fresh_metric_status(
                state.search_api, now, settings.SEARCH_PROBE_INTERVAL_SEC * 2
            )
            browser_home_status = self._fresh_metric_status(state.browser_home, now, self._visual_ttl)
            browser_search_status = self._fresh_metric_status(state.browser_search, now, self._visual_ttl)
            raw = compose_shell_status(
                result.home_http.ok,
                result.index.ok,
                search_api_status,
                browser_home_status,
                browser_search_status,
            )
            state.raw_status = raw
            previous = state.debouncer.official
            _, transition = state.debouncer.feed(raw)
            if state.debouncer.official != previous or state.since is None:
                state.since = time.time()
            return transition

    @staticmethod
    def _fresh_metric_status(metric: Optional[TimedMetric], now: float, ttl: float) -> Optional[str]:
        if metric is None or now - metric.ts > ttl:
            return None
        if metric.status not in (OK, UNKNOWN) and metric.bad_streak < settings.SLOW_METRIC_CONFIRM:
            return None
        return metric.status

    def set_search_api(self, result: SearchApiResult) -> None:
        with self._lock:
            if self.shell is None:
                return
            self.shell.search_api = TimedMetric(
                ts=result.ts,
                seconds=result.outcome.seconds,
                status=result.status,
                error=result.outcome.error,
                http_status=result.outcome.http_status,
                term=result.term,
                bad_streak=_bad_streak(self.shell.search_api, result.status),
            )

    def set_shell_browser_metric(
        self,
        name: str,
        seconds: Optional[float],
        error: Optional[str],
        term: Optional[str] = None,
        ts: Optional[float] = None,
    ) -> None:
        if name not in ("home", "search"):
            raise ValueError(f"unknown shell browser metric {name!r}")
        with self._lock:
            if self.shell is None:
                return
            thresholds = self.shell.config.thresholds
            warn, fail = (
                (thresholds.home_warn_sec, thresholds.home_fail_sec)
                if name == "home"
                else (thresholds.search_warn_sec, thresholds.search_fail_sec)
            )
            status = VYPADEK if error else status_from_seconds(seconds, warn, fail)
            previous = self.shell.browser_home if name == "home" else self.shell.browser_search
            metric = TimedMetric(
                ts=ts or time.time(),
                seconds=seconds,
                status=status,
                error=error,
                term=term,
                bad_streak=_bad_streak(previous, status),
            )
            if name == "home":
                self.shell.browser_home = metric
            else:
                self.shell.browser_search = metric
                self.shell.search_term = term

    def next_search_term(self, rotation: str, terms) -> Optional[str]:
        terms = tuple(terms or ())
        if not terms:
            return None
        with self._lock:
            previous_terms, index = self._search_rotation.get(rotation, ((), 0))
            if previous_terms != terms:
                index = random.randrange(len(terms))
            term = terms[index % len(terms)]
            self._search_rotation[rotation] = (terms, (index + 1) % len(terms))
            return term

    def set_index(self, lib_id: str, count: Optional[int], collapse_ratio: float) -> None:
        from app.probes import classify_index

        with self._lock:
            state = self.libraries.get(lib_id)
            if state is None:
                return
            state.index_count = count
            state.index_ts = time.time()
            if count is not None and count > 0:
                state.index_reference = max(state.index_reference or 0, count)
            state.index_status = classify_index(count, state.index_reference, collapse_ratio)

    def set_visual(self, entity_id: str, result: VisualResult) -> None:
        with self._lock:
            state = self._entity(entity_id)
            if state is not None:
                state.visual = result

    def clear_visual(self, entity_id: str) -> None:
        with self._lock:
            state = self._entity(entity_id)
            if state is not None:
                state.visual = None

    def _entity(self, entity_id: str) -> Optional[EntityState]:
        if self.shell is not None and entity_id == self.shell.config.id:
            return self.shell
        return self.libraries.get(entity_id)

    def entity(self, entity_id: str) -> Optional[EntityState]:
        with self._lock:
            return self._entity(entity_id)

    def snapshots(self) -> List[LibrarySnapshot]:
        with self._lock:
            return [
                LibrarySnapshot(
                    id=state.config.id,
                    label=state.config.label,
                    tier=state.config.tier,
                    weight=state.config.weight,
                    status=state.status,
                    enabled=state.config.enabled,
                    retired=state.retired,
                )
                for state in self.libraries.values()
            ]

    def recompute_aggregate(self) -> tuple:
        with self._lock:
            shell_status = self.shell.status if self.shell else UNKNOWN
            result = aggregate(self.snapshots(), shell_status)
            if self.aggregate is None or self.aggregate.status != result.status:
                self.aggregate_since = time.time()
            self.aggregate = result
            self.last_tick_at = time.time()
            transition = self.aggregate_confirmer.feed(result.status)
            return result, transition

    def append_history(self, entity_id: str, entry: dict) -> None:
        with self._lock:
            state = self._entity(entity_id)
            if state is not None:
                state.history.append(entry)
                state.uptime.add(entry)
                state.uptime.prune()

    def append_aggregate_history(self, entry: dict) -> None:
        with self._lock:
            self.aggregate_history.append(entry)

    def load_history(self, entity_id: str, entries) -> None:
        with self._lock:
            state = self._entity(entity_id)
            if state is None:
                return
            state.history.clear()
            state.history.extend(entries)
            if self.shell is state:
                self._restore_shell_metrics(state, entries)

    def load_uptime(self, entity_id: str, accumulator: UptimeAccumulator) -> None:
        with self._lock:
            state = self._entity(entity_id)
            if state is not None:
                state.uptime = accumulator

    @staticmethod
    def _restore_shell_metrics(state: EntityState, entries) -> None:
        restored = set()
        for entry in reversed(entries):
            try:
                ts = datetime.datetime.fromisoformat(entry["timestamp"]).timestamp()
            except (KeyError, TypeError, ValueError):
                continue
            for key, attr in (("home", "browser_home"), ("search", "browser_search"), ("searchApi", "search_api")):
                if key in restored or entry.get(key) is None:
                    continue
                metric = TimedMetric(
                    ts=ts,
                    seconds=entry[key],
                    status=entry.get(f"{key}Status", UNKNOWN),
                    error=entry.get(f"{key}Error"),
                    http_status=entry.get(f"{key}Http"),
                    term=(
                        entry.get("searchApiTerm")
                        if key == "searchApi"
                        else entry.get("searchTerm") if key == "search" else None
                    ),
                )
                metric.bad_streak = 0 if metric.status in (OK, UNKNOWN) else 1
                setattr(state, attr, metric)
                state.shell_metric_logged_at[key] = metric.ts
                restored.add(key)
            if len(restored) == 3:
                break
        state.search_term = state.browser_search.term if state.browser_search else None

    def load_aggregate_history(self, entries) -> None:
        with self._lock:
            self.aggregate_history.clear()
            self.aggregate_history.extend(entries)

    def history(self, entity_id: str) -> List[dict]:
        with self._lock:
            state = self._entity(entity_id)
            return list(state.history) if state else []

    def record_lane_failure(self) -> int:
        with self._lock:
            self.lane_failures += 1
            return self.lane_failures

    def clear_lane_failures(self) -> None:
        with self._lock:
            self.lane_failures = 0
