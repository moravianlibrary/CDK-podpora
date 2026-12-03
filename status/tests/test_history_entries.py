import time

from app.payload import series_payload
from app.probes import FastResult, ProbeOutcome, ShellResult
from app.scheduler import _library_entry, _shell_entry
from app.state import EntityState, VisualResult
from app.statuses import OK


class Cfg:
    id = "mzk"
    label = "MZK"
    tier = "major"
    weight = 2.0
    enabled = True


def fast(seconds=0.1):
    return FastResult(
        ts=time.time(),
        metadata=ProbeOutcome(ok=True, seconds=seconds),
        image=ProbeOutcome(ok=True, seconds=seconds),
        status=OK,
        fault="none",
    )


def shell_fast():
    result = ShellResult(ts=time.time(), status=OK)
    result.home_http = ProbeOutcome(ok=True, seconds=0.1)
    result.index = ProbeOutcome(ok=True, seconds=0.1)
    result.results = 10
    return result


def test_probe_values_are_always_recorded():
    entry = _library_entry(EntityState(config=Cfg()), fast(0.42))
    assert entry["metadata"] == 0.42
    assert entry["image"] == 0.42


def test_render_is_recorded_once_the_visual_result_arrives():
    state = EntityState(config=Cfg())

    assert "render" not in _library_entry(state, fast())

    state.visual = VisualResult(ts=time.time(), t1=1.0, t2=2.5, status=OK)
    entry = _library_entry(state, fast())
    assert entry["render"] == 2.5
    assert entry["renderStatus"] == OK


def test_a_render_value_is_not_repeated_across_ticks():
    state = EntityState(config=Cfg())
    state.visual = VisualResult(ts=100.0, t1=1.0, t2=2.5, status=OK)

    first = _library_entry(state, fast())
    rest = [_library_entry(state, fast()) for _ in range(5)]

    assert first["render"] == 2.5
    assert all("render" not in e for e in rest)


def test_a_new_measurement_is_recorded_again():
    state = EntityState(config=Cfg())
    state.visual = VisualResult(ts=100.0, t2=2.5, status=OK)
    _library_entry(state, fast())
    state.visual = VisualResult(ts=200.0, t2=3.5, status=OK)
    assert _library_entry(state, fast())["render"] == 3.5


def test_the_shell_records_its_render_too():
    state = EntityState(config=Cfg())
    state.visual = VisualResult(ts=100.0, t2=1.5, status=OK)
    assert _shell_entry(state, shell_fast())["render"] == 1.5


def test_the_render_series_reaches_the_chart():
    state = EntityState(config=Cfg())
    entries = []
    for i in range(6):
        if i == 2:
            state.visual = VisualResult(ts=100.0 + i, t2=2.5, status=OK)
        entries.append(_library_entry(state, fast()))

    series = series_payload(entries, "render", None)
    values = [p["v"] for p in series["points"] if p["v"] is not None]
    assert values == [2.5]
    assert series["sparse"] is True

    dense = series_payload(entries, "image", None)
    assert len([p for p in dense["points"] if p["v"] is not None]) == 6
