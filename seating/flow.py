from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from seating.models import RoomAllocation, SlotAllocation
from seating.placement import room_fill_positions

_COHORT_RE = re.compile(
    r"^(?P<yy>\d{2})(?P<program>(?:PHD|[a-zA-Z]))(?P<branch>[a-zA-Z]{2})(?P<serial>\d+)$",
    re.IGNORECASE,
)

CohortKey = Tuple[int, str]


@dataclass(frozen=True)
class RollCohort:
    joining_year: int
    branch_code: str
    serial: int


def parse_roll_cohort(roll: str) -> RollCohort:
    m = _COHORT_RE.match(str(roll).strip())
    if not m:
        return RollCohort(joining_year=0, branch_code="", serial=0)
    stream = (m.group("program") + m.group("branch")).lower()
    return RollCohort(
        joining_year=int(m.group("yy")),
        branch_code=stream,
        serial=int(m.group("serial")),
    )


def cohort_key(roll: str) -> CohortKey:
    m = parse_roll_cohort(roll)
    return (m.joining_year, m.branch_code)


def count_column_cohort_resumption_breaks(
    allocation_rooms: Sequence[RoomAllocation],
) -> int:
    """
    Penalize switching away from a cohort mid-column when that cohort reappears
    later in the same column (e.g. 23BCS051-055, 23BDS005, 23BCS056 in one COL).
    """
    breaks = 0
    for room in allocation_rooms:
        bench_limit = (min(room.capacity, room.rows * room.cols * 2) + 1) // 2
        positions = room_fill_positions(room.rows, room.cols, bench_limit)
        by_col: List[List[Tuple[int, int]]] = [[] for _ in range(room.cols)]
        for r, c in positions:
            by_col[c].append((r, c))

        for c in range(room.cols):
            for side in (0, 1):
                cohorts: List[CohortKey] = []
                for r, _ in by_col[c]:
                    roll = room.grid[r][c][side]
                    if roll:
                        cohorts.append(cohort_key(roll))
                for i in range(1, len(cohorts)):
                    if cohorts[i] != cohorts[i - 1] and cohorts[i - 1] in cohorts[i:]:
                        breaks += 1
    return breaks


def count_stream_fragmentation(allocation: SlotAllocation) -> int:
    """Visual fragmentation metric used in scoring (lower is better)."""
    return count_column_cohort_resumption_breaks(allocation.rooms)
