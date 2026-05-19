from __future__ import annotations

from dataclasses import dataclass
from typing import List, Sequence

from seating.models import Bench, SlotAllocation
from seating.packing import count_half_benches_placed
from seating.placement import filled_seat_count, total_capacity


@dataclass(frozen=True)
class SlotSummary:
    date: str
    slot: str
    total_students: int
    benches_used: int
    conflict_benches: int
    half_benches: int
    repeat_room: int
    repeat_seat: int
    repeat_mate: int
    empty_seat_slots: int
    utilization_pct: float
    rooms_used: List[str]


def count_conflict_benches_placed(allocation: SlotAllocation) -> int:
    n = 0
    for room in allocation.rooms:
        for r in range(room.rows):
            for c in range(room.cols):
                ca, cb = room.course_grid[r][c]
                if ca and cb and ca == cb:
                    n += 1
    return n


def count_benches_used(allocation: SlotAllocation) -> int:
    n = 0
    for room in allocation.rooms:
        for row in room.grid:
            for a, b in row:
                if a or b:
                    n += 1
    return n


def build_slot_summary(
    allocation: SlotAllocation,
    *,
    student_count: int,
    empty_seat_slots: int,
    repeat_room: int = 0,
    repeat_seat: int = 0,
    repeat_mate: int = 0,
) -> SlotSummary:
    return SlotSummary(
        date=allocation.date,
        slot=allocation.slot,
        total_students=student_count,
        benches_used=count_benches_used(allocation),
        conflict_benches=count_conflict_benches_placed(allocation),
        half_benches=count_half_benches_placed(allocation),
        repeat_room=repeat_room,
        repeat_seat=repeat_seat,
        repeat_mate=repeat_mate,
        empty_seat_slots=empty_seat_slots,
        utilization_pct=(
            100.0 * filled_seat_count(allocation.rooms) / total_capacity(allocation.rooms)
            if total_capacity(allocation.rooms)
            else 0.0
        ),
        rooms_used=[r.room_number for r in allocation.rooms],
    )


def conflict_count_in_stream(benches: Sequence[Bench]) -> int:
    return sum(1 for b in benches if b.is_conflict)
