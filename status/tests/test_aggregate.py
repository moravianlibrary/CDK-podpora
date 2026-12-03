import pytest

from app.aggregate import (
    CDK_SHELL_DEGRADED,
    CDK_SHELL_DOWN,
    CRITICAL_LIBRARY_DOWN,
    LIBRARY_DOWN_FLOOR,
    LibrarySnapshot,
    aggregate,
)
from app.statuses import MOZNY_PROBLEM, OK, UNKNOWN, VYPADEK


def libs(statuses, tier="major", weight=1.0):
    return [
        LibrarySnapshot(f"l{i}", f"Library {i}", tier, weight, status)
        for i, status in enumerate(statuses)
    ]


def test_all_healthy_is_ok():
    result = aggregate(libs([OK] * 8), OK)
    assert result.status == OK
    assert result.ratio == 0.0
    assert result.total_weight == 8.0


@pytest.mark.parametrize(
    "statuses, expected_ratio, expected_status",
    [
        ([OK] * 8, 0.0, OK),
        ([MOZNY_PROBLEM] + [OK] * 7, 0.0625, OK),
        ([VYPADEK] + [OK] * 7, 0.125, MOZNY_PROBLEM),
        ([VYPADEK] * 3 + [OK] * 5, 0.375, MOZNY_PROBLEM),
        ([VYPADEK] * 4 + [OK] * 4, 0.5, VYPADEK),
        ([MOZNY_PROBLEM] * 8, 0.5, VYPADEK),
    ],
)
def test_reference_table(statuses, expected_ratio, expected_status):
    result = aggregate(libs(statuses), OK)
    assert result.ratio == pytest.approx(expected_ratio)
    assert result.status == expected_status


def test_one_slow_library_out_of_eight_reads_ok():
    result = aggregate(libs([MOZNY_PROBLEM] + [OK] * 7), OK)
    assert result.status == OK


def test_shell_down_forces_vypadek_even_when_all_libraries_healthy():
    result = aggregate(libs([OK] * 8), VYPADEK)
    assert result.status == VYPADEK
    assert CDK_SHELL_DOWN in {r.code for r in result.reasons}


def test_shell_degraded_floors_at_mozny_problem():
    result = aggregate(libs([OK] * 8), MOZNY_PROBLEM)
    assert result.status == MOZNY_PROBLEM
    assert CDK_SHELL_DEGRADED in {r.code for r in result.reasons}


def test_shell_degraded_does_not_downgrade_a_worse_aggregate():
    result = aggregate(libs([VYPADEK] * 4 + [OK] * 4), MOZNY_PROBLEM)
    assert result.status == VYPADEK


def test_critical_library_down_floors_at_mozny_problem():
    snapshots = libs([OK] * 30)
    snapshots[0] = LibrarySnapshot("crit", "Critical", "critical", 1.0, VYPADEK)
    result = aggregate(snapshots, OK)
    assert result.ratio == pytest.approx(1 / 30)
    assert result.status == MOZNY_PROBLEM
    codes = {r.code for r in result.reasons}
    assert CRITICAL_LIBRARY_DOWN in codes
    assert LIBRARY_DOWN_FLOOR not in codes


def test_library_down_floor_applies_when_ratio_is_below_warn():
    result = aggregate(libs([VYPADEK] + [OK] * 29, tier="minor"), OK)
    assert result.ratio == pytest.approx(1 / 30)
    assert result.status == MOZNY_PROBLEM
    reasons = [r for r in result.reasons if r.code == LIBRARY_DOWN_FLOOR]
    assert [r.library_id for r in reasons] == ["l0"]


def test_weights_make_a_big_library_matter_more():
    heavy = LibrarySnapshot("big", "Big", "major", 10.0, VYPADEK)
    light = [LibrarySnapshot(f"s{i}", f"Small {i}", "minor", 1.0, OK) for i in range(10)]
    result = aggregate([heavy] + light, OK)
    assert result.ratio == pytest.approx(0.5)
    assert result.status == VYPADEK


def test_unknown_excluded_from_numerator_and_denominator():
    snapshots = libs([UNKNOWN] * 4 + [VYPADEK] + [OK] * 3)
    result = aggregate(snapshots, OK)
    assert result.total_weight == 4.0
    assert result.unknown_count == 4
    assert result.ratio == pytest.approx(0.25)


def test_all_unknown_yields_unknown():
    result = aggregate(libs([UNKNOWN] * 8), UNKNOWN)
    assert result.status == UNKNOWN
    assert result.ratio is None


def test_disabled_and_retired_are_ignored():
    snapshots = [
        LibrarySnapshot("a", "A", "major", 1.0, VYPADEK, enabled=False),
        LibrarySnapshot("b", "B", "major", 1.0, VYPADEK, retired=True),
        LibrarySnapshot("c", "C", "major", 1.0, OK),
    ]
    result = aggregate(snapshots, OK)
    assert result.status == OK
    assert result.total_weight == 1.0
    assert result.unknown_count == 0


def test_ratio_boundaries():
    exactly_warn = aggregate(libs([MOZNY_PROBLEM] + [OK] * 4), OK)
    assert exactly_warn.ratio == pytest.approx(0.10)
    assert exactly_warn.status == MOZNY_PROBLEM

    just_under_warn = aggregate(libs([MOZNY_PROBLEM] + [OK] * 5), OK)
    assert just_under_warn.ratio < 0.10
    assert just_under_warn.status == OK

    below = aggregate(libs([VYPADEK] + [OK] * 9), OK)
    assert below.ratio == pytest.approx(0.10)
    assert below.status == MOZNY_PROBLEM
    at_fail = aggregate(libs([VYPADEK] * 2 + [OK] * 3), OK)
    assert at_fail.ratio == pytest.approx(0.40)
    assert at_fail.status == MOZNY_PROBLEM
