from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Sequence

from v2.models import Bench, SlotAllocation
from v2.placement import room_sort_key


def bench_pack_tier(bench: Bench) -> int:
    """
    Lower = earlier in stream (denser first).
    0 full bench, 1 conflict full bench, 2 half bench.
    """
    if bench.is_half:
        return 2
    if bench.is_conflict:
        return 1
    return 0


def consolidate_half_benches_globally(benches: List[Bench]) -> List[Bench]:
    """Pair buffered same-course half-benches into conflict full benches when possible."""
    out: List[Bench] = []
    pending: Bench | None = None
    for b in benches:
        if not b.is_half:
            if pending is not None:
                out.append(pending)
                pending = None
            out.append(b)
            continue
        if pending is not None and pending.course_a == b.course_a:
            out.append(
                Bench(
                    seat_a=pending.seat_a,
                    seat_b=b.seat_a,
                    course_a=pending.course_a,
                    course_b=b.course_a,
                    is_conflict=True,
                )
            )
            pending = None
        else:
            if pending is not None:
                out.append(pending)
            pending = b
    if pending is not None:
        out.append(pending)
    return out


def compact_bench_stream_to_tail(benches: List[Bench]) -> List[Bench]:
    """
    Tail compaction: full benches → conflict benches → half benches.
    Preserves stable order within each tier.
    """
    buckets: dict[int, List[Bench]] = defaultdict(list)
    for b in benches:
        buckets[bench_pack_tier(b)].append(b)
    ordered: List[Bench] = []
    for tier in (0, 1, 2):
        ordered.extend(buckets[tier])
    return ordered


def count_half_benches_in_stream(benches: Sequence[Bench]) -> int:
    return sum(1 for b in benches if b.is_half)


def count_half_benches_placed(allocation: SlotAllocation) -> int:
    n = 0
    for room in allocation.rooms:
        for row in room.grid:
            for a, b in row:
                if a and not b:
                    n += 1
                elif b and not a:
                    n += 1
    return n


def select_rooms_for_packing(
    rooms: Dict[str, dict],
    student_count: int,
    *,
    room_order: Sequence[str] | None = None,
) -> List[str]:
    """Use the fewest sequential rooms whose combined capacity fits all students."""
    if room_order:
        ordered = [r for r in room_order if r in rooms]
    else:
        ordered = sorted(rooms.keys(), key=room_sort_key)

    selected: List[str] = []
    cap = 0
    for room in ordered:
        selected.append(room)
        cap += int(rooms[room].get("capacity", 0))
        if cap >= student_count:
            break
    return selected if selected else ordered
