from __future__ import annotations

from dataclasses import dataclass
from typing import List, Literal, Optional, Tuple


@dataclass(frozen=True)
class Student:
    roll: str
    course_code: str


@dataclass
class Bench:
    """Atomic seating unit: seat A + optional seat B."""

    seat_a: str
    seat_b: Optional[str]
    course_a: str
    course_b: Optional[str]
    is_conflict: bool = False

    @property
    def is_half(self) -> bool:
        return self.seat_b is None


@dataclass
class RoomAllocation:
    room_number: str
    rows: int
    cols: int
    capacity: int
    # grid[row][col] = (seat_a_roll, seat_b_roll)
    grid: List[List[Tuple[Optional[str], Optional[str]]]]
    course_grid: List[List[Tuple[Optional[str], Optional[str]]]]


@dataclass
class SlotAllocation:
    date: str
    slot: Literal["FN", "AN"]
    rooms: List[RoomAllocation]
    unseated: List[str]
    benches_stream: List[Bench]


@dataclass(frozen=True)
class AllocationScore:
    total: int
    same_course_benches: int
    empty_seat_slots: int
    utilization_pct: float
    stream_fragmentation: int = 0
    half_benches: int = 0
    internal_empty_benches: int = 0
    internal_half_benches: int = 0
    repeat_room: int = 0
    repeat_seat: int = 0
    repeat_mate: int = 0
