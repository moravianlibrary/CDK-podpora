from dataclasses import dataclass, field
from typing import Iterable, List, Optional

from app.statuses import (
    MOZNY_PROBLEM,
    OK,
    SEVERITY,
    UNKNOWN,
    VYPADEK,
    worse_of,
)

WARN_RATIO = 0.10
FAIL_RATIO = 0.40

CDK_SHELL_DOWN = "cdk_shell_down"
CDK_SHELL_DEGRADED = "cdk_shell_degraded"
CRITICAL_LIBRARY_DOWN = "critical_library_down"
LIBRARY_DOWN_FLOOR = "library_down_floor"
WEIGHTED_RATIO = "weighted_ratio"


@dataclass(frozen=True)
class Reason:
    code: str
    library_id: Optional[str] = None
    library_name: Optional[str] = None


@dataclass(frozen=True)
class AggregateResult:
    status: str
    ratio: Optional[float]
    down_weight: float
    total_weight: float
    reasons: List[Reason] = field(default_factory=list)
    unknown_count: int = 0
    considered_count: int = 0


@dataclass(frozen=True)
class LibrarySnapshot:
    id: str
    label: str
    tier: str
    weight: float
    status: str
    enabled: bool = True
    retired: bool = False


def aggregate(libraries: Iterable[LibrarySnapshot], shell_status: str) -> AggregateResult:
    everything = list(libraries)
    active = [s for s in everything if s.enabled and not s.retired]
    considered = [s for s in active if s.status in SEVERITY]
    unknown_count = len(active) - len(considered)

    total = sum(s.weight for s in considered)
    down = sum(s.weight * SEVERITY[s.status] for s in considered)
    reasons: List[Reason] = []

    if total <= 0:
        status = UNKNOWN
        ratio = None
    else:
        ratio = down / total
        if ratio < WARN_RATIO:
            status = OK
        elif ratio <= FAIL_RATIO:
            status = MOZNY_PROBLEM
            reasons.append(Reason(WEIGHTED_RATIO))
        else:
            status = VYPADEK
            reasons.append(Reason(WEIGHTED_RATIO))

    if shell_status == VYPADEK:
        status = VYPADEK
        reasons.append(Reason(CDK_SHELL_DOWN))
    elif shell_status == MOZNY_PROBLEM:
        status = worse_of(status, MOZNY_PROBLEM)
        reasons.append(Reason(CDK_SHELL_DEGRADED))

    for s in considered:
        if s.tier == "critical" and s.status == VYPADEK:
            status = worse_of(status, MOZNY_PROBLEM)
            reasons.append(Reason(CRITICAL_LIBRARY_DOWN, s.id, s.label))

    if any(s.status == VYPADEK for s in considered) and not any(
        r.code == CRITICAL_LIBRARY_DOWN for r in reasons
    ):
        status = worse_of(status, MOZNY_PROBLEM)
        for s in considered:
            if s.status == VYPADEK:
                reasons.append(Reason(LIBRARY_DOWN_FLOOR, s.id, s.label))

    return AggregateResult(
        status=status,
        ratio=ratio,
        down_weight=down,
        total_weight=total,
        reasons=reasons,
        unknown_count=unknown_count,
        considered_count=len(considered),
    )
