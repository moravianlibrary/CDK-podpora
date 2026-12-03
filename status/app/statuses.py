from typing import Optional, Tuple

OK = "OK"
MOZNY_PROBLEM = "MOZNY_PROBLEM"
VYPADEK = "VYPADEK"
UNKNOWN = "UNKNOWN"

ALL_STATUSES = (OK, MOZNY_PROBLEM, VYPADEK, UNKNOWN)
KNOWN_STATUSES = (OK, MOZNY_PROBLEM, VYPADEK)

SEVERITY = {OK: 0.0, MOZNY_PROBLEM: 0.5, VYPADEK: 1.0}
_ORDER = {UNKNOWN: -1, OK: 0, MOZNY_PROBLEM: 1, VYPADEK: 2}

REQUIRED_CONSECUTIVE = {OK: 10, MOZNY_PROBLEM: 5, VYPADEK: 3}
DEFAULT_REQUIRED_CONSECUTIVE = 3


def worse_of(a: str, b: str) -> str:
    return a if _ORDER.get(a, -1) >= _ORDER.get(b, -1) else b


def status_from_seconds(value: Optional[float], warn: float, crit: float) -> str:
    if value is None:
        return VYPADEK
    if value >= crit:
        return VYPADEK
    if value >= warn:
        return MOZNY_PROBLEM
    return OK


class StatusDebouncer:
    def __init__(self, required=None, initial: str = UNKNOWN):
        self._required = dict(required or REQUIRED_CONSECUTIVE)
        self.official = initial
        self._history = []
        self._max_required = max(self._required.values(), default=DEFAULT_REQUIRED_CONSECUTIVE)

    @property
    def streak(self) -> int:
        if not self._history:
            return 0
        last = self._history[-1]
        n = 0
        for value in reversed(self._history):
            if value != last:
                break
            n += 1
        return n

    def feed(self, raw: str) -> Tuple[str, Optional[Tuple[str, str]]]:
        self._history.append(raw)
        if len(self._history) > self._max_required:
            self._history.pop(0)

        if raw == UNKNOWN or raw == self.official:
            return self.official, None

        if self.official == UNKNOWN:
            self.official = raw
            return self.official, None

        required = self._required.get(raw, DEFAULT_REQUIRED_CONSECUTIVE)
        recent = self._history[-required:]
        if len(recent) < required or any(s != raw for s in recent):
            return self.official, None

        previous = self.official
        self.official = raw
        if previous == UNKNOWN:
            return self.official, None
        return self.official, (previous, raw)

    def reset(self, initial: str = UNKNOWN) -> None:
        self.official = initial
        self._history = []


class AggregateConfirmer:
    def __init__(self, required: int = 2, initial: str = UNKNOWN):
        self._required = required
        self.notified = initial
        self._candidate = initial
        self._count = 0

    def feed(self, status: str) -> Optional[Tuple[str, str]]:
        if status != self._candidate:
            self._candidate = status
            self._count = 1
        else:
            self._count += 1

        if self.notified == UNKNOWN and status != UNKNOWN:
            self.notified = status
            return None

        if self._count < self._required or status == self.notified:
            return None

        previous = self.notified
        self.notified = status
        if previous == UNKNOWN or status == UNKNOWN:
            return None
        return previous, status
