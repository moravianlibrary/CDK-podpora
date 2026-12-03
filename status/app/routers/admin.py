import datetime
import os
import time

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse

import settings
from app.baselines import KINDS, asset_path, crops_manifest
from app.library_registry import ConfigError
from app.security import require_admin

router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_admin)])


def _registry(request: Request):
    return request.app.state.registry


def _entity_config(request: Request, entity_id: str):
    registry = _registry(request)
    if entity_id == registry.shell.id:
        return registry.shell
    config = registry.get(entity_id)
    if config is None:
        raise HTTPException(status_code=404, detail=f"Unknown entity {entity_id!r}")
    return config


@router.get("/libraries")
def list_libraries(request: Request):
    registry = _registry(request)
    store = request.app.state.store
    out = []
    for lib in registry.libraries(include_disabled=True):
        state = store.entity(lib.id)
        out.append(
            {
                "id": lib.id,
                "name": lib.label,
                "shortName": lib.short_label,
                "tier": lib.tier,
                "weight": lib.weight,
                "enabled": lib.enabled,
                "cdkCollection": lib.cdk_collection,
                "docUrl": lib.doc_url,
                "itemUrl": lib.probes.item_url,
                "imageUrl": lib.probes.image_url,
                "status": state.status if state else "UNKNOWN",
                "retired": state.retired if state else False,
                "baseline": crops_manifest(lib.id),
            }
        )
    return out


@router.get("/entity/{entity_id}/baseline/{kind}")
def get_baseline(request: Request, entity_id: str, kind: str):
    _entity_config(request, entity_id)
    if kind not in KINDS:
        raise HTTPException(status_code=400, detail=f"Invalid kind; use one of {list(KINDS)}")
    path = asset_path(entity_id, kind)
    if not path:
        raise HTTPException(status_code=404, detail="Baseline not available")
    return FileResponse(path, media_type="image/png", filename=os.path.basename(path))


@router.get("/entity/{entity_id}/baselines")
def get_baselines(request: Request, entity_id: str):
    _entity_config(request, entity_id)
    return crops_manifest(entity_id)


@router.post("/entity/{entity_id}/rebaseline")
def rebaseline(request: Request, entity_id: str):
    _entity_config(request, entity_id)
    slow_lane = request.app.state.slow_lane
    slow_lane.request_rebaseline(entity_id)
    request.app.state.queue.preempt(entity_id, "rebaseline")
    return {"message": f"Re-baseline queued for {entity_id}"}


@router.post("/rebaseline-all")
def rebaseline_all(request: Request):
    registry = _registry(request)
    slow_lane = request.app.state.slow_lane
    ids = registry.ids() + [registry.shell.id]
    for entity_id in ids:
        slow_lane.request_rebaseline(entity_id)
    return {"message": f"Re-baseline queued for {len(ids)} entities", "entities": ids}


@router.post("/entity/{entity_id}/measure-now")
def measure_now(request: Request, entity_id: str):
    _entity_config(request, entity_id)
    queue = request.app.state.queue
    lane = request.app.state.slow_lane
    requested_at = time.time()
    if lane.current and lane.current[0] == entity_id:
        reason = "running"
        queued = False
    elif entity_id in queue.pending:
        reason = "already_queued"
        queued = False
    else:
        queued = queue.preempt(entity_id, "manual")
        reason = "queued" if queued else "cooldown"
    return {
        "message": "Queued" if queued else "Already queued or in cooldown",
        "queued": queued,
        "reason": reason,
        "requestedAt": requested_at,
        "retryInSec": round(queue.cooldown_remaining(entity_id)) if reason == "cooldown" else 0,
    }


@router.get("/entity/{entity_id}/measure-status")
def measure_status(request: Request, entity_id: str, since: float = Query(0.0)):
    _entity_config(request, entity_id)
    lane = request.app.state.slow_lane
    pending = request.app.state.queue.pending
    current = lane.current
    state = request.app.state.store.entity(entity_id)
    visual = state.visual if state else None
    result = None
    if visual is not None and visual.ts >= since:
        result = {
            "at": visual.ts,
            "status": visual.status,
            "outcome": visual.outcome,
            "loadSec": visual.t2 if visual.t2 is not None else visual.t1,
        }
    body = {"serverTime": time.time(), "result": result}
    if current and current[0] == entity_id:
        body.update(state="running", startedAt=current[1])
    elif entity_id in pending:
        body.update(
            state="queued",
            position=pending.index(entity_id) + 1,
            busyWith=current[0] if current else None,
        )
    else:
        body.update(state="done" if result else "idle")
    return body


@router.get("/scheduler")
def scheduler(request: Request):
    slow_lane = request.app.state.slow_lane
    return {
        "rotation": request.app.state.queue.snapshot(),
        "recycle": slow_lane.recycle_status(),
        "measurements": slow_lane.measurements,
        "slowLaneAlive": slow_lane.is_alive(),
        "laneFailures": request.app.state.store.lane_failures,
    }


@router.get("/recycle-status")
def recycle_status(request: Request):
    return request.app.state.slow_lane.recycle_status()


@router.post("/recycle-now")
def recycle_now(request: Request):
    request.app.state.slow_lane.request_recycle()
    return {"message": "Browser recycle requested"}


@router.post("/config/reload")
def config_reload(request: Request):
    registry = _registry(request)
    try:
        report = registry.reload()
    except ConfigError as exc:
        raise HTTPException(status_code=400, detail=exc.errors)
    if not report.ok:
        raise HTTPException(status_code=400, detail=report.errors)

    store = request.app.state.store
    store.sync_registry(registry.libraries(), registry.shell)
    request.app.state.queue.sync(registry.ids() + [registry.shell.id])
    slow_lane = request.app.state.slow_lane
    for entity_id in report.rebaseline:
        slow_lane.request_rebaseline(entity_id)
    return {
        "added": report.added,
        "removed": report.removed,
        "changed": report.changed,
        "rebaseline": report.rebaseline,
    }


@router.get("/download-log/{date}")
def download_log(request: Request, date: str, kind: str = Query("jsonl")):
    try:
        datetime.datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD.")
    if kind not in ("jsonl", "text"):
        raise HTTPException(status_code=400, detail="kind must be jsonl or text")

    if kind == "jsonl":
        candidates = [
            f"cdk_measurements_{date}.jsonl",
            f"cdk_measurements_{date}.jsonl.gz",
        ]
    else:
        candidates = [f"cdk_{date}.log"]

    for name in candidates:
        path = os.path.join(settings.DATA_DIR, name)
        if os.path.exists(path):
            return FileResponse(path, media_type="application/octet-stream", filename=name)
    raise HTTPException(status_code=404, detail="Log file not found for that date")


@router.get("/health")
def admin_health(request: Request):
    store = request.app.state.store
    fast_lane = request.app.state.fast_lane
    slow_lane = request.app.state.slow_lane
    return {
        "startedAt": store.started_at,
        "lastTickAt": store.last_tick_at,
        "fastLane": {"alive": fast_lane.is_alive(), "ticks": fast_lane.tick_count},
        "slowLane": {"alive": slow_lane.is_alive(), "measurements": slow_lane.measurements},
        "laneFailures": store.lane_failures,
        "libraries": len(store.libraries),
    }


@router.post("/admin_message")
def set_admin_message(request: Request, body: dict = Body(...)):
    text = (body.get("message") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Missing 'message'")
    return {"message": "Admin message set", "data": request.app.state.admin_message.set(text)}


@router.delete("/admin_message")
def clear_admin_message(request: Request):
    if not request.app.state.admin_message.clear():
        raise HTTPException(status_code=404, detail="No admin message to delete")
    return {"message": "Admin message deleted"}
