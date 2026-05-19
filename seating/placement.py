from __future__ import annotations

from typing import Dict, Iterator, List, Optional, Sequence, Tuple

from seating.models import Bench, RoomAllocation, SlotAllocation


def room_fill_positions(rows: int, cols: int, bench_limit: int) -> List[Tuple[int, int]]:
    """Column-major bench positions from top-left (COL1 then COL2, …)."""
    positions: List[Tuple[int, int]] = []
    for k in range(bench_limit):
        c = k // rows
        r = k % rows
        positions.append((r, c))
    return positions


def room_sort_key(room_num: str) -> int:
    digits = "".join(ch for ch in str(room_num) if ch.isdigit())
    return int(digits) if digits else 0


def sequential_room_order(rooms: Dict[str, dict]) -> List[str]:
    """Institutional fill order: C202 → C203 → C204 → … (numeric room number)."""
    return sorted(rooms.keys(), key=room_sort_key)


def _bench_seat_count(bench: Bench) -> int:
    return (1 if bench.seat_a else 0) + (1 if bench.seat_b else 0)


def allocate_benches_to_rooms(
    benches: Sequence[Bench],
    *,
    rooms: Dict[str, dict],
    room_order: Optional[Sequence[str]] = None,
) -> Tuple[List[RoomAllocation], List[str]]:
    """
    Sequential rooms, column-major fill. Never places a partial bench (no dropped seat B).
    Empty grid cells appear only after the last placed bench in the walk.
    """
    ordered = (
        [r for r in room_order if r in rooms]
        if room_order
        else sequential_room_order(rooms)
    )

    bench_idx = 0
    room_allocations: List[RoomAllocation] = []

    for room_number in ordered:
        cfg = rooms[room_number]
        rows = int(cfg["rows"])
        cols = int(cfg["cols"])
        capacity = int(cfg["capacity"])
        seats_per_bench = 2

        total_slots = rows * cols * seats_per_bench
        fill_limit = min(capacity, total_slots)
        bench_limit = (fill_limit + seats_per_bench - 1) // seats_per_bench

        grid: List[List[Tuple[Optional[str], Optional[str]]]] = [
            [(None, None) for _ in range(cols)] for _ in range(rows)
        ]
        course_grid: List[List[Tuple[Optional[str], Optional[str]]]] = [
            [(None, None) for _ in range(cols)] for _ in range(rows)
        ]

        positions = room_fill_positions(rows, cols, bench_limit)
        placed_seats = 0

        for r, c in positions:
            if bench_idx >= len(benches):
                break
            b = benches[bench_idx]
            need = _bench_seat_count(b)
            if need == 0:
                bench_idx += 1
                continue
            if placed_seats + need > fill_limit:
                break

            grid[r][c] = (b.seat_a, b.seat_b)
            course_grid[r][c] = (b.course_a, b.course_b)
            placed_seats += need
            bench_idx += 1

        room_allocations.append(
            RoomAllocation(
                room_number=str(room_number),
                rows=rows,
                cols=cols,
                capacity=capacity,
                grid=grid,
                course_grid=course_grid,
            )
        )

        if bench_idx >= len(benches):
            break

    unseated: List[str] = []
    for i in range(bench_idx, len(benches)):
        b = benches[i]
        if b.seat_a:
            unseated.append(b.seat_a)
        if b.seat_b:
            unseated.append(b.seat_b)

    return room_allocations, unseated


def iter_placed_bench_cells(
    allocation_rooms: Sequence[RoomAllocation],
) -> Iterator[Tuple[str, int, int]]:
    """Global column-major walk across rooms in allocation order."""
    for room in allocation_rooms:
        bench_limit = (min(room.capacity, room.rows * room.cols * 2) + 1) // 2
        for r, c in room_fill_positions(room.rows, room.cols, bench_limit):
            yield room.room_number, r, c


def bench_cell_state(
    room: RoomAllocation,
    r: int,
    c: int,
) -> str:
    """empty | full | half | conflict (full same-course)."""
    a, b = room.grid[r][c]
    ca, cb = room.course_grid[r][c]
    if not a and not b:
        return "empty"
    if a and b:
        if ca and cb and ca == cb:
            return "conflict"
        return "full"
    return "half"


def count_internal_placement_holes(allocation: SlotAllocation) -> Tuple[int, int]:
    """
    Returns (internal_empty_benches, internal_half_benches) before the global tail.
    Tail = from last non-empty bench cell to end of walk (only empties allowed there).
    """
    states: List[str] = []
    for room in allocation.rooms:
        bench_limit = (min(room.capacity, room.rows * room.cols * 2) + 1) // 2
        for r, c in room_fill_positions(room.rows, room.cols, bench_limit):
            states.append(bench_cell_state(room, r, c))

    last_non_empty = -1
    for i, state in enumerate(states):
        if state != "empty":
            last_non_empty = i

    if last_non_empty < 0:
        return 0, 0

    internal_empty = sum(1 for i, s in enumerate(states) if s == "empty" and i < last_non_empty)
    internal_half = sum(1 for i, s in enumerate(states) if s == "half" and i < last_non_empty)
    return internal_empty, internal_half


def filled_seat_count(allocation_rooms: Sequence[RoomAllocation]) -> int:
    n = 0
    for room in allocation_rooms:
        for row in room.grid:
            for a, b in row:
                if a:
                    n += 1
                if b:
                    n += 1
    return n


def total_capacity(allocation_rooms: Sequence[RoomAllocation]) -> int:
    return sum(room.capacity for room in allocation_rooms)
