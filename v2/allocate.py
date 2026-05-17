from __future__ import annotations

import random
from typing import Dict, List, Literal, Optional, Sequence, Tuple

from v2.config import AllocationMode
from v2.defer import prepare_bench_stream_for_placement
from v2.models import AllocationScore, SlotAllocation
from v2.packing import select_rooms_for_packing
from v2.pairing import pair_students_into_benches
from v2.placement import allocate_benches_to_rooms, room_sort_key
from v2.scoring import score_allocation


def _is_overflow(student_count: int, rooms: Dict[str, dict]) -> bool:
    cap = sum(int(cfg.get("capacity", 0)) for cfg in rooms.values())
    return student_count > cap


def allocate_slot(
    *,
    date: str,
    slot: Literal["FN", "AN"],
    students: Sequence[Tuple[str, str]],
    rooms: Dict[str, dict],
    room_order: Optional[Sequence[str]] = None,
    rng: Optional[random.Random] = None,
    mode: AllocationMode = "balanced",
) -> SlotAllocation:
    student_count = len(students)
    is_overflow = _is_overflow(student_count, rooms)
    benches = pair_students_into_benches(
        students,
        mode=mode,
        is_overflow=is_overflow,
        rng=rng,
    )
    benches = prepare_bench_stream_for_placement(benches, compact_tail=True)

    if room_order is None:
        R = sorted(rooms.keys(), key=room_sort_key)
        if rng is not None and R:
            k = rng.randrange(len(R))
            room_order = R[k:] + R[:k]
        else:
            room_order = R

    packed_rooms = select_rooms_for_packing(
        rooms,
        student_count,
        room_order=room_order,
    )

    room_allocs, unseated = allocate_benches_to_rooms(
        benches,
        rooms=rooms,
        room_order=packed_rooms,
    )

    return SlotAllocation(
        date=str(date),
        slot=slot,
        rooms=room_allocs,
        unseated=sorted(unseated),
        benches_stream=list(benches),
    )


def allocate_slot_best_of_k(
    *,
    date: str,
    slot: Literal["FN", "AN"],
    students: Sequence[Tuple[str, str]],
    rooms: Dict[str, dict],
    k: int = 20,
    rng: Optional[random.Random] = None,
    mode: AllocationMode = "balanced",
) -> Tuple[SlotAllocation, AllocationScore]:
    if k <= 1 or rng is None:
        alloc = allocate_slot(
            date=date,
            slot=slot,
            students=students,
            rooms=rooms,
            rng=rng,
            mode=mode,
        )
        return alloc, score_allocation(alloc, mode=mode)

    candidates: List[Tuple[SlotAllocation, AllocationScore]] = []
    for _ in range(k):
        cand_rng = random.Random(rng.getrandbits(64))
        alloc = allocate_slot(
            date=date,
            slot=slot,
            students=students,
            rooms=rooms,
            rng=cand_rng,
            mode=mode,
        )
        candidates.append((alloc, score_allocation(alloc, mode=mode)))

    candidates.sort(key=lambda t: t[1].total)
    best_score = candidates[0][1].total
    tier = [c for c in candidates if c[1].total == best_score]
    chosen = tier[rng.randrange(len(tier))]
    return chosen
