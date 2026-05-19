from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Literal, Optional, Set

from seating.models import SlotAllocation


@dataclass
class SeatAssignment:
    roll: str
    course_code: Optional[str]
    room_number: str
    row: int
    col: int
    side: Literal["A", "B"]
    mate_roll: Optional[str]


@dataclass
class GenerationHistory:
    """
    Tracks seating across slots within one generate/regenerate run.
    Used only to count repeat_room / repeat_seat / repeat_mate (reporting).
    """

    rooms_seen: Dict[str, Set[str]] = field(default_factory=dict)
    seats_seen: Dict[str, Set[tuple[str, int, int, str]]] = field(default_factory=dict)
    mates_seen: Dict[str, Set[str]] = field(default_factory=dict)

    def record(self, assignments: Dict[str, SeatAssignment]) -> None:
        for roll, a in assignments.items():
            self.rooms_seen.setdefault(roll, set()).add(a.room_number)
            self.seats_seen.setdefault(roll, set()).add((a.room_number, a.row, a.col, a.side))
            if a.mate_roll:
                self.mates_seen.setdefault(roll, set()).add(a.mate_roll)


def extract_seat_assignments(allocation: SlotAllocation) -> Dict[str, SeatAssignment]:
    out: Dict[str, SeatAssignment] = {}
    for room in allocation.rooms:
        for r, row in enumerate(room.grid):
            for c, (a, b) in enumerate(row):
                if a:
                    out[a] = SeatAssignment(
                        roll=a,
                        course_code=room.course_grid[r][c][0],
                        room_number=room.room_number,
                        row=r,
                        col=c,
                        side="A",
                        mate_roll=b,
                    )
                if b:
                    out[b] = SeatAssignment(
                        roll=b,
                        course_code=room.course_grid[r][c][1],
                        room_number=room.room_number,
                        row=r,
                        col=c,
                        side="B",
                        mate_roll=a,
                    )
    return out


def count_repeats(
    allocation: SlotAllocation,
    history: GenerationHistory,
) -> tuple[int, int, int]:
    """
    Count repeats vs earlier slots in the same generation run.
    Returns (repeat_room, repeat_seat, repeat_mate).
    """
    repeat_room = 0
    repeat_seat = 0
    repeat_mate = 0
    for roll, a in extract_seat_assignments(allocation).items():
        prev_rooms = history.rooms_seen.get(roll)
        if prev_rooms and a.room_number in prev_rooms:
            repeat_room += 1
        prev_seats = history.seats_seen.get(roll)
        if prev_seats and (a.room_number, a.row, a.col, a.side) in prev_seats:
            repeat_seat += 1
        if a.mate_roll:
            prev_mates = history.mates_seen.get(roll)
            if prev_mates and a.mate_roll in prev_mates:
                repeat_mate += 1
    return repeat_room, repeat_seat, repeat_mate
