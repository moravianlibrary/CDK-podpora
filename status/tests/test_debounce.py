from app.statuses import (
    MOZNY_PROBLEM,
    OK,
    UNKNOWN,
    VYPADEK,
    AggregateConfirmer,
    StatusDebouncer,
    status_from_seconds,
    worse_of,
)


def feed_many(deb, status, times):
    last = None
    for _ in range(times):
        last = deb.feed(status)
    return last


def test_vypadek_confirms_after_three_readings():
    deb = StatusDebouncer(initial=OK)
    assert deb.feed(VYPADEK) == (OK, None)
    assert deb.feed(VYPADEK) == (OK, None)
    official, transition = deb.feed(VYPADEK)
    assert official == VYPADEK
    assert transition == (OK, VYPADEK)


def test_recovery_needs_ten_readings():
    deb = StatusDebouncer(initial=VYPADEK)
    for _ in range(9):
        official, transition = deb.feed(OK)
        assert official == VYPADEK
        assert transition is None
    official, transition = deb.feed(OK)
    assert official == OK
    assert transition == (VYPADEK, OK)


def test_a_single_good_reading_resets_the_outage_streak():
    deb = StatusDebouncer(initial=OK)
    deb.feed(VYPADEK)
    deb.feed(VYPADEK)
    deb.feed(OK)
    deb.feed(VYPADEK)
    official, transition = deb.feed(VYPADEK)
    assert official == OK
    assert transition is None


def test_transition_from_unknown_is_not_reported():
    deb = StatusDebouncer(initial=UNKNOWN)
    official, transition = deb.feed(OK)
    assert official == OK
    assert transition is None


def test_first_known_reading_after_boot_is_official_immediately():
    deb = StatusDebouncer(initial=UNKNOWN)
    assert deb.feed(VYPADEK) == (VYPADEK, None)
    assert deb.feed(OK) == (VYPADEK, None)


def test_unknown_readings_never_change_official_status():
    deb = StatusDebouncer(initial=OK)
    official, transition = feed_many(deb, UNKNOWN, 50)
    assert official == OK
    assert transition is None


def test_mozny_problem_needs_five():
    deb = StatusDebouncer(initial=OK)
    for _ in range(4):
        assert deb.feed(MOZNY_PROBLEM)[1] is None
    assert deb.feed(MOZNY_PROBLEM)[1] == (OK, MOZNY_PROBLEM)


def test_streak_tracks_consecutive_readings():
    deb = StatusDebouncer(initial=OK)
    deb.feed(VYPADEK)
    deb.feed(VYPADEK)
    assert deb.streak == 2
    deb.feed(OK)
    assert deb.streak == 1


def test_reset_clears_history():
    deb = StatusDebouncer(initial=OK)
    deb.feed(VYPADEK)
    deb.reset(UNKNOWN)
    assert deb.official == UNKNOWN
    assert deb.streak == 0


def test_worse_of_ordering():
    assert worse_of(OK, MOZNY_PROBLEM) == MOZNY_PROBLEM
    assert worse_of(VYPADEK, MOZNY_PROBLEM) == VYPADEK
    assert worse_of(OK, UNKNOWN) == OK
    assert worse_of(UNKNOWN, UNKNOWN) == UNKNOWN


def test_status_from_seconds():
    assert status_from_seconds(0.4, 1.5, 5.0) == OK
    assert status_from_seconds(1.5, 1.5, 5.0) == MOZNY_PROBLEM
    assert status_from_seconds(5.0, 1.5, 5.0) == VYPADEK
    assert status_from_seconds(None, 1.5, 5.0) == VYPADEK


def test_aggregate_confirmer_requires_two_ticks():
    conf = AggregateConfirmer(required=2, initial=OK)
    assert conf.feed(MOZNY_PROBLEM) is None
    assert conf.feed(MOZNY_PROBLEM) == (OK, MOZNY_PROBLEM)
    assert conf.feed(MOZNY_PROBLEM) is None


def test_aggregate_confirmer_collapses_a_single_tick_walk():
    conf = AggregateConfirmer(required=2, initial=OK)
    assert conf.feed(MOZNY_PROBLEM) is None
    assert conf.feed(VYPADEK) is None
    assert conf.feed(VYPADEK) == (OK, VYPADEK)


def test_aggregate_confirmer_ignores_unknown_edges():
    conf = AggregateConfirmer(required=2, initial=UNKNOWN)
    assert conf.feed(OK) is None
    assert conf.notified == OK
    assert conf.feed(OK) is None
    assert conf.feed(VYPADEK) is None
    assert conf.feed(VYPADEK) == (OK, VYPADEK)


def test_index_status_worsens_the_combined_library_status():
    import time as _t

    from app.state import combine

    now = _t.time()
    assert combine(OK, None, now, 360, OK) == OK
    assert combine(OK, None, now, 360, VYPADEK) == VYPADEK
    assert combine(OK, None, now, 360, UNKNOWN) == OK
    assert combine(VYPADEK, None, now, 360, OK) == VYPADEK


def test_stale_visual_result_is_ignored():
    import time as _t

    from app.state import VisualResult, combine

    now = _t.time()
    stale = VisualResult(ts=now - 10_000, t2=30.0, status=VYPADEK)
    fresh = VisualResult(ts=now, t2=30.0, status=VYPADEK)
    assert combine(OK, stale, now, 360) == OK
    assert combine(OK, fresh, now, 360) == VYPADEK
