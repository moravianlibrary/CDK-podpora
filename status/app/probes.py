import asyncio
import json
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import quote, urlencode

import httpx

import settings
from app.models import LibraryConfig, ShellConfig
from app.statuses import MOZNY_PROBLEM, OK, UNKNOWN, VYPADEK, status_from_seconds, worse_of

FAULT_NONE = "none"
FAULT_SOURCE_BACKEND = "source_backend"
FAULT_IMAGESERVER = "imageserver"
FAULT_SLOW_BACKEND = "slow_backend"
FAULT_SLOW_IMAGESERVER = "slow_imageserver"
FAULT_TIMEOUT = "timeout"
FAULT_CDK_INDEX = "cdk_index"
FAULT_UNKNOWN = "unknown"

IMAGE_CONTENT_PREFIX = "image/"


@dataclass
class ProbeOutcome:
    ok: bool = False
    seconds: Optional[float] = None
    http_status: Optional[int] = None
    size_bytes: Optional[int] = None
    error: Optional[str] = None


@dataclass
class FastResult:
    ts: float
    metadata: ProbeOutcome = field(default_factory=ProbeOutcome)
    image: ProbeOutcome = field(default_factory=ProbeOutcome)
    status: str = VYPADEK
    fault: str = FAULT_UNKNOWN


@dataclass
class IndexResult:
    ts: float
    ok: bool = False
    seconds: Optional[float] = None
    counts: dict = field(default_factory=dict)
    total: Optional[int] = None
    error: Optional[str] = None


@dataclass
class ShellResult:
    ts: float
    home_http: ProbeOutcome = field(default_factory=ProbeOutcome)
    index: ProbeOutcome = field(default_factory=ProbeOutcome)
    results: Optional[int] = None
    status: str = VYPADEK


@dataclass
class SearchApiResult:
    ts: float
    term: str
    outcome: ProbeOutcome = field(default_factory=ProbeOutcome)
    status: str = VYPADEK
    results: Optional[int] = None


def _dig(payload, dotted_path: str):
    current = payload
    for part in dotted_path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


async def _timed_get(client: httpx.AsyncClient, url: str, headers=None, stream_limit=None):
    outcome = ProbeOutcome()
    started = time.monotonic()
    try:
        response = await client.get(url, headers=headers or None)
        outcome.http_status = response.status_code
        body = response.content
        outcome.size_bytes = len(body)
        outcome.seconds = round(time.monotonic() - started, 3)
        outcome.ok = 200 <= response.status_code < 300
        if not outcome.ok:
            outcome.error = f"http_{response.status_code}"
        return outcome, response, body
    except httpx.TimeoutException:
        outcome.seconds = round(time.monotonic() - started, 3)
        outcome.error = "timeout"
        return outcome, None, b""
    except httpx.HTTPError as exc:
        outcome.seconds = round(time.monotonic() - started, 3)
        outcome.error = type(exc).__name__
        return outcome, None, b""


async def probe_library(client: httpx.AsyncClient, lib: LibraryConfig) -> FastResult:
    result = FastResult(ts=time.time())
    thresholds = lib.thresholds
    headers = lib.probes.headers

    meta, response, body = await _timed_get(client, lib.probes.item_url, headers)
    if meta.ok and lib.probes.item_expect_json_key:
        try:
            payload = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            meta.ok = False
            meta.error = "invalid_json"
        else:
            if _dig(payload, lib.probes.item_expect_json_key) is None:
                meta.ok = False
                meta.error = f"missing_key:{lib.probes.item_expect_json_key}"
    result.metadata = meta

    image, response, _ = await _timed_get(client, lib.probes.image_url, headers)
    if image.ok:
        content_type = (response.headers.get("content-type") or "") if response else ""
        if not content_type.startswith(IMAGE_CONTENT_PREFIX):
            image.ok = False
            image.error = f"not_an_image:{content_type or 'unknown'}"
        elif (image.size_bytes or 0) < thresholds.image_min_bytes:
            image.ok = False
            image.error = f"too_small:{image.size_bytes}"
    result.image = image

    result.status, result.fault = classify(meta, image, thresholds)
    return result


def classify(meta: ProbeOutcome, image: ProbeOutcome, thresholds):
    meta_status = (
        status_from_seconds(meta.seconds, thresholds.meta_warn_sec, thresholds.meta_fail_sec)
        if meta.ok
        else VYPADEK
    )
    image_status = (
        status_from_seconds(image.seconds, thresholds.image_warn_sec, thresholds.image_fail_sec)
        if image.ok
        else VYPADEK
    )
    status = worse_of(meta_status, image_status)

    if not meta.ok:
        fault = FAULT_TIMEOUT if meta.error == "timeout" else FAULT_SOURCE_BACKEND
    elif not image.ok:
        fault = FAULT_TIMEOUT if image.error == "timeout" else FAULT_IMAGESERVER
    elif image_status != OK and worse_of(image_status, meta_status) == image_status:
        fault = FAULT_SLOW_IMAGESERVER
    elif meta_status != OK:
        fault = FAULT_SLOW_BACKEND
    else:
        fault = FAULT_NONE

    if status == OK:
        fault = FAULT_NONE
    return status, fault


async def probe_shell(client: httpx.AsyncClient, shell: ShellConfig) -> ShellResult:
    result = ShellResult(ts=time.time())

    home, _, _ = await _timed_get(client, shell.home_url)
    result.home_http = home

    if not shell.search_api_url:
        result.index = ProbeOutcome(ok=True)
        result.status = compose_shell_status(home.ok, True)
        return result

    index, _, body = await _timed_get(client, shell.search_api_url)
    result.index = index
    if index.ok and shell.search_results_json_path:
        try:
            payload = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            index.ok = False
            index.error = "invalid_json"
        else:
            found = _dig(payload, shell.search_results_json_path)
            result.results = found if isinstance(found, int) else None
            if result.results is None or result.results < shell.search_min_results:
                index.ok = False
                index.error = f"too_few_results:{result.results}"

    result.status = compose_shell_status(home.ok, index.ok)
    return result


def compose_shell_status(
    home_http_ok: bool,
    index_ok: bool,
    search_api_status: Optional[str] = None,
    browser_home_status: Optional[str] = None,
    browser_search_status: Optional[str] = None,
) -> str:
    statuses = [OK if home_http_ok else VYPADEK, OK if index_ok else VYPADEK]
    statuses.extend(
        status
        for status in (search_api_status, browser_home_status, browser_search_status)
        if status is not None
    )
    return max(statuses, key=lambda status: {UNKNOWN: -1, OK: 0, MOZNY_PROBLEM: 1, VYPADEK: 2}.get(status, -1))


def portal_search_term(term: str) -> str:
    return " AND ".join(term.strip().lower().split())


def strip_diacritics(value: str) -> str:
    return "".join(
        char
        for char in unicodedata.normalize("NFD", value)
        if unicodedata.category(char) != "Mn"
    )


def build_search_request(template, term: str) -> str:
    tokens = term.strip().lower().split()
    normalized = " AND ".join(tokens)
    plain = " AND ".join(strip_diacritics(token) for token in tokens)
    query = template.q_template.replace("{term}", normalized).replace("{ascii_term}", plain)
    params = [
        ("fq", template.fq),
        ("q", query),
        ("wt", template.wt),
        ("fl", template.fl),
        ("facet", str(template.facet).lower()),
        ("facet.mincount", str(template.facet_mincount)),
    ]
    params.extend(("facet.field", field) for field in template.facet_fields)
    params.extend(
        [
            ("facet.threads", str(template.facet_threads)),
            ("sort", template.sort),
            ("start", str(template.start)),
            ("rows", str(template.rows)),
        ]
    )
    return f"{template.url}?{urlencode(params, quote_via=quote)}"


async def probe_search_api(
    client: httpx.AsyncClient, shell: ShellConfig, term: str
) -> SearchApiResult:
    result = SearchApiResult(ts=time.time(), term=term)
    template = shell.search_request_template
    if template is None:
        result.outcome.error = "missing_search_request_template"
        return result

    outcome, _, body = await _timed_get(client, build_search_request(template, term))
    result.outcome = outcome
    if outcome.ok:
        try:
            payload = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            outcome.ok = False
            outcome.error = "invalid_json"
        else:
            found = _dig(payload, "response.numFound")
            result.results = found if isinstance(found, int) else None
            if result.results is None or result.results < 1:
                outcome.ok = False
                outcome.error = f"no_results:{result.results}"

    thresholds = shell.thresholds
    result.status = (
        status_from_seconds(outcome.seconds, thresholds.search_warn_sec, thresholds.search_fail_sec)
        if outcome.ok
        else VYPADEK
    )
    return result


def parse_facet(payload, field: str) -> dict:
    fields = _dig(payload, "facet_counts.facet_fields")
    raw = fields.get(field) if isinstance(fields, dict) else None
    if not isinstance(raw, list):
        return {}
    return {
        raw[i]: raw[i + 1]
        for i in range(0, len(raw) - 1, 2)
        if isinstance(raw[i], str) and isinstance(raw[i + 1], int)
    }


async def probe_index(client: httpx.AsyncClient, url: str, field: str) -> IndexResult:
    result = IndexResult(ts=time.time())
    outcome, _, body = await _timed_get(client, url)
    result.seconds = outcome.seconds
    if not outcome.ok:
        result.error = outcome.error
        return result
    try:
        payload = json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        result.error = "invalid_json"
        return result

    counts = parse_facet(payload, field)
    if not counts:
        result.error = f"no_facet:{field}"
        return result
    result.counts = counts
    total = _dig(payload, "response.numFound")
    result.total = total if isinstance(total, int) else None
    result.ok = True
    return result


def classify_index(count: Optional[int], reference: Optional[int], collapse_ratio: float) -> str:
    if count is None:
        return UNKNOWN
    if count <= 0:
        return VYPADEK
    if reference and count < reference * collapse_ratio:
        return MOZNY_PROBLEM
    return OK


def probe_headers() -> dict:
    headers = {"User-Agent": settings.PROBE_USER_AGENT}
    if settings.PROBE_FROM:
        headers["From"] = settings.PROBE_FROM
    return headers


def make_client(connect_timeout: float, read_timeout: float, max_connections: int) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(
            connect=connect_timeout, read=read_timeout, write=connect_timeout, pool=2.0
        ),
        limits=httpx.Limits(max_connections=max_connections),
        follow_redirects=True,
        headers=probe_headers(),
    )


async def probe_all(client, libraries, shell, deadline: float, max_concurrency: int):
    semaphore = asyncio.Semaphore(max_concurrency)

    async def guarded(coro_factory, on_timeout):
        async with semaphore:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return on_timeout()
            try:
                return await asyncio.wait_for(coro_factory(), timeout=remaining)
            except asyncio.TimeoutError:
                return on_timeout()
            except Exception as exc:
                result = on_timeout()
                _mark_error(result, type(exc).__name__)
                return result

    def library_timeout(lib):
        return lambda: FastResult(
            ts=time.time(),
            metadata=ProbeOutcome(error="deadline"),
            image=ProbeOutcome(error="deadline"),
            status=VYPADEK,
            fault=FAULT_TIMEOUT,
        )

    def shell_timeout():
        return ShellResult(
            ts=time.time(),
            home_http=ProbeOutcome(error="deadline"),
            index=ProbeOutcome(error="deadline"),
            status=VYPADEK,
        )

    library_tasks = [
        guarded(lambda lib=lib: probe_library(client, lib), library_timeout(lib))
        for lib in libraries
    ]
    shell_task = guarded(lambda: probe_shell(client, shell), shell_timeout)
    gathered = await asyncio.gather(*library_tasks, shell_task)
    return list(zip(libraries, gathered[:-1])), gathered[-1]


def _mark_error(result, message: str) -> None:
    for outcome in (getattr(result, "metadata", None), getattr(result, "image", None),
                    getattr(result, "home_http", None), getattr(result, "index", None)):
        if outcome is not None and outcome.error is None:
            outcome.error = message
