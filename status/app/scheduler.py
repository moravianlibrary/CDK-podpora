import asyncio
import threading
import time
from typing import Callable, Optional

import settings
from app.measurement_log import KIND_AGGREGATE, KIND_LIBRARY, KIND_SHELL, MeasurementLog
from app.probes import FAULT_CDK_INDEX, ProbeOutcome, SearchApiResult, make_client, probe_all, probe_index, probe_search_api
from app.statuses import OK, VYPADEK


class FastLane(threading.Thread):
    daemon = True

    def __init__(self, registry, store, log: MeasurementLog, on_transition: Optional[Callable] = None,
                 on_suspect: Optional[Callable] = None):
        super().__init__(name="fast-lane")
        self.registry = registry
        self.store = store
        self.log = log
        self.on_transition = on_transition
        self.on_suspect = on_suspect
        self._stop = threading.Event()
        self.tick_count = 0
        self.last_tick_duration = 0.0
        self._next_index_facet = 0.0

    def stop(self) -> None:
        self._stop.set()

    def _index_facet_due(self, now: float) -> bool:
        return now >= self._next_index_facet

    def _schedule_index_facet(self, ok: bool, now: float) -> None:
        delay = settings.INDEX_FACET_INTERVAL_SEC if ok else settings.INDEX_FACET_RETRY_SEC
        self._next_index_facet = now + delay

    def run(self) -> None:
        asyncio.run(self._loop())

    async def _loop(self) -> None:
        client = make_client(
            settings.PROBE_CONNECT_TIMEOUT,
            settings.PROBE_READ_TIMEOUT,
            settings.FAST_MAX_CONCURRENCY,
        )
        search_task = asyncio.create_task(self._search_probe_loop())
        try:
            while not self._stop.is_set():
                started = time.monotonic()
                try:
                    await self._tick(client, started)
                except Exception as exc:
                    self.log.diagnostic(f"FastLane tick failed: {type(exc).__name__}: {exc}")
                self.last_tick_duration = time.monotonic() - started
                self.tick_count += 1
                remaining = settings.FAST_TICK_SEC - self.last_tick_duration
                if remaining > 0:
                    await asyncio.to_thread(self._stop.wait, remaining)
        finally:
            search_task.cancel()
            await asyncio.gather(search_task, return_exceptions=True)
            await client.aclose()

    async def _search_probe_loop(self) -> None:
        client = make_client(
            settings.PROBE_CONNECT_TIMEOUT,
            settings.SEARCH_PROBE_TIMEOUT_SEC,
            2,
        )
        try:
            while not self._stop.is_set():
                started = time.monotonic()
                shell = self.registry.shell
                term = self.store.next_search_term("api", shell.search_terms)
                if shell.search_request_template is not None and term is not None:
                    try:
                        result = await asyncio.wait_for(
                            probe_search_api(client, shell, term),
                            timeout=settings.SEARCH_PROBE_TIMEOUT_SEC,
                        )
                    except asyncio.TimeoutError:
                        result = SearchApiResult(
                            ts=time.time(),
                            term=term,
                            outcome=ProbeOutcome(
                                seconds=settings.SEARCH_PROBE_TIMEOUT_SEC,
                                error="timeout",
                            ),
                            status=VYPADEK,
                        )
                    except Exception as exc:
                        result = SearchApiResult(
                            ts=time.time(),
                            term=term,
                            outcome=ProbeOutcome(error=type(exc).__name__),
                            status=VYPADEK,
                        )
                        self.log.diagnostic(
                            f"Search API probe failed: {type(exc).__name__}: {exc}"
                        )
                    self.store.set_search_api(result)
                remaining = settings.SEARCH_PROBE_INTERVAL_SEC - (time.monotonic() - started)
                if remaining > 0:
                    await asyncio.sleep(remaining)
        finally:
            await client.aclose()

    async def _tick(self, client, started: float) -> None:
        libraries = self.registry.libraries()
        shell = self.registry.shell
        deadline = started + settings.FAST_TICK_BUDGET_SEC

        results, shell_result = await probe_all(
            client, libraries, shell, deadline, settings.FAST_MAX_CONCURRENCY
        )

        portal = self.registry.raw.portal
        index_result = None
        if portal.index_facet_url and self._index_facet_due(time.monotonic()):
            try:
                index_result = await probe_index(
                    client, portal.index_facet_url, portal.index_facet_field
                )
            except Exception as exc:
                self.log.diagnostic(f"index facet probe failed: {type(exc).__name__}: {exc}")
            self._schedule_index_facet(index_result is not None and index_result.ok, time.monotonic())
        if index_result is not None and index_result.ok:
            for lib in libraries:
                self.store.set_index(
                    lib.id,
                    index_result.counts.get(lib.cdk_collection, 0),
                    portal.index_collapse_ratio,
                )

        records = []
        for lib, result in results:
            transition = self.store.set_fast(lib.id, result)
            state = self.store.entity(lib.id)
            fault = result.fault
            if state is not None and state.index_status not in (OK, "UNKNOWN"):
                if state.raw_status == state.index_status:
                    fault = FAULT_CDK_INDEX
            records.append(
                {
                    "k": KIND_LIBRARY,
                    "lib": lib.id,
                    "raw": state.raw_status if state else result.status,
                    "st": state.status if state else result.status,
                    "m": result.metadata.seconds,
                    "i": result.image.seconds,
                    "mh": result.metadata.http_status,
                    "ih": result.image.http_status,
                    "ib": result.image.size_bytes,
                    "f": fault,
                    "idx": state.index_count if state else None,
                }
            )
            result.fault = fault
            self.store.append_history(lib.id, _library_entry(state, result))
            if transition and self.on_transition:
                self.on_transition(lib.id, lib.label, transition, result.fault)
            if result.status != OK and self.on_suspect:
                self.on_suspect(lib.id, result.fault)

        shell_transition = self.store.set_shell_fast(shell_result)
        shell_state = self.store.shell
        shell_entry = _shell_entry(shell_state, shell_result)
        shell_record = {
            "k": KIND_SHELL,
            "st": shell_state.status if shell_state else shell_result.status,
            "raw": shell_state.raw_status if shell_state else shell_result.status,
            "homeHttp": shell_entry.get("homeHttp"),
            "homeHttpStatus": shell_entry.get("homeHttpStatus"),
            "homeHttpError": shell_entry.get("homeHttpError"),
            "homeHttpCode": shell_entry.get("homeHttpCode"),
            "n": shell_result.results,
        }
        for source, target in (
            ("home", "browserHome"),
            ("homeStatus", "browserHomeStatus"),
            ("homeError", "browserHomeError"),
            ("search", "browserSearch"),
            ("searchStatus", "browserSearchStatus"),
            ("searchError", "browserSearchError"),
            ("searchTerm", "searchTerm"),
            ("searchApi", "searchApi"),
            ("searchApiStatus", "searchApiStatus"),
            ("searchApiError", "searchApiError"),
            ("searchApiHttp", "searchApiHttp"),
            ("searchApiTerm", "searchApiTerm"),
        ):
            if source in shell_entry:
                shell_record[target] = shell_entry[source]
        records.append(shell_record)
        self.store.append_history(shell.id, shell_entry)
        if shell_transition and self.on_transition:
            self.on_transition(shell.id, shell.label, shell_transition, "shell")

        result, agg_transition = self.store.recompute_aggregate()
        records.append(
            {
                "k": KIND_AGGREGATE,
                "st": result.status,
                "r": round(result.ratio, 4) if result.ratio is not None else None,
                "down": result.down_weight,
                "total": result.total_weight,
                "why": sorted({r.code for r in result.reasons}),
                "unk": result.unknown_count,
            }
        )
        self.store.append_aggregate_history(
            {
                "timestamp": _iso(),
                "status": result.status,
                "ratio": result.ratio,
                "downWeight": result.down_weight,
                "totalWeight": result.total_weight,
                "gap": False,
                "gap_duration_seconds": 0,
            }
        )
        if agg_transition and self.on_transition:
            self.on_transition("__aggregate__", "CDK", agg_transition, "aggregate")

        self.log.write_many(records)


def _iso() -> str:
    import datetime

    return datetime.datetime.now().replace(microsecond=0).isoformat()


def _library_entry(state, result) -> dict:
    entry = {
        "timestamp": _iso(),
        "status": state.status if state else result.status,
        "rawStatus": state.raw_status if state else result.status,
        "metadata": result.metadata.seconds,
        "image": result.image.seconds,
        "fault": result.fault,
        "gap": False,
        "gap_duration_seconds": 0,
    }
    _attach_visual(state, entry)
    return entry


def _attach_visual(state, entry: dict) -> None:
    visual = getattr(state, "visual", None)
    if visual is None or visual.ts == state.visual_logged_ts:
        return
    state.visual_logged_ts = visual.ts
    entry["render"] = visual.t2
    entry["renderStatus"] = visual.status


def _shell_entry(state, result) -> dict:
    entry = {
        "timestamp": _iso(),
        "status": state.status if state else result.status,
        "rawStatus": state.raw_status if state else result.status,
        "homeHttp": result.home_http.seconds,
        "homeHttpStatus": OK if result.home_http.ok else VYPADEK,
        "homeHttpError": result.home_http.error,
        "homeHttpCode": result.home_http.http_status,
        "results": result.results,
        "gap": False,
        "gap_duration_seconds": 0,
    }
    if state is not None:
        _attach_shell_metric(state, entry, "browser_home", "home")
        _attach_shell_metric(state, entry, "browser_search", "search")
        _attach_shell_metric(state, entry, "search_api", "searchApi")
        if "search" in entry:
            entry["searchTerm"] = state.search_term
        if "searchApi" in entry and state.search_api is not None:
            entry["searchApiTerm"] = state.search_api.term
        _attach_visual(state, entry)
    return entry


def _attach_shell_metric(state, entry: dict, state_attr: str, key: str) -> None:
    metric = getattr(state, state_attr, None)
    if metric is None or state.shell_metric_logged_at.get(key) == metric.ts:
        return
    state.shell_metric_logged_at[key] = metric.ts
    entry[key] = metric.seconds
    entry[f"{key}Status"] = metric.status
    entry[f"{key}Error"] = metric.error
    if metric.http_status is not None:
        entry[f"{key}Http"] = metric.http_status
