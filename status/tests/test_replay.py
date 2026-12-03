import datetime
import json
import os

import pytest

from app.measurement_log import (
    MeasurementLog,
    UptimeAccumulator,
    bucket_uptime,
    insert_gaps,
    read_lines_reverse,
    replay,
)
from app.statuses import MOZNY_PROBLEM, OK, UNKNOWN, VYPADEK


def write_log(tmp_path, date_str, records):
    path = tmp_path / f"cdk_measurements_{date_str}.jsonl"
    with open(path, "w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path


def lib_record(ts, lib="mzk", status=OK, meta=1.0, image=2.0, fault="none"):
    return {"t": ts, "k": "lib", "lib": lib, "raw": status, "st": status,
            "m": meta, "i": image, "f": fault}


def test_reverse_reader_yields_lines_newest_first(tmp_path):
    path = tmp_path / "sample.txt"
    path.write_text("one\ntwo\nthree\n", encoding="utf-8")
    assert list(read_lines_reverse(str(path))) == ["three", "two", "one"]


def test_reverse_reader_survives_small_blocks(tmp_path):
    path = tmp_path / "sample.txt"
    lines = [f"line-{i}" for i in range(500)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert list(read_lines_reverse(str(path), block_size=7)) == list(reversed(lines))


def test_reverse_reader_handles_missing_trailing_newline(tmp_path):
    path = tmp_path / "sample.txt"
    path.write_text("a\nb", encoding="utf-8")
    assert list(read_lines_reverse(str(path))) == ["b", "a"]


def test_reverse_reader_preserves_utf8_across_block_boundaries(tmp_path):
    path = tmp_path / "czech.txt"
    lines = [f"MOŽNÝ PROBLÉM VÝPADEK Příliš žluťoučký kůň {i}" for i in range(200)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for block in (5, 13, 64, 65536):
        assert list(read_lines_reverse(str(path), block_size=block)) == list(reversed(lines))


def test_replay_reconstructs_series_in_chronological_order(tmp_path):
    write_log(tmp_path, "2026-08-27", [
        lib_record("2026-08-27T10:00:00"),
        lib_record("2026-08-27T10:00:10", status=MOZNY_PROBLEM),
        {"t": "2026-08-27T10:00:10", "k": "agg", "st": OK, "r": 0.0, "down": 0.0, "total": 8.0},
        {"t": "2026-08-27T10:00:10", "k": "shell", "st": OK, "home": 0.9, "search": 1.4, "n": 10},
    ])
    log = MeasurementLog(str(tmp_path))
    result = replay(log, ["mzk"])

    series = list(result.libraries["mzk"])
    assert [e["timestamp"] for e in series] == [
        "2026-08-27T10:00:00",
        "2026-08-27T10:00:10",
    ]
    assert series[1]["status"] == MOZNY_PROBLEM
    assert len(result.aggregate) == 1
    assert len(result.shell) == 1
    assert result.parse_errors == 0


def test_replay_spans_multiple_days_newest_first(tmp_path):
    write_log(tmp_path, "2026-08-26", [lib_record("2026-08-26T23:59:50")])
    write_log(tmp_path, "2026-08-27", [lib_record("2026-08-27T00:00:00")])
    log = MeasurementLog(str(tmp_path))
    series = list(replay(log, ["mzk"]).libraries["mzk"])
    assert [e["timestamp"] for e in series] == [
        "2026-08-26T23:59:50",
        "2026-08-27T00:00:00",
    ]


def test_replay_inserts_a_gap_entry(tmp_path):
    write_log(tmp_path, "2026-08-27", [
        lib_record("2026-08-27T10:00:00"),
        lib_record("2026-08-27T10:45:00"),
    ])
    log = MeasurementLog(str(tmp_path))
    series = list(replay(log, ["mzk"]).libraries["mzk"])
    assert len(series) == 3
    gap = series[1]
    assert gap["gap"] is True
    assert gap["status"] == "GAP"
    assert gap["gap_duration_seconds"] == 45 * 60


def test_replay_does_not_insert_a_gap_below_the_threshold(tmp_path):
    write_log(tmp_path, "2026-08-27", [
        lib_record("2026-08-27T10:00:00"),
        lib_record("2026-08-27T10:20:00"),
    ])
    log = MeasurementLog(str(tmp_path))
    series = list(replay(log, ["mzk"]).libraries["mzk"])
    assert all(not e["gap"] for e in series)


def test_replay_attaches_the_visual_result_to_the_preceding_library_entry(tmp_path):
    write_log(tmp_path, "2026-08-27", [
        lib_record("2026-08-27T10:00:00"),
        {"t": "2026-08-27T10:00:05", "k": "vis", "lib": "mzk", "t1": 1.9, "t2": 3.4,
         "st": OK, "out": "ok"},
        lib_record("2026-08-27T10:00:10"),
    ])
    log = MeasurementLog(str(tmp_path))
    series = list(replay(log, ["mzk"]).libraries["mzk"])
    assert series[0].get("render") == 3.4
    assert "render" not in series[1]


def test_replay_ignores_libraries_not_in_the_registry(tmp_path):
    write_log(tmp_path, "2026-08-27", [
        lib_record("2026-08-27T10:00:00", lib="mzk"),
        lib_record("2026-08-27T10:00:00", lib="retired_one"),
    ])
    log = MeasurementLog(str(tmp_path))
    result = replay(log, ["mzk"])
    assert set(result.libraries) == {"mzk"}


def test_replay_respects_max_entries(tmp_path):
    base = datetime.datetime(2026, 8, 27, 10, 0, 0)
    records = [
        lib_record((base + datetime.timedelta(seconds=10 * i)).isoformat())
        for i in range(50)
    ]
    write_log(tmp_path, "2026-08-27", records)
    log = MeasurementLog(str(tmp_path))
    series = list(replay(log, ["mzk"], max_entries=10).libraries["mzk"])
    assert len(series) == 10
    assert series[-1]["timestamp"] == records[-1]["t"]


def test_replay_counts_malformed_lines_without_crashing(tmp_path):
    path = tmp_path / "cdk_measurements_2026-08-27.jsonl"
    path.write_text(
        json.dumps(lib_record("2026-08-27T10:00:00")) + "\n{ broken\n",
        encoding="utf-8",
    )
    log = MeasurementLog(str(tmp_path))
    result = replay(log, ["mzk"])
    assert result.parse_errors == 1
    assert len(result.libraries["mzk"]) == 1


def test_replay_records_boot_events(tmp_path):
    write_log(tmp_path, "2026-08-27", [
        lib_record("2026-08-27T10:00:00"),
        {"t": "2026-08-27T10:30:00", "k": "ev", "ev": "boot"},
        lib_record("2026-08-27T10:30:05"),
    ])
    log = MeasurementLog(str(tmp_path))
    result = replay(log, ["mzk"])
    assert [b.isoformat() for b in result.boots] == ["2026-08-27T10:30:00"]


def test_writer_and_replay_round_trip(tmp_path):
    log = MeasurementLog(str(tmp_path))
    log.event("boot")
    log.write_many([
        {"k": "lib", "lib": "mzk", "raw": OK, "st": OK, "m": 1.0, "i": 2.0, "f": "none"},
        {"k": "agg", "st": OK, "r": 0.0, "down": 0.0, "total": 8.0},
    ])
    result = replay(log, ["mzk"])
    assert len(result.libraries["mzk"]) == 1
    assert len(result.aggregate) == 1
    assert result.boots


def test_diagnostic_log_is_a_separate_file(tmp_path):
    log = MeasurementLog(str(tmp_path))
    log.diagnostic("hello")
    log.write({"k": "lib", "lib": "mzk", "st": OK})
    names = sorted(os.listdir(tmp_path))
    assert len(names) == 2
    assert any(n.startswith("cdk_measurements_") for n in names)
    assert any(n.startswith("cdk_2") and n.endswith(".log") for n in names)
    assert len(replay(log, ["mzk"]).libraries["mzk"]) == 1


def test_prune_gzips_and_deletes_by_age(tmp_path):
    today = datetime.date.today()
    old = (today - datetime.timedelta(days=100)).isoformat()
    mid = (today - datetime.timedelta(days=10)).isoformat()
    fresh = today.isoformat()
    for date_str in (old, mid, fresh):
        write_log(tmp_path, date_str, [lib_record(f"{date_str}T10:00:00")])

    log = MeasurementLog(str(tmp_path))
    log.prune(retention_days=90, gzip_after_days=3)
    names = set(os.listdir(tmp_path))
    assert f"cdk_measurements_{old}.jsonl" not in names
    assert f"cdk_measurements_{mid}.jsonl.gz" in names
    assert f"cdk_measurements_{fresh}.jsonl" in names


def test_replay_reads_gzipped_files(tmp_path):
    today = datetime.date.today()
    old = (today - datetime.timedelta(days=10)).isoformat()
    write_log(tmp_path, old, [lib_record(f"{old}T10:00:00")])
    log = MeasurementLog(str(tmp_path))
    log.prune(retention_days=90, gzip_after_days=3)
    assert len(replay(log, ["mzk"]).libraries["mzk"]) == 1


def test_insert_gaps_is_a_noop_on_an_empty_series():
    assert list(insert_gaps([], 1800)) == []


def test_bucket_uptime_averages_and_suppresses_statuses_below_min_occurrences():
    now_ms = 1_700_000_000_000
    bucket_ms = 300_000
    base = datetime.datetime.fromtimestamp((now_ms - bucket_ms) / 1000)
    entries = [
        {"timestamp": (base + datetime.timedelta(seconds=s)).isoformat(),
         "status": status, "image": value}
        for s, status, value in [(10, OK, 1.0), (20, MOZNY_PROBLEM, 3.0), (30, OK, 2.0)]
    ]
    buckets = bucket_uptime(entries, "image", bucket_ms, 4, now_ms=now_ms)
    assert len(buckets) == 4
    filled = [b for b in buckets if b["samples"]]
    assert len(filled) == 1
    assert filled[0]["samples"] == 3
    assert filled[0]["value"] == pytest.approx(2.0)
    assert filled[0]["status"] == UNKNOWN


def test_bucket_uptime_marks_empty_buckets_unknown():
    buckets = bucket_uptime([], "image", 300_000, 5, now_ms=1_700_000_000_000)
    assert all(b["status"] == UNKNOWN and b["samples"] == 0 and b["value"] is None for b in buckets)


def test_bucket_uptime_ignores_gap_entries():
    now_ms = 1_700_000_000_000
    entries = [{"timestamp": datetime.datetime.fromtimestamp(now_ms / 1000).isoformat(),
                "status": "GAP", "gap": True}]
    buckets = bucket_uptime(entries, "image", 300_000, 4, now_ms=now_ms)
    assert all(b["samples"] == 0 for b in buckets)


def test_bucket_uptime_worst_status_wins():
    now_ms = 1_700_000_000_000
    base = datetime.datetime.fromtimestamp((now_ms - 300_000) / 1000)
    entries = [
        {"timestamp": (base + datetime.timedelta(seconds=s)).isoformat(), "status": status}
        for s, status in [(1, OK), (2, VYPADEK), (3, OK), (4, VYPADEK), (5, OK), (6, VYPADEK)]
    ]
    buckets = bucket_uptime(entries, "image", 300_000, 3, now_ms=now_ms)
    assert [b["status"] for b in buckets if b["samples"]] == [VYPADEK]


def test_incremental_uptime_uses_raw_status_min_occurrence_since_and_percentage():
    now_ms = 1_700_000_000_000
    bucket_ms = 300_000
    current_bucket = now_ms - now_ms % bucket_ms
    base = datetime.datetime.fromtimestamp(current_bucket / 1000)
    entries = [
        {
            "timestamp": (base + datetime.timedelta(seconds=index + 1)).isoformat(),
            "status": OK,
            "rawStatus": raw,
            "image": float(index + 1),
        }
        for index, raw in enumerate([OK, OK, OK, VYPADEK])
    ]
    accumulator = UptimeAccumulator(bucket_ms, 4)
    for entry in entries:
        accumulator.add(entry)

    uptime = accumulator.payload("image", now_ms=now_ms)
    current = uptime["buckets"][-1]
    assert uptime["bucketMs"] == bucket_ms
    assert uptime["windowMs"] == bucket_ms * 4
    assert len(uptime["buckets"]) == 4
    assert current["samples"] == 4
    assert current["status"] == OK
    assert current["value"] == 2.5
    assert uptime["since"] == entries[0]["timestamp"]
    assert uptime["uptimePct"] == 75.0


def test_incremental_uptime_empty_window_has_null_since_and_percentage():
    uptime = UptimeAccumulator(300_000, 4).payload("image", now_ms=1_700_000_000_000)
    assert uptime["since"] is None
    assert uptime["uptimePct"] is None


def test_replay_restores_raw_shell_status_and_supports_old_shell_lines(tmp_path):
    now = datetime.datetime.now().replace(microsecond=0)
    old_ts = now - datetime.timedelta(seconds=20)
    new_ts = now - datetime.timedelta(seconds=10)
    write_log(tmp_path, now.date().isoformat(), [
        {
            "t": old_ts.isoformat(),
            "k": "shell",
            "st": OK,
            "home": 0.9,
            "search": 0.03,
            "n": 10,
        },
        {
            "t": new_ts.isoformat(),
            "k": "shell",
            "st": MOZNY_PROBLEM,
            "raw": VYPADEK,
            "browserHome": 1.2,
            "browserHomeStatus": OK,
            "browserSearch": 4.5,
            "browserSearchStatus": MOZNY_PROBLEM,
            "searchTerm": "Babička",
            "searchApi": 3.2,
            "searchApiStatus": OK,
            "searchApiTerm": "Máchův Máj",
            "n": 20,
        },
    ])
    result = replay(
        MeasurementLog(str(tmp_path)),
        [],
        now_ms=int(now.timestamp() * 1000),
    )
    entries = list(result.shell)
    assert entries[0]["rawStatus"] == OK
    assert entries[0]["homeHttp"] == 0.9
    assert "home" not in entries[0]
    assert "search" not in entries[0]
    assert entries[1]["rawStatus"] == VYPADEK
    assert entries[1]["home"] == 1.2
    assert entries[1]["search"] == 4.5
    assert entries[1]["homeStatus"] == OK
    assert entries[1]["searchTerm"] == "Babička"
    assert entries[1]["searchApi"] == 3.2
    assert entries[1]["searchApiTerm"] == "Máchův Máj"
