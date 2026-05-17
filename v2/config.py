from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

AllocationMode = Literal["strict", "balanced"]


@dataclass(frozen=True)
class ScoreWeights:
    conflict_bench: int
    empty_seat: int
    half_bench: int
    fragmentation: int
    internal_empty_bench: int
    internal_half_bench: int


STRICT_WEIGHTS = ScoreWeights(
    conflict_bench=1000,
    empty_seat=50,
    half_bench=120,
    fragmentation=25,
    internal_empty_bench=200,
    internal_half_bench=90,
)

BALANCED_WEIGHTS = ScoreWeights(
    conflict_bench=350,
    empty_seat=55,
    half_bench=200,
    fragmentation=25,
    internal_empty_bench=250,
    internal_half_bench=120,
)


def weights_for_mode(mode: AllocationMode) -> ScoreWeights:
    if mode == "strict":
        return STRICT_WEIGHTS
    return BALANCED_WEIGHTS


def allow_same_course_pairing(
    *,
    mode: AllocationMode,
    is_overflow: bool,
    only_anchor_course_remains: bool,
    is_single_course_exam: bool,
) -> bool:
    if is_overflow or is_single_course_exam:
        return True
    if mode == "balanced" and only_anchor_course_remains:
        return True
    return False
