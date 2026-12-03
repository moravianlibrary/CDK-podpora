import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass
from typing import List, Optional

import settings


@dataclass(frozen=True)
class Target:
    entity_id: str
    reason: str
    preempted: bool


class RotationQueue:
    def __init__(
        self,
        entity_ids: List[str],
        cooldown_sec: float = None,
        max_consecutive_preempts: int = None,
    ):
        self._lock = threading.Lock()
        self._ring = deque(entity_ids)
        self._pending: "OrderedDict[str, str]" = OrderedDict()
        self._last_preempt_at = {}
        self._consecutive_preempts = 0
        self._cooldown = (
            settings.PREEMPT_COOLDOWN_SEC if cooldown_sec is None else cooldown_sec
        )
        self._max_consecutive = (
            settings.MAX_CONSECUTIVE_PREEMPTS
            if max_consecutive_preempts is None
            else max_consecutive_preempts
        )

    def sync(self, entity_ids: List[str]) -> None:
        with self._lock:
            incoming = list(entity_ids)
            known = set(self._ring)
            for entity_id in incoming:
                if entity_id not in known:
                    self._ring.append(entity_id)
            wanted = set(incoming)
            self._ring = deque(e for e in self._ring if e in wanted)
            for entity_id in list(self._pending):
                if entity_id not in wanted:
                    del self._pending[entity_id]

    def preempt(self, entity_id: str, reason: str, now: Optional[float] = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._lock:
            if entity_id not in self._ring:
                return False
            if entity_id in self._pending:
                return False
            last = self._last_preempt_at.get(entity_id)
            if last is not None and now - last < self._cooldown:
                return False
            self._pending[entity_id] = reason
            return True

    def next(self, now: Optional[float] = None) -> Optional[Target]:
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._pending and self._consecutive_preempts < self._max_consecutive:
                entity_id, reason = self._pending.popitem(last=False)
                self._consecutive_preempts += 1
                self._last_preempt_at[entity_id] = now
                return Target(entity_id, reason, True)

            self._consecutive_preempts = 0
            if not self._ring:
                return None
            entity_id = self._ring[0]
            self._ring.rotate(-1)
            return Target(entity_id, "rotation", False)

    def cooldown_remaining(self, entity_id: str, now: Optional[float] = None) -> float:
        now = time.monotonic() if now is None else now
        with self._lock:
            last = self._last_preempt_at.get(entity_id)
        return 0.0 if last is None else max(0.0, self._cooldown - (now - last))

    @property
    def pending(self) -> List[str]:
        with self._lock:
            return list(self._pending)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "ring": list(self._ring),
                "pending": [
                    {"id": key, "reason": value} for key, value in self._pending.items()
                ],
                "consecutivePreempts": self._consecutive_preempts,
                "cooldownSec": self._cooldown,
                "maxConsecutivePreempts": self._max_consecutive,
            }
