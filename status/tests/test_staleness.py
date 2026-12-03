from app.staleness import (
    REASON_ERROR_PAGE,
    REASON_INSTANT_MATCH,
    REASON_PORTAL_REDESIGN,
    StaleBaselineDetector,
    staggered_max_age_days,
)
from app.statuses import UNKNOWN
from app.visual import VisualMeasurement

IDS = ["mzk", "nkp", "knav"]


def measurement(t1=1.0, t2=2.0, test=True, main=True, status="OK"):
    return VisualMeasurement(
        t1=t1, t2=t2, status=status, outcome="ok", test_matched=test, main_matched=main
    )


def detector(**kwargs):
    kwargs.setdefault("low_sec", 0.5)
    kwargs.setdefault("low_consecutive", 5)
    kwargs.setdefault("global_fail_rotations", 2)
    return StaleBaselineDetector(**kwargs)


def test_a_normal_measurement_does_nothing():
    d = detector()
    assert not d.evaluate("mzk", measurement(), fast_healthy=True).acted


def test_instant_match_needs_five_in_a_row_before_acting():
    d = detector()
    fast = measurement(t1=0.1, t2=0.2)
    for _ in range(4):
        assert not d.evaluate("mzk", fast, fast_healthy=True).acted
    decision = d.evaluate("mzk", fast, fast_healthy=True)
    assert decision.recapture is True
    assert decision.status_override == UNKNOWN
    assert decision.reason == REASON_INSTANT_MATCH
    assert decision.notify is True


def test_a_normal_reading_resets_the_instant_match_streak():
    d = detector()
    fast = measurement(t1=0.1, t2=0.2)
    for _ in range(4):
        d.evaluate("mzk", fast, fast_healthy=True)
    assert d.low_count("mzk") == 4
    d.evaluate("mzk", measurement(t1=1.0, t2=2.0), fast_healthy=True)
    assert d.low_count("mzk") == 0
    assert not d.evaluate("mzk", fast, fast_healthy=True).acted


def test_stale_baseline_yields_unknown_not_an_outage():
    d = detector(low_consecutive=1)
    decision = d.evaluate("mzk", measurement(t1=0.1, t2=0.2), fast_healthy=True)
    assert decision.status_override == UNKNOWN
    assert decision.status_override != "VYPADEK"


def test_instant_match_while_probes_fail_does_not_recapture():
    d = detector(low_consecutive=1)
    decision = d.evaluate("mzk", measurement(t1=0.1, t2=0.2), fast_healthy=False)
    assert decision.recapture is False
    assert decision.status_override is None
    assert decision.reason == REASON_ERROR_PAGE


def test_a_failing_probe_does_not_accumulate_the_streak():
    d = detector()
    fast = measurement(t1=0.1, t2=0.2)
    for _ in range(10):
        d.evaluate("mzk", fast, fast_healthy=False)
    assert d.low_count("mzk") == 0


def test_streaks_are_tracked_per_library():
    d = detector()
    fast = measurement(t1=0.1, t2=0.2)
    for _ in range(4):
        d.evaluate("mzk", fast, fast_healthy=True)
    d.evaluate("nkp", fast, fast_healthy=True)
    assert d.low_count("mzk") == 4
    assert d.low_count("nkp") == 1


def test_unmatched_regions_are_not_an_instant_match():
    d = detector(low_consecutive=1)
    never_matched = measurement(t1=0.1, t2=0.2, test=False, main=False)
    assert not d.evaluate("mzk", never_matched, fast_healthy=True).acted


def test_only_main_being_instant_is_not_enough():
    d = detector(low_consecutive=1)
    assert not d.evaluate("mzk", measurement(t1=2.0, t2=0.1), fast_healthy=True).acted


def test_portal_redesign_fires_when_chrome_fails_everywhere():
    d = detector()
    for _ in range(2):
        for entity in IDS:
            d.record_test_match(entity, False)
    decision = d.evaluate_global(IDS, shell_http_ok=True)
    assert decision.recapture_all is True
    assert decision.reason == REASON_PORTAL_REDESIGN
    assert decision.entities == IDS


def test_portal_redesign_needs_two_rotations():
    d = detector()
    for entity in IDS:
        d.record_test_match(entity, False)
    assert d.evaluate_global(IDS, shell_http_ok=True).recapture_all is False


def test_portal_redesign_does_not_fire_when_only_one_library_fails():
    d = detector()
    for _ in range(3):
        d.record_test_match("mzk", False)
        d.record_test_match("nkp", True)
        d.record_test_match("knav", True)
    assert d.evaluate_global(IDS, shell_http_ok=True).recapture_all is False


def test_portal_redesign_does_not_fire_when_the_shell_is_down():
    d = detector()
    for _ in range(3):
        for entity in IDS:
            d.record_test_match(entity, False)
    assert d.evaluate_global(IDS, shell_http_ok=False).recapture_all is False


def test_portal_redesign_fires_once_not_every_rotation():
    d = detector()
    for _ in range(4):
        for entity in IDS:
            d.record_test_match(entity, False)
    assert d.evaluate_global(IDS, shell_http_ok=True).recapture_all is True
    assert d.evaluate_global(IDS, shell_http_ok=True).recapture_all is False


def test_a_recovered_match_clears_the_failure_streak():
    d = detector()
    for _ in range(3):
        for entity in IDS:
            d.record_test_match(entity, False)
    d.record_test_match("mzk", True)
    assert d.evaluate_global(IDS, shell_http_ok=True).recapture_all is False


def test_global_evaluation_is_a_noop_without_entities():
    assert detector().evaluate_global([], shell_http_ok=True).recapture_all is False


def test_reset_clears_all_state_for_a_library():
    d = detector()
    d.evaluate("mzk", measurement(t1=0.1, t2=0.2), fast_healthy=True)
    d.record_test_match("mzk", False)
    d.reset("mzk")
    assert d.low_count("mzk") == 0


def test_max_age_is_staggered_across_libraries():
    ages = {lib: staggered_max_age_days(lib, base_days=7) for lib in
            ["mzk", "nkp", "knav", "mlp", "vkol"]}
    assert all(7 <= age < 8 for age in ages.values())
    assert len(set(ages.values())) > 1


def test_max_age_is_deterministic():
    assert staggered_max_age_days("mzk", 7) == staggered_max_age_days("mzk", 7)


def instant_first_poll(t1=0.57, t2=0.58):
    return VisualMeasurement(
        t1=t1, t2=t2, status="OK", outcome="ok",
        test_matched=True, main_matched=True, matched_on_first_poll=True,
    )


def test_first_poll_match_is_detected_despite_navigation_latency():
    d = detector(low_consecutive=1)
    decision = d.evaluate("mzk", instant_first_poll(), fast_healthy=True)
    assert decision.recapture is True
    assert decision.status_override == UNKNOWN


def test_a_genuinely_fast_render_on_a_later_poll_is_not_flagged():
    d = detector(low_consecutive=1)
    later = VisualMeasurement(
        t1=0.9, t2=1.4, status="OK", outcome="ok",
        test_matched=True, main_matched=True, matched_on_first_poll=False,
    )
    assert not d.evaluate("mzk", later, fast_healthy=True).acted


def test_first_poll_match_with_failing_probes_still_does_not_recapture():
    d = detector(low_consecutive=1)
    decision = d.evaluate("mzk", instant_first_poll(), fast_healthy=False)
    assert decision.recapture is False
    assert decision.reason == REASON_ERROR_PAGE
