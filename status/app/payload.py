import datetime
import time
from typing import Optional

import settings
from app.statuses import UNKNOWN

METRIC_SPECS = {
    "metadata": {"label": "Načtení metadat", "unit": "s", "sparse": False},
    "image": {"label": "Načtení obrázku stránky", "unit": "s", "sparse": False},
    "render": {"label": "Vykreslení stránky dokumentu", "unit": "s", "sparse": True},
    "index": {"label": "Záznamů v indexu CDK", "unit": "records", "sparse": False},
    "home": {"label": "Načtení portálu", "unit": "s", "sparse": True},
    "search": {"label": "Vyhledávání", "unit": "s", "sparse": True},
    "searchApi": {"label": "Vyhledávací dotaz (API)", "unit": "s", "sparse": True},
    "homeHttp": {"label": "Dostupnost portálu (HTTP)", "unit": "s", "sparse": False},
}


def _iso(ts: Optional[float]) -> Optional[str]:
    if ts is None:
        return None
    return datetime.datetime.fromtimestamp(ts).replace(microsecond=0).isoformat()


def _metric(value, status, at_ts, *, stale=False, http=None, error=None, unit="s"):
    payload = {
        "value": value,
        "unit": unit,
        "at": _iso(at_ts),
        "status": status,
        "stale": stale,
    }
    if http is not None:
        payload["http"] = http
    if error:
        payload["error"] = error
    if stale and at_ts is not None:
        payload["ageSec"] = int(time.time() - at_ts)
    return payload


def library_payload(state, include_uptime: bool = True) -> dict:
    config = state.config
    fast = state.fast
    visual = state.visual
    now = time.time()

    metrics = {}
    if fast is not None:
        from app.statuses import OK, VYPADEK, status_from_seconds

        t = config.thresholds
        metrics["metadata"] = _metric(
            fast.metadata.seconds,
            status_from_seconds(fast.metadata.seconds, t.meta_warn_sec, t.meta_fail_sec)
            if fast.metadata.ok
            else VYPADEK,
            fast.ts,
            http=fast.metadata.http_status,
            error=fast.metadata.error,
        )
        metrics["image"] = _metric(
            fast.image.seconds,
            status_from_seconds(fast.image.seconds, t.image_warn_sec, t.image_fail_sec)
            if fast.image.ok
            else VYPADEK,
            fast.ts,
            http=fast.image.http_status,
            error=fast.image.error,
        )
    if visual is not None:
        metrics["render"] = _metric(
            visual.t2,
            visual.status,
            visual.ts,
            stale=(now - visual.ts) > settings.VISUAL_TTL_SEC,
        )
    if state.index_ts is not None:
        metrics["index"] = _metric(
            state.index_count,
            state.index_status,
            state.index_ts,
            unit="records",
        )
        metrics["index"]["reference"] = state.index_reference

    payload = {
        "id": config.id,
        "name": config.label,
        "shortName": config.short_label,
        "url": config.site_url,
        "docUrl": config.doc_url,
        "logoUrl": config.logo_url,
        "tier": config.tier,
        "weight": config.weight,
        "enabled": config.enabled,
        "retired": state.retired,
        "status": state.status,
        "rawStatus": state.raw_status,
        "fault": fast.fault if fast else "unknown",
        "since": _iso(state.since),
        "monitoringActive": config.enabled and not state.retired,
        "metrics": metrics,
    }
    if include_uptime:
        payload["uptime"] = uptime_payload(state, "image")
    return payload


def shell_payload(state, include_uptime: bool = True) -> dict:
    config = state.config
    fast = state.fast
    visual = state.visual
    metrics = {}
    if fast is not None:
        metrics["homeHttp"] = _metric(
            fast.home_http.seconds,
            "OK" if fast.home_http.ok else "VYPADEK",
            fast.ts,
            http=fast.home_http.http_status,
            error=fast.home_http.error,
        )
    if state.browser_home is not None:
        metrics["home"] = _metric(
            state.browser_home.seconds,
            state.browser_home.status,
            state.browser_home.ts,
            stale=(time.time() - state.browser_home.ts) > settings.VISUAL_TTL_SEC,
            error=state.browser_home.error,
        )
    if state.browser_search is not None:
        metrics["search"] = _metric(
            state.browser_search.seconds,
            state.browser_search.status,
            state.browser_search.ts,
            stale=(time.time() - state.browser_search.ts) > settings.VISUAL_TTL_SEC,
            error=state.browser_search.error,
        )
    if state.search_api is not None:
        metrics["searchApi"] = _metric(
            state.search_api.seconds,
            state.search_api.status,
            state.search_api.ts,
            stale=(time.time() - state.search_api.ts) > settings.SEARCH_PROBE_INTERVAL_SEC * 2,
            http=state.search_api.http_status,
            error=state.search_api.error,
        )
    if visual is not None:
        metrics["render"] = _metric(
            visual.t2,
            visual.status,
            visual.ts,
            stale=(time.time() - visual.ts) > settings.VISUAL_TTL_SEC,
        )

    payload = {
        "id": config.id,
        "name": config.label,
        "url": config.home_url,
        "status": state.status,
        "since": _iso(state.since),
        "searchResults": fast.results if fast else None,
        "searchTerm": state.search_term,
        "metrics": metrics,
    }
    if include_uptime:
        payload["uptime"] = uptime_payload(state, "home")
    return payload


def uptime_payload(state, metric_key: str) -> dict:
    return state.uptime.payload(metric_key)


def overall_payload(store) -> dict:
    result = store.aggregate
    if result is None:
        return {
            "status": UNKNOWN,
            "downWeight": 0.0,
            "totalWeight": 0.0,
            "downRatio": None,
            "since": None,
            "unknownCount": 0,
            "reasons": [],
        }
    return {
        "status": result.status,
        "downWeight": round(result.down_weight, 3),
        "totalWeight": round(result.total_weight, 3),
        "downRatio": round(result.ratio, 4) if result.ratio is not None else None,
        "since": _iso(store.aggregate_since),
        "unknownCount": result.unknown_count,
        "reasons": [
            {"code": r.code, "libraryId": r.library_id, "libraryName": r.library_name}
            for r in result.reasons
        ],
    }


def summary_payload(store, admin_message=None) -> dict:
    libraries = [
        library_payload(state)
        for state in store.libraries.values()
        if not state.retired
    ]
    libraries.sort(key=lambda item: (item["name"] or "").lower())
    return {
        "generatedAt": _iso(time.time()),
        "monitoringActive": store.monitoring_active,
        "overall": overall_payload(store),
        "shell": shell_payload(store.shell) if store.shell else None,
        "libraries": libraries,
        "adminMessage": admin_message,
    }


def series_payload(entries, metric_key: str, thresholds) -> dict:
    spec = METRIC_SPECS.get(metric_key, {"label": metric_key, "unit": "s", "sparse": False})
    warn, crit = _thresholds_for(metric_key, thresholds)
    return {
        "key": metric_key,
        "label": spec["label"],
        "unit": spec["unit"],
        "sparse": spec["sparse"],
        "warn": warn,
        "crit": crit,
        "axisMax": None,
        "points": [
            {
                "t": entry["timestamp"],
                "v": entry.get(metric_key),
                **({"gap": True} if entry.get("gap") else {}),
            }
            for entry in entries
        ],
    }


def _thresholds_for(metric_key: str, thresholds):
    if thresholds is None:
        return None, None
    mapping = {
        "metadata": (thresholds.meta_warn_sec, thresholds.meta_fail_sec),
        "home": (thresholds.home_warn_sec, thresholds.home_fail_sec),
        "search": (thresholds.search_warn_sec, thresholds.search_fail_sec),
        "searchApi": (thresholds.search_warn_sec, thresholds.search_fail_sec),
        "homeHttp": (None, None),
        "image": (thresholds.image_warn_sec, thresholds.image_fail_sec),
        "render": (thresholds.visual_warn_sec, thresholds.visual_fail_sec),
    }
    return mapping.get(metric_key, (None, None))
