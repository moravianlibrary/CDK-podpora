import os
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import settings
from app.library_registry import ConfigError, LibraryRegistry, StaticFileSource
from app.admin_message import AdminMessageStore
from app.measurement_log import MeasurementLog, replay
from app.notifier import (
    KIND_AGGREGATE,
    KIND_LIBRARY,
    KIND_SHELL,
    KIND_MAINTENANCE,
    Event,
    Notifier,
)
from app.rotation import RotationQueue
from app.routers.admin import router as admin_router
from app.routers.client import router as client_router
from app.scheduler import FastLane
from app.slow_lane import SlowLane
from app.state import StateStore


def build_registry() -> LibraryRegistry:
    registry = LibraryRegistry(StaticFileSource(settings.LIBRARIES_CONFIG_PATH))
    registry.load()
    return registry


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.DATA_DIR, exist_ok=True)
    log = MeasurementLog(settings.DATA_DIR)

    try:
        registry = build_registry()
    except ConfigError as exc:
        for error in exc.errors:
            print(f"config error: {error}", file=sys.stderr)
        raise SystemExit(1) from exc

    store = StateStore(settings.VISUAL_TTL_SEC, settings.HISTORY_MAX_ENTRIES)
    store.sync_registry(registry.libraries(), registry.shell)

    replayed = replay(
        log,
        registry.ids(),
        max_entries=settings.HISTORY_MAX_ENTRIES,
        max_gap_seconds=settings.MAX_ALLOWED_INTERVAL_SEC,
        uptime_bucket_ms=settings.UPTIME_BUCKET_MS,
        uptime_bucket_count=settings.UPTIME_BUCKET_COUNT,
    )
    for lib_id, entries in replayed.libraries.items():
        store.load_history(lib_id, entries)
        store.load_uptime(lib_id, replayed.uptime[lib_id])
    store.load_history(registry.shell.id, replayed.shell)
    store.load_uptime(registry.shell.id, replayed.uptime[registry.shell.id])
    store.load_aggregate_history(replayed.aggregate)
    log.diagnostic(
        f"Replayed history for {len(replayed.libraries)} libraries "
        f"({replayed.parse_errors} unparseable lines)."
    )
    log.event("boot", libs=registry.ids())

    try:
        log.prune(settings.LOG_RETENTION_DAYS, settings.LOG_GZIP_AFTER_DAYS)
    except OSError as exc:
        log.diagnostic(f"Log pruning failed: {exc}")

    queue = RotationQueue(registry.ids() + [registry.shell.id])

    app.state.registry = registry
    app.state.store = store
    app.state.log = log
    app.state.queue = queue
    app.state.admin_message = AdminMessageStore(settings.DATA_DIR)

    notifier = Notifier(log)

    def on_transition(entity_id, label, transition, fault):
        previous, current = transition
        if entity_id == "__aggregate__":
            result = store.aggregate
            detail = ""
            if result and result.ratio is not None:
                healthy = result.considered_count - sum(
                    1 for s in store.snapshots() if s.status != "OK"
                )
                detail = (
                    f"{healthy} z {result.considered_count} knihoven v pořádku "
                    f"({round((1 - result.ratio) * 100)} % váhy)"
                )
            notifier.enqueue(
                Event(KIND_AGGREGATE, entity_id, label, previous, current, detail=detail)
            )
        elif entity_id == registry.shell.id:
            notifier.enqueue(Event(KIND_SHELL, entity_id, label, previous, current))
        else:
            notifier.enqueue(
                Event(KIND_LIBRARY, entity_id, label, previous, current, fault=fault)
            )

    def on_baseline_event(entity_id, reason, ref):
        label = "Všechny knihovny" if entity_id == "__all__" else entity_id
        detail = {
            "portal_redesign": "portál se zřejmě změnil, obnovuji všechny baseline snímky",
            "baseline_invalid_instant_match": "baseline neodpovídá skutečné stránce, obnoven",
        }.get(reason, f"baseline obnoven ({reason})")
        notifier.enqueue(Event(KIND_MAINTENANCE, entity_id, label, "", "", detail=detail))

    slow_lane = SlowLane(registry, store, queue, log, on_baseline_event=on_baseline_event)
    fast_lane = FastLane(
        registry,
        store,
        log,
        on_transition=on_transition,
        on_suspect=lambda entity_id, fault: queue.preempt(entity_id, fault),
    )
    notifier.start()
    fast_lane.start()
    if settings.VISUAL_ENABLED:
        slow_lane.start()
    else:
        log.diagnostic("Visual verification disabled (VISUAL_ENABLED=0).")

    app.state.fast_lane = fast_lane
    app.state.slow_lane = slow_lane
    app.state.notifier = notifier

    try:
        yield
    finally:
        fast_lane.stop()
        slow_lane.stop()
        notifier.stop()
        log.diagnostic("Shutting down.")


app = FastAPI(
    title="CDK Monitor",
    description="Monitoring for the CDK aggregated digital library and its source libraries.",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOW_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(client_router, prefix="/api")
app.include_router(admin_router, prefix="/api")


@app.get("/api/health", tags=["Admin"])
def health():
    store = app.state.store
    fast_lane = app.state.fast_lane
    slow_lane = app.state.slow_lane
    return {
        "ok": True,
        "startedAt": store.started_at,
        "lastTickAt": store.last_tick_at,
        "laneFailures": store.lane_failures,
        "libraries": len(store.libraries),
        "fastLane": {"alive": fast_lane.is_alive(), "ticks": fast_lane.tick_count},
        "slowLane": {
            "alive": slow_lane.is_alive(),
            "measurements": slow_lane.measurements,
            "enabled": settings.VISUAL_ENABLED,
        },
    }
