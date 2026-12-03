import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import settings
from app.statuses import UNKNOWN

REASON_INSTANT_MATCH = "baseline_invalid_instant_match"
REASON_PORTAL_REDESIGN = "portal_redesign"
REASON_ERROR_PAGE = "error_page_resembles_baseline"


@dataclass
class Decision:
    recapture: bool = False
    status_override: Optional[str] = None
    reason: Optional[str] = None
    notify: bool = False

    @property
    def acted(self) -> bool:
        return self.recapture or self.status_override is not None


@dataclass
class GlobalDecision:
    recapture_all: bool = False
    reason: Optional[str] = None
    entities: List[str] = field(default_factory=list)


class StaleBaselineDetector:
    def __init__(
        self,
        low_sec: float = None,
        low_consecutive: int = None,
        global_fail_rotations: int = None,
    ):
        self._lock = threading.Lock()
        self._low_sec = settings.LOW_VISUAL_SEC if low_sec is None else low_sec
        self._low_consecutive = (
            settings.LOW_VISUAL_CONSECUTIVE if low_consecutive is None else low_consecutive
        )
        self._global_rotations = (
            settings.GLOBAL_TEST_FAIL_ROTATIONS
            if global_fail_rotations is None
            else global_fail_rotations
        )
        self._low_counts: Dict[str, int] = {}
        self._test_fail_streak: Dict[str, int] = {}
        self._global_fired = False

    def low_count(self, entity_id: str) -> int:
        with self._lock:
            return self._low_counts.get(entity_id, 0)

    def reset(self, entity_id: str) -> None:
        with self._lock:
            self._low_counts.pop(entity_id, None)
            self._test_fail_streak.pop(entity_id, None)

    def evaluate(self, entity_id: str, measurement, fast_healthy: bool) -> Decision:
        with self._lock:
            both = measurement.test_matched and measurement.main_matched
            instant = both and (
                measurement.matched_on_first_poll
                or (
                    measurement.t1 is not None
                    and measurement.t2 is not None
                    and measurement.t1 < self._low_sec
                    and measurement.t2 < self._low_sec
                )
            )

            if not instant:
                self._low_counts.pop(entity_id, None)
                return Decision()

            if not fast_healthy:
                return Decision(reason=REASON_ERROR_PAGE)

            count = self._low_counts.get(entity_id, 0) + 1
            self._low_counts[entity_id] = count
            if count < self._low_consecutive:
                return Decision()

            self._low_counts.pop(entity_id, None)
            return Decision(
                recapture=True,
                status_override=UNKNOWN,
                reason=REASON_INSTANT_MATCH,
                notify=True,
            )

    def record_test_match(self, entity_id: str, matched: bool) -> None:
        with self._lock:
            if matched:
                self._test_fail_streak[entity_id] = 0
            else:
                self._test_fail_streak[entity_id] = self._test_fail_streak.get(entity_id, 0) + 1

    def evaluate_global(self, entity_ids: List[str], shell_http_ok: bool) -> GlobalDecision:
        with self._lock:
            if not entity_ids or not shell_http_ok:
                self._global_fired = False
                return GlobalDecision()

            all_failing = all(
                self._test_fail_streak.get(entity_id, 0) >= self._global_rotations
                for entity_id in entity_ids
            )
            if not all_failing:
                self._global_fired = False
                return GlobalDecision()
            if self._global_fired:
                return GlobalDecision()

            self._global_fired = True
            for entity_id in entity_ids:
                self._test_fail_streak[entity_id] = 0
            return GlobalDecision(
                recapture_all=True,
                reason=REASON_PORTAL_REDESIGN,
                entities=list(entity_ids),
            )


def staggered_max_age_days(entity_id: str, base_days: int = None) -> float:
    base = settings.BASELINE_MAX_AGE_DAYS if base_days is None else base_days
    offset = (sum(ord(c) for c in entity_id) % 24) / 24.0
    return base + offset
