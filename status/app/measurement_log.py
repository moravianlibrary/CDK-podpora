import datetime
import gzip
import json
import os
import re
import threading
from collections import Counter, deque
from typing import Dict, Iterator, List, Optional

MEASUREMENT_FILE_RE = re.compile(r"^cdk_measurements_(\d{4}-\d{2}-\d{2})\.jsonl(\.gz)?$")

KIND_LIBRARY = "lib"
KIND_VISUAL = "vis"
KIND_SHELL = "shell"
KIND_AGGREGATE = "agg"
KIND_EVENT = "ev"

EVENT_BOOT = "boot"
DEFAULT_UPTIME_BUCKET_MS = 30 * 60 * 1000
DEFAULT_UPTIME_BUCKET_COUNT = 48


def _now_iso() -> str:
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def read_lines_reverse(path: str, block_size: int = 65536) -> Iterator[str]:
    opener = gzip.open if path.endswith(".gz") else open

    if path.endswith(".gz"):
        with opener(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in reversed(f.read().splitlines()):
                if line:
                    yield line
        return

    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        position = f.tell()
        carry = b""
        while position > 0:
            read_size = min(block_size, position)
            position -= read_size
            f.seek(position)
            chunk = f.read(read_size) + carry
            parts = chunk.split(b"\n")
            carry = parts.pop(0)
            for raw in reversed(parts):
                if raw.strip():
                    yield raw.decode("utf-8", errors="replace")
        if carry.strip():
            yield carry.decode("utf-8", errors="replace")


class MeasurementLog:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self._lock = threading.Lock()
        os.makedirs(self.data_dir, exist_ok=True)

    def _measurement_path(self, date_str: Optional[str] = None) -> str:
        date_str = date_str or datetime.datetime.now().strftime("%Y-%m-%d")
        return os.path.join(self.data_dir, f"cdk_measurements_{date_str}.jsonl")

    def _diagnostic_path(self) -> str:
        date_str = datetime.datetime.now().strftime("%Y-%m-%d")
        return os.path.join(self.data_dir, f"cdk_{date_str}.log")

    def write(self, record: dict) -> None:
        record.setdefault("t", _now_iso())
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            with open(self._measurement_path(), "a", encoding="utf-8") as f:
                f.write(line + "\n")

    def write_many(self, records: List[dict]) -> None:
        if not records:
            return
        stamp = _now_iso()
        lines = []
        for record in records:
            record.setdefault("t", stamp)
            lines.append(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
        with self._lock:
            with open(self._measurement_path(), "a", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")

    def event(self, name: str, **extra) -> None:
        self.write({"k": KIND_EVENT, "ev": name, **extra})

    def diagnostic(self, message: str) -> None:
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with self._lock:
            with open(self._diagnostic_path(), "a", encoding="utf-8") as f:
                f.write(f"[{stamp}] {message}\n")

    def measurement_files(self) -> List[str]:
        try:
            names = os.listdir(self.data_dir)
        except FileNotFoundError:
            return []
        dated = []
        for name in names:
            match = MEASUREMENT_FILE_RE.match(name)
            if match:
                dated.append((match.group(1), os.path.join(self.data_dir, name)))
        dated.sort(reverse=True)
        return [path for _, path in dated]

    def prune(self, retention_days: int, gzip_after_days: int) -> None:
        today = datetime.date.today()
        for name in os.listdir(self.data_dir):
            match = MEASUREMENT_FILE_RE.match(name)
            if not match:
                continue
            path = os.path.join(self.data_dir, name)
            age = (today - datetime.date.fromisoformat(match.group(1))).days
            if age > retention_days:
                os.remove(path)
            elif age > gzip_after_days and not name.endswith(".gz"):
                with open(path, "rb") as src, gzip.open(path + ".gz", "wb") as dst:
                    dst.writelines(src)
                os.remove(path)


def _parse_ts(value: str) -> Optional[datetime.datetime]:
    try:
        return datetime.datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


class ReplayResult:
    def __init__(self):
        self.libraries: Dict[str, deque] = {}
        self.aggregate: deque = deque()
        self.shell: deque = deque()
        self.uptime: Dict[str, "UptimeAccumulator"] = {}
        self.boots: List[datetime.datetime] = []
        self.parse_errors = 0


class UptimeAccumulator:
    def __init__(self, bucket_ms: int = DEFAULT_UPTIME_BUCKET_MS, bucket_count: int = DEFAULT_UPTIME_BUCKET_COUNT):
        self.bucket_ms = bucket_ms
        self.bucket_count = bucket_count
        self._buckets: Dict[int, dict] = {}

    def add(self, entry: dict) -> None:
        if entry.get("gap"):
            return
        ts = _parse_ts(entry.get("timestamp"))
        if ts is None:
            return
        timestamp_ms = int(ts.timestamp() * 1000)
        start_ms = timestamp_ms - (timestamp_ms % self.bucket_ms)
        bucket = self._buckets.setdefault(
            start_ms,
            {"samples": 0, "statuses": Counter(), "first": timestamp_ms, "sums": {}, "counts": {}},
        )
        bucket["samples"] += 1
        bucket["statuses"][entry.get("rawStatus", entry.get("status", "UNKNOWN"))] += 1
        bucket["first"] = min(bucket["first"], timestamp_ms)
        for key, value in entry.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                bucket["sums"][key] = bucket["sums"].get(key, 0.0) + value
                bucket["counts"][key] = bucket["counts"].get(key, 0) + 1

    def prune(self, now_ms: Optional[int] = None) -> None:
        if now_ms is None:
            now_ms = int(datetime.datetime.now().timestamp() * 1000)
        end_ms = now_ms - (now_ms % self.bucket_ms) + self.bucket_ms
        first_ms = end_ms - self.bucket_count * self.bucket_ms
        self._buckets = {start: bucket for start, bucket in self._buckets.items() if first_ms <= start < end_ms}

    def payload(self, metric_key: str, now_ms: Optional[int] = None) -> dict:
        from app.statuses import UNKNOWN, VYPADEK, worse_of

        if now_ms is None:
            now_ms = int(datetime.datetime.now().timestamp() * 1000)
        end_ms = now_ms - (now_ms % self.bucket_ms) + self.bucket_ms
        first_ms = end_ms - self.bucket_count * self.bucket_ms
        buckets = []
        sample_count = 0
        up_count = 0
        oldest_sample = None
        for index in range(self.bucket_count):
            start_ms = first_ms + index * self.bucket_ms
            source = self._buckets.get(start_ms)
            item = {"t": start_ms, "status": UNKNOWN, "samples": 0, "value": None}
            if source is not None:
                count = source["samples"]
                item["samples"] = count
                threshold = min(3, count)
                candidates = [
                    status
                    for status, occurrences in source["statuses"].items()
                    if occurrences >= threshold
                ]
                if candidates:
                    status = candidates[0]
                    for candidate in candidates[1:]:
                        status = worse_of(status, candidate)
                    item["status"] = status
                value_count = source["counts"].get(metric_key, 0)
                if value_count:
                    item["value"] = round(source["sums"][metric_key] / value_count, 2)
                sample_count += count
                up_count += count - source["statuses"].get(VYPADEK, 0)
                oldest_sample = source["first"] if oldest_sample is None else min(oldest_sample, source["first"])
            buckets.append(item)
        since = (
            datetime.datetime.fromtimestamp(oldest_sample / 1000).replace(microsecond=0).isoformat()
            if oldest_sample is not None
            else None
        )
        return {
            "bucketMs": self.bucket_ms,
            "windowMs": self.bucket_ms * self.bucket_count,
            "buckets": buckets,
            "since": since,
            "uptimePct": round(up_count / sample_count * 100, 1) if sample_count else None,
        }


def replay(
    log: MeasurementLog,
    library_ids: List[str],
    max_entries: int = 720,
    max_gap_seconds: int = 30 * 60,
    uptime_bucket_ms: int = DEFAULT_UPTIME_BUCKET_MS,
    uptime_bucket_count: int = DEFAULT_UPTIME_BUCKET_COUNT,
    now_ms: Optional[int] = None,
) -> ReplayResult:
    result = ReplayResult()
    for lib_id in library_ids:
        result.libraries[lib_id] = deque(maxlen=max_entries)
        result.uptime[lib_id] = UptimeAccumulator(uptime_bucket_ms, uptime_bucket_count)
    result.uptime["__shell__"] = UptimeAccumulator(uptime_bucket_ms, uptime_bucket_count)
    wanted = set(library_ids)
    visual_pending: Dict[str, dict] = {}
    if now_ms is None:
        now_ms = int(datetime.datetime.now().timestamp() * 1000)
    window_end_ms = now_ms - (now_ms % uptime_bucket_ms) + uptime_bucket_ms
    first_uptime_ms = window_end_ms - uptime_bucket_count * uptime_bucket_ms
    first_uptime_date = datetime.datetime.fromtimestamp(first_uptime_ms / 1000).date().isoformat()

    def full(series: deque) -> bool:
        return len(series) >= max_entries

    def histories_full() -> bool:
        return (
            all(full(series) for series in result.libraries.values())
            and full(result.aggregate)
            and full(result.shell)
            and bool(result.libraries)
        )

    for path in log.measurement_files():
        file_date = os.path.basename(path)[len("cdk_measurements_") : len("cdk_measurements_") + 10]
        if file_date < first_uptime_date and histories_full():
            break
        for line in read_lines_reverse(path):
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                result.parse_errors += 1
                continue

            kind = record.get("k")
            ts = _parse_ts(record.get("t", ""))
            if ts is None:
                result.parse_errors += 1
                continue
            timestamp_ms = int(ts.timestamp() * 1000)
            in_uptime_window = timestamp_ms >= first_uptime_ms
            if not in_uptime_window and histories_full():
                break

            if kind == KIND_EVENT:
                if record.get("ev") == EVENT_BOOT:
                    result.boots.append(ts)
                continue

            if kind == KIND_LIBRARY:
                lib_id = record.get("lib")
                if lib_id not in wanted:
                    continue
                entry = {
                    "timestamp": ts.isoformat(),
                    "status": record.get("st", "UNKNOWN"),
                    "rawStatus": record.get("raw", record.get("st", "UNKNOWN")),
                    "metadata": record.get("m"),
                    "image": record.get("i"),
                    "fault": record.get("f", "unknown"),
                    "gap": False,
                    "gap_duration_seconds": 0,
                }
                if in_uptime_window:
                    result.uptime[lib_id].add(entry)
                if full(result.libraries[lib_id]):
                    continue
                visual = visual_pending.pop(lib_id, None)
                if visual is not None:
                    entry["render"] = visual.get("t2")
                    entry["renderStatus"] = visual.get("st")
                result.libraries[lib_id].appendleft(entry)

            elif kind == KIND_VISUAL:
                lib_id = record.get("lib")
                if lib_id in wanted:
                    visual_pending[lib_id] = record

            elif kind == KIND_SHELL:
                shell_entry = {
                    "timestamp": ts.isoformat(),
                    "status": record.get("st", "UNKNOWN"),
                    "rawStatus": record.get("raw", record.get("st", "UNKNOWN")),
                    "results": record.get("n"),
                    "searchTerm": record.get("searchTerm"),
                    "searchApiTerm": record.get("searchApiTerm"),
                    "gap": False,
                    "gap_duration_seconds": 0,
                }
                if "homeHttp" in record:
                    shell_entry["homeHttp"] = record["homeHttp"]
                elif "home" in record:
                    shell_entry["homeHttp"] = record["home"]
                for key in ("browserHome", "browserSearch", "searchApi"):
                    target = {"browserHome": "home", "browserSearch": "search"}.get(key, key)
                    if key in record:
                        shell_entry[target] = record[key]
                    for suffix in ("Status", "Error", "Http"):
                        field = f"{key}{suffix}"
                        if field in record:
                            shell_entry[f"{target}{suffix}"] = record[field]
                for suffix in ("Status", "Error", "Code"):
                    field = f"homeHttp{suffix}"
                    if field in record:
                        shell_entry[field] = record[field]
                if in_uptime_window:
                    result.uptime["__shell__"].add(shell_entry)
                if full(result.shell):
                    continue
                result.shell.appendleft(shell_entry)

            elif kind == KIND_AGGREGATE:
                if full(result.aggregate):
                    continue
                result.aggregate.appendleft(
                    {
                        "timestamp": ts.isoformat(),
                        "status": record.get("st", "UNKNOWN"),
                        "ratio": record.get("r"),
                        "downWeight": record.get("down"),
                        "totalWeight": record.get("total"),
                        "gap": False,
                        "gap_duration_seconds": 0,
                    }
                )

    for lib_id, series in result.libraries.items():
        result.libraries[lib_id] = insert_gaps(series, max_gap_seconds, series.maxlen)
    result.aggregate = insert_gaps(result.aggregate, max_gap_seconds)
    result.shell = insert_gaps(result.shell, max_gap_seconds)
    return result


def insert_gaps(series, max_gap_seconds: int, maxlen: Optional[int] = None) -> deque:
    entries = list(series)
    out: List[dict] = []
    previous: Optional[datetime.datetime] = None

    for entry in entries:
        current = _parse_ts(entry["timestamp"])
        if previous is not None and current is not None:
            elapsed = (current - previous).total_seconds()
            if elapsed > max_gap_seconds:
                out.append(
                    {
                        "timestamp": previous.isoformat(),
                        "status": "GAP",
                        "gap": True,
                        "gap_duration_seconds": int(elapsed),
                    }
                )
        out.append(entry)
        if current is not None:
            previous = current

    return deque(out, maxlen=maxlen) if maxlen else deque(out)


def bucket_uptime(entries, metric_key: str, bucket_ms: int, bucket_count: int, now_ms=None):
    accumulator = UptimeAccumulator(bucket_ms, bucket_count)
    for entry in entries:
        accumulator.add(entry)
    return accumulator.payload(metric_key, now_ms)["buckets"]
