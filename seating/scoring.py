from __future__ import annotations

from typing import Optional

from seating.config import AllocationMode, weights_for_mode
from seating.flow import count_stream_fragmentation
from seating.history import GenerationHistory, count_repeats
from seating.models import AllocationScore, SlotAllocation
from seating.packing import count_half_benches_placed
from seating.placement import count_internal_placement_holes, filled_seat_count, total_capacity
from seating.summary import count_conflict_benches_placed


def score_allocation(
    allocation: SlotAllocation,
    *,
    mode: AllocationMode = "balanced",
    history: Optional[GenerationHistory] = None,
) -> AllocationScore:
    """
    Lower is better. Prioritizes dense tail-only empties:
    full bench > conflict bench > half bench > empty (internal holes heavily penalized).
    """
    w = weights_for_mode(mode)
    same_course = count_conflict_benches_placed(allocation)
    cap = total_capacity(allocation.rooms)
    filled = filled_seat_count(allocation.rooms)
    empty_slots = max(0, cap - filled)
    util_pct = (100.0 * filled / cap) if cap else 0.0
    fragmentation = count_stream_fragmentation(allocation)
    half_benches = count_half_benches_placed(allocation)
    internal_empty, internal_half = count_internal_placement_holes(allocation)
    repeat_room = repeat_seat = repeat_mate = 0
    if history is not None:
        repeat_room, repeat_seat, repeat_mate = count_repeats(allocation, history)

    total = int(
        same_course * w.conflict_bench
        + empty_slots * w.empty_seat
        + half_benches * w.half_bench
        + fragmentation * w.fragmentation
        + internal_empty * w.internal_empty_bench
        + internal_half * w.internal_half_bench
        - util_pct
    )
    return AllocationScore(
        total=total,
        same_course_benches=same_course,
        empty_seat_slots=empty_slots,
        utilization_pct=util_pct,
        stream_fragmentation=fragmentation,
        half_benches=half_benches,
        internal_empty_benches=internal_empty,
        internal_half_benches=internal_half,
        repeat_room=repeat_room,
        repeat_seat=repeat_seat,
        repeat_mate=repeat_mate,
    )
