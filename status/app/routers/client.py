import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from app.payload import (
    METRIC_SPECS,
    library_payload,
    overall_payload,
    series_payload,
    shell_payload,
    summary_payload,
)

router = APIRouter(prefix="/client", tags=["Client"])


def _store(request: Request):
    return request.app.state.store


def _registry(request: Request):
    return request.app.state.registry


def _require_library(request: Request, library_id: str):
    state = _store(request).entity(library_id)
    if state is None or state.retired or getattr(state.config, "id", None) != library_id:
        raise HTTPException(status_code=404, detail="Library not found")
    return state


@router.get("/summary")
def get_summary(request: Request):
    store = _store(request)
    return summary_payload(
        store,
        admin_message=request.app.state.admin_message.get(),
    )


@router.get("/status")
def get_status(request: Request):
    store = _store(request)
    return {
        **overall_payload(store),
        "monitoringActive": store.monitoring_active,
        "updatedAt": datetime.datetime.now().replace(microsecond=0).isoformat()
        if store.last_tick_at
        else None,
    }


@router.get("/libraries")
def get_libraries(request: Request):
    registry = _registry(request)
    return [
        {
            "id": lib.id,
            "name": lib.label,
            "shortName": lib.short_label,
            "tier": lib.tier,
            "logoUrl": lib.logo_url,
            "url": lib.site_url,
        }
        for lib in sorted(registry.libraries(), key=lambda item: item.label.lower())
    ]


@router.get("/library/{library_id}")
def get_library(request: Request, library_id: str):
    state = _require_library(request, library_id)
    entries = _store(request).history(library_id)
    thresholds = state.config.thresholds
    return {
        "library": library_payload(state),
        "series": {
            key: series_payload(entries, key, thresholds)
            for key in ("metadata", "image", "render")
        },
    }


@router.get("/library/{library_id}/history")
def get_library_history(
    request: Request,
    library_id: str,
    metric: str = Query("image"),
    from_: Optional[str] = Query(None, alias="from"),
    to: Optional[str] = Query(None),
    limit: int = Query(2000, ge=1, le=10000),
):
    state = _require_library(request, library_id)
    if metric not in METRIC_SPECS:
        raise HTTPException(status_code=400, detail=f"Unknown metric {metric!r}")
    entries = _filter(_store(request).history(library_id), from_, to)[-limit:]
    return series_payload(entries, metric, state.config.thresholds)


@router.get("/shell")
def get_shell(request: Request):
    store = _store(request)
    if store.shell is None:
        raise HTTPException(status_code=503, detail="Shell state not ready")
    entries = store.history(store.shell.config.id)
    thresholds = store.shell.config.thresholds
    return {
        "shell": shell_payload(store.shell),
        "series": {
            key: series_payload(entries, key, thresholds)
            for key in ("home", "search", "searchApi", "homeHttp")
        },
    }


@router.get("/shell/history")
def get_shell_history(
    request: Request,
    metric: str = Query("home"),
    from_: Optional[str] = Query(None, alias="from"),
    to: Optional[str] = Query(None),
    limit: int = Query(2000, ge=1, le=10000),
):
    store = _store(request)
    if store.shell is None:
        raise HTTPException(status_code=503, detail="Shell state not ready")
    if metric not in METRIC_SPECS:
        raise HTTPException(status_code=400, detail=f"Unknown metric {metric!r}")
    entries = _filter(store.history(store.shell.config.id), from_, to)[-limit:]
    return series_payload(entries, metric, store.shell.config.thresholds)


@router.get("/measurements")
def get_measurements(request: Request, limit: int = Query(2000, ge=1, le=10000)):
    return list(_store(request).aggregate_history)[-limit:]


def _filter(entries, from_: Optional[str], to: Optional[str]):
    if not from_ and not to:
        return entries
    start = _parse(from_)
    end = _parse(to)
    out = []
    for entry in entries:
        ts = _parse(entry.get("timestamp"))
        if ts is None:
            continue
        if start and ts < start:
            continue
        if end and ts > end:
            continue
        out.append(entry)
    return out


def _parse(value: Optional[str]):
    if not value:
        return None
    try:
        return datetime.datetime.fromisoformat(value.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid timestamp {value!r}")


@router.get("/admin_message")
def get_admin_message(request: Request):
    message = request.app.state.admin_message.get()
    if message is None:
        raise HTTPException(status_code=404, detail="No admin message")
    return message
