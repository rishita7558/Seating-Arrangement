from __future__ import annotations

from typing import List

from seating.models import Bench
from seating.packing import compact_bench_stream_to_tail, consolidate_half_benches_globally


def prepare_bench_stream_for_placement(
    benches: List[Bench],
    *,
    compact_tail: bool = True,
) -> List[Bench]:
    """
    Consolidate half-benches into conflicts where possible, then compact stream:
    full → conflict → half at tail.
    """
    benches = consolidate_half_benches_globally(benches)
    if compact_tail:
        benches = compact_bench_stream_to_tail(benches)
    return benches


def defer_conflicts_to_tail(benches: List[Bench]) -> List[Bench]:
    """Backward-compatible alias."""
    return compact_bench_stream_to_tail(benches)
