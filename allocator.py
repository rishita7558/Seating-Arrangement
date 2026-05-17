from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from collections import deque, defaultdict
from itertools import permutations
from typing import Dict, Iterable, List, Literal, Optional, Sequence, Tuple, Set


class AllocationError(Exception):
    """Raised when allocation fails due to invalid inputs."""


@dataclass(frozen=True)
class RollMeta:
    joining_year: int  # e.g. 23, 24
    program: str  # e.g. b, m
    branch_code: str  # e.g. cs, ds, da, ec
    serial: int


@dataclass(frozen=True)
class StudentExam:
    roll: str
    course_code: str
    meta: RollMeta


@dataclass
class RoomAllocation:
    room_number: str
    rows: int
    cols: int
    capacity: int  # hard limit in seats
    # grid[ri][ci] = (seatA_roll, seatB_roll)
    grid: List[List[Tuple[Optional[str], Optional[str]]]]
    # course_grid[ri][ci] = (seatA_course, seatB_course) (optional, used for Excel marking)
    course_grid: Optional[List[List[Tuple[Optional[str], Optional[str]]]]] = None
    # meta_grid[ri][ci] = (seatA_meta, seatB_meta) (optional, used for "worst-case" marking)
    meta_grid: Optional[List[List[Tuple[Optional[RollMeta], Optional[RollMeta]]]]] = None


@dataclass
class DateSlotAllocation:
    date: str
    slot: Literal["FN", "AN"]
    rooms: List[RoomAllocation]
    unseated: List[str]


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
    rooms_seen: Dict[str, Set[str]] = field(default_factory=dict)
    seats_seen: Dict[str, Set[tuple[str, int, int, str]]] = field(default_factory=dict)
    mates_seen: Dict[str, Set[str]] = field(default_factory=dict)

    def record(self, assignments: Dict[str, SeatAssignment]) -> None:
        for roll, a in assignments.items():
            self.rooms_seen.setdefault(roll, set()).add(a.room_number)
            self.seats_seen.setdefault(roll, set()).add((a.room_number, a.row, a.col, a.side))
            if a.mate_roll:
                self.mates_seen.setdefault(roll, set()).add(a.mate_roll)


def _count_worst_benches(
    benches: Sequence[Tuple[Optional[str], Optional[str]]],
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
) -> int:
    return sum(
        1
        for bb in benches
        if _is_worst_case_bench(bb, roll_to_course, roll_to_meta)
    )


def _bounded_bench_partners(
    anchor: int,
    candidates: Sequence[int],
    *,
    window: int,
) -> List[int]:
    """Up to ``window`` partner bench indices nearest ``anchor`` in stream order."""
    if len(candidates) <= window:
        return list(candidates)
    return sorted(candidates, key=lambda j: abs(j - anchor))[:window]


def _minimize_worst_benches_by_cross_b_swaps(
    benches: List[Tuple[Optional[str], Optional[str]]],
    *,
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
) -> List[Tuple[Optional[str], Optional[str]]]:
    """
    Greedy reduction of Excel-red benches by swapping seat **B** between two full benches.
    Seat **A** on each bench is unchanged (same anchor list / cohort leadership as pairing).
    Stops when no pairwise B-swap lowers worst-case count.

    For large ``n``, only scans pairs touching at least one red bench: red×red and
    red×non-red (bounded nearest neighbors) — most fixes need a non-red B donor.
    """
    out = list(benches)
    n = len(out)
    if n < 2:
        return out

    def _is_worst_idx(i: int) -> bool:
        return _is_worst_case_bench(out[i], roll_to_course, roll_to_meta)

    def _is_full_idx(i: int) -> bool:
        a, b = out[i]
        return bool(a and b)

    max_rounds = 32
    _NON_RED_WINDOW = 40
    for _ in range(max_rounds):
        best_delta = 0
        best: Optional[Tuple[int, int, Tuple[Optional[str], Optional[str]], Tuple[Optional[str], Optional[str]]]] = None

        if n > 80:
            red_indices = [i for i in range(n) if _is_worst_idx(i) and _is_full_idx(i)]
            if not red_indices:
                break
            red_set = set(red_indices)
            non_red_indices = [
                j for j in range(n) if j not in red_set and _is_full_idx(j) and not _is_worst_idx(j)
            ]
            pair_starts = red_indices
        else:
            red_indices = []
            non_red_indices = []
            pair_starts = list(range(n))

        for ii, i in enumerate(pair_starts):
            ai, bi = out[i]
            if not ai or not bi:
                continue
            if n > 80:
                js_red = red_indices[ii + 1 :]
                js_nr = _bounded_bench_partners(i, non_red_indices, window=_NON_RED_WINDOW)
                js = list(dict.fromkeys(js_red + js_nr))
            else:
                js = range(i + 1, n)
            for j in js:
                if j == i:
                    continue
                aj, bj = out[j]
                if not aj or not bj:
                    continue
                old_w = int(_is_worst_idx(i)) + int(_is_worst_idx(j))
                ni, nj = (ai, bj), (aj, bi)
                new_w = int(_is_worst_case_bench(ni, roll_to_course, roll_to_meta)) + int(
                    _is_worst_case_bench(nj, roll_to_course, roll_to_meta)
                )
                delta = old_w - new_w
                if delta > best_delta:
                    best_delta = delta
                    best = (i, j, ni, nj)
        if best_delta <= 0 or best is None:
            break
        i, j, ni, nj = best
        out[i], out[j] = ni, nj
    return out


def _is_worst_case_bench(
    bench: Tuple[Optional[str], Optional[str]],
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
) -> bool:
    """Same-course + same joining year + same branch on both seats (Excel red / worst-case)."""
    a, b = bench
    if not a or not b:
        return False
    ca, cb = roll_to_course.get(a), roll_to_course.get(b)
    ma, mb = roll_to_meta.get(a), roll_to_meta.get(b)
    if not (ca and cb and ca == cb):
        return False
    if not (ma and mb):
        return False
    return ma.joining_year == mb.joining_year and ma.branch_code == mb.branch_code


# Seat-A branch fill order within the same joining year: finish BDS before BCS, etc.
# (alphabetical would put cs before ds and splices 24BCS090 before 24BDS057 in the stream.)
_ANCHOR_BRANCH_FILL_ORDER: Dict[str, int] = {
    "ds": 0,
    "cs": 1,
    "da": 2,
    "ec": 3,
}

# Order of seat-A **phase blocks** within the same joining year when building / scoring
# permutations. Puts **cs (BCS)** before **ds (BDS)** so the global bench stream exhausts
# one branch’s serial run before the next year-24 branch starts (avoids 24BCS011 then
# 24BDS073 while lower 24BCS serials are still pending from sort-by-mate keys).
_YEAR_BRANCH_BLOCK_ORDER: Dict[str, int] = {
    "cs": 0,
    "ec": 1,
    "da": 2,
    "ds": 3,
}


def _year_branch_block_rank(branch: str) -> int:
    return _YEAR_BRANCH_BLOCK_ORDER.get(branch.lower(), 50)


def _perm_respects_year_branch_block_order(perm: Tuple[Tuple[int, str], ...]) -> bool:
    """True if, for each joining year, phase blocks follow _YEAR_BRANCH_BLOCK_ORDER."""
    last_rank: Dict[int, int] = {}
    for yy, br in perm:
        r = _year_branch_block_rank(br)
        pr = last_rank.get(yy, -1)
        if r < pr:
            return False
        last_rank[yy] = r
    return True


def _bench_phase_id(
    bench: Tuple[Optional[str], Optional[str]],
    roll_to_meta: Dict[str, RollMeta],
) -> Tuple[int, str]:
    """Column-phase identity: seat A's joining year + branch (lower-cased)."""
    a, _ = bench
    if not a or a not in roll_to_meta:
        return (0, "")
    m = roll_to_meta[a]
    return (m.joining_year, m.branch_code.lower())


def _bench_phase_counts(
    benches: Sequence[Tuple[Optional[str], Optional[str]]],
    roll_to_meta: Dict[str, RollMeta],
) -> Dict[Tuple[int, str], int]:
    """How many benches carry each seat-A phase id (for size-first ordering heuristics)."""
    c: Dict[Tuple[int, str], int] = defaultdict(int)
    for b in benches:
        c[_bench_phase_id(b, roll_to_meta)] += 1
    return c


def _placement_stream_key(
    bb: Tuple[Optional[str], Optional[str]],
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
    first_pos: Dict[Tuple[Optional[str], Optional[str]], int],
) -> Tuple[int, int, int, int, str, int, int, int, int]:
    """Stable ordering inside a phase bucket (same as _reorder_benches_for_placement)."""
    a, b = bb
    if not a or a not in roll_to_meta:
        return (10**6,) * 9
    ma = roll_to_meta[a]
    br_a = ma.branch_code.lower()
    pri_a = _ANCHOR_BRANCH_FILL_ORDER.get(br_a, 15)
    mb = roll_to_meta[b] if b and b in roll_to_meta else None
    big = 10**9
    if mb:
        yy_b = mb.joining_year
        br_b = mb.branch_code.lower()
        sb = mb.serial
    else:
        yy_b, br_b, sb = 9999, "\xff", big
    single = 0 if (a and b) else 1
    worst = 1 if _is_worst_case_bench(bb, roll_to_course, roll_to_meta) else 0
    return (
        -ma.joining_year,
        pri_a,
        ma.serial,
        yy_b,
        br_b,
        sb,
        single,
        worst,
        first_pos.get(bb, 0),
    )


def _bench_primary_cohort_key(
    bench: Tuple[Optional[str], Optional[str]],
    roll_to_meta: Dict[str, RollMeta],
) -> Tuple[int, str]:
    """
    Cohort for placement grouping: joining year + branch of the bench lead (seat A),
    else seat B — matches how pairing emits benches (A is the anchor student).
    Example: benches led by 24bcs* belong to cohort (24, \"cs\") until that block is
    exhausted, then (24, \"ds\"), then (23, \"ec\"), etc. (see cohort policy below).
    """
    a, b = bench
    roll = a or b
    if not roll:
        return (0, "")
    m = roll_to_meta[roll]
    return (m.joining_year, m.branch_code)


def _cohort_policy_rank(cohort: Tuple[int, str]) -> Tuple[int, str]:
    """Later joining year first, then branch alphabetically (24bcs before 24bds, then 23…)."""
    if cohort == (0, ""):
        return (1, "")  # empty cohort last
    yy, br = cohort
    return (-yy, br.lower())


def _bench_serial_sort_key(
    bench: Tuple[Optional[str], Optional[str]],
    roll_to_meta: Dict[str, RollMeta],
) -> Tuple[int, int]:
    """Within a cohort block, approximate roll serial flow (A then B)."""
    a, b = bench
    big = 10**9
    sa = roll_to_meta[a].serial if a and a in roll_to_meta else big
    sb = roll_to_meta[b].serial if b and b in roll_to_meta else big
    return (sa, sb)


def _reorder_benches_for_placement(
    benches: List[Tuple[Optional[str], Optional[str]]],
    *,
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
    rng: Optional[random.Random],
) -> List[Tuple[Optional[str], Optional[str]]]:
    """
  Sort **within** each seat-A cohort strip by A-serial then B-serial; preserve strip order
  from pairing so cross-cohort flow is not globally reshuffled.
    """
    _ = roll_to_course
    _ = rng
    if len(benches) <= 1:
        return list(benches)

    def _bench_serial_pair(bb: Tuple[Optional[str], Optional[str]]) -> Tuple[int, int]:
        a, b = bb
        big = 10**9
        sa = roll_to_meta[a].serial if a and a in roll_to_meta else big
        sb = roll_to_meta[b].serial if b and b in roll_to_meta else big
        return (sa, sb)

    strips = _partition_benches_into_seat_a_strips(list(benches), roll_to_meta)
    out: List[Tuple[Optional[str], Optional[str]]] = []
    for strip in strips:
        out.extend(sorted(strip, key=_bench_serial_pair))
    return out


def extract_seat_assignments(allocation: DateSlotAllocation) -> Dict[str, SeatAssignment]:
    """
    Build per-roll seat identity and bench-mate mapping from a DateSlotAllocation.
    Uses 0-based (row,col) indices from RoomAllocation.grid.
    """
    out: Dict[str, SeatAssignment] = {}
    for room in allocation.rooms:
        for r, row in enumerate(room.grid):
            for c, (a, b) in enumerate(row):
                if a:
                    out[a] = SeatAssignment(
                        roll=a,
                        course_code=(room.course_grid[r][c][0] if room.course_grid else None),
                        room_number=room.room_number,
                        row=r,
                        col=c,
                        side="A",
                        mate_roll=b,
                    )
                if b:
                    out[b] = SeatAssignment(
                        roll=b,
                        course_code=(room.course_grid[r][c][1] if room.course_grid else None),
                        room_number=room.room_number,
                        row=r,
                        col=c,
                        side="B",
                        mate_roll=a,
                    )
    return out


def _room_fill_positions(rows: int, cols: int, bench_limit: int) -> List[Tuple[int, int]]:
    """Column-major bench positions from top-left (COL1 then COL2, …)."""
    positions: List[Tuple[int, int]] = []
    r0, c0 = 0, 0
    for k in range(bench_limit):
        c = (c0 + k // rows) % cols
        r = (r0 + k % rows) % rows
        positions.append((r, c))
    return positions


def _allocation_walk_metrics(
    allocation: DateSlotAllocation,
) -> Tuple[int, int]:
    """
    One pass per room (fill walk order): internal empty benches + side serial inversions.
    Uses meta_grid when present to avoid rebuilding roll_to_meta.
    """
    internal_empty_benches = 0
    side_serial_inversions = 0
    last_serial: Dict[Tuple[str, int, str], int] = {}

    for room in allocation.rooms:
        rows, cols = room.rows, room.cols
        bench_limit = (min(room.capacity, rows * cols * 2) + 1) // 2
        positions = _room_fill_positions(rows, cols, bench_limit)
        n = len(positions)
        if n == 0:
            continue

        filled: List[bool] = []
        for r, c in positions:
            a, b = room.grid[r][c]
            filled.append(a is not None or b is not None)

        suffix_filled = [False] * n
        suffix_filled[-1] = filled[-1]
        for i in range(n - 2, -1, -1):
            suffix_filled[i] = filled[i] or suffix_filled[i + 1]

        seen_filled = False
        for pos_i, (r, c) in enumerate(positions):
            if not filled[pos_i] and seen_filled and suffix_filled[pos_i]:
                internal_empty_benches += 1
            if filled[pos_i]:
                seen_filled = True

            if room.meta_grid is not None:
                ma, mb = room.meta_grid[r][c]
                for side, m in (("A", ma), ("B", mb)):
                    if m is None:
                        continue
                    cohort_key = (side, m.joining_year, m.branch_code.lower())
                    prev = last_serial.get(cohort_key)
                    if prev is not None and m.serial < prev:
                        side_serial_inversions += 1
                    last_serial[cohort_key] = m.serial

    return internal_empty_benches, side_serial_inversions


def _count_internal_empty_benches(allocation: DateSlotAllocation) -> int:
    """Empty bench cells in fill walk order that have a later non-empty cell."""
    return _allocation_walk_metrics(allocation)[0]


def _count_side_serial_inversions(
    allocation: DateSlotAllocation,
    roll_to_meta: Dict[str, RollMeta],
) -> int:
    """Per (side, joining_year, branch), serial decreases along room fill walk."""
    _ = roll_to_meta
    return _allocation_walk_metrics(allocation)[1]


def _count_bench_stream_side_serial_inversions(
    benches: Sequence[Tuple[Optional[str], Optional[str]]],
    roll_to_meta: Dict[str, RollMeta],
) -> int:
    """Serial inversions on seat A and seat B along the bench stream (pre-room-fill)."""
    inversions = 0
    last_serial: Dict[Tuple[str, int, str], int] = {}
    for a, b in benches:
        for side, roll in (("A", a), ("B", b)):
            if not roll or roll not in roll_to_meta:
                continue
            m = roll_to_meta[roll]
            cohort_key = (side, m.joining_year, m.branch_code.lower())
            prev = last_serial.get(cohort_key)
            if prev is not None and m.serial < prev:
                inversions += 1
            last_serial[cohort_key] = m.serial
    return inversions


@dataclass(frozen=True)
class AllocationScore:
    total: int
    same_course_pairs: int
    worst_case_pairs: int
    single_seat_benches: int
    repeat_room: int
    repeat_seat: int
    repeat_mate: int
    red_not_last: int
    internal_empty_benches: int = 0
    side_serial_inversions: int = 0


def _is_worst_case_adjacent_students(a: StudentExam, b: StudentExam) -> bool:
    """Same course + same joining year + same branch (Excel red / worst-case bench)."""
    if a.course_code != b.course_code:
        return False
    return a.meta.joining_year == b.meta.joining_year and a.meta.branch_code == b.meta.branch_code


def _lexicographic_pick_key(s: AllocationScore) -> Tuple[int, ...]:
    """
    Waterfall selection among K candidates (lower tuple is better):

    1) worst_case_pairs — cannot trade away for anything else
    2) internal_empty_benches — no holes between occupied benches in fill walk
    3) side_serial_inversions — per-side cohort serial must not decrease
    4) repeat_seat — exact same bench later (highest Check-2 priority)
    5) repeat_mate — repeat bench buddy
    6) red_not_last — keep reds on last allocated room when possible
    7) repeat_room — same room again later
    8) same_course_pairs, single_seat_benches — within-slot quality
    9) total — weighted aggregate tie-breaker
    """
    return (
        s.worst_case_pairs,
        s.internal_empty_benches,
        s.side_serial_inversions,
        s.repeat_seat,
        s.repeat_mate,
        s.red_not_last,
        s.repeat_room,
        s.same_course_pairs,
        s.single_seat_benches,
        s.total,
    )


def allocate_date_slot_best_of_k(
    *,
    date: str,
    slot: Literal["FN", "AN"],
    students: Sequence[tuple[str, str]],  # (roll, course_code)
    rooms: Dict[str, dict],
    room_order: Optional[Sequence[str]] = None,
    allow_same_course_everywhere: bool = False,
    history: Optional[GenerationHistory] = None,
    k: int = 10,
    rng: Optional[random.Random] = None,
) -> tuple[DateSlotAllocation, AllocationScore]:
    """
    Generate K randomized candidates and pick one by a fixed priority order:
    lowest worst-case count first, then exact seat repeats, then mate/room repeats, then layout metrics.
    Among allocations tied on that full ordering, choose uniformly at random.

    Each candidate uses an **independent** derived RNG, so pairing rotations / tie shuffles
    and room-order rotation all differ—this explores **better global pairings** without any
    post-hoc reshuffle of the bench list (sequence / cohort flow stay pairing-native).
    """
    if k <= 1 or rng is None:
        alloc = allocate_date_slot(
            date=date,
            slot=slot,
            students=students,
            rooms=rooms,
            room_order=room_order,
            allow_same_course_everywhere=allow_same_course_everywhere,
            rng=rng,
            history=history,
        )
        return alloc, score_allocation(alloc, history=history)

    candidates: List[tuple[DateSlotAllocation, AllocationScore]] = []

    # Derive independent candidate RNGs from the caller RNG.
    for _ in range(k):
        cand_seed = rng.getrandbits(64)
        cand_rng = random.Random(cand_seed)
        alloc = allocate_date_slot(
            date=date,
            slot=slot,
            students=students,
            rooms=rooms,
            room_order=room_order,
            allow_same_course_everywhere=allow_same_course_everywhere,
            rng=cand_rng,
            history=history,
        )
        s = score_allocation(alloc, history=history)
        candidates.append((alloc, s))

    # Same waterfall with or without history: best achievable worst-case first,
    # then improve other checks; RNG only among exact ties on the full tuple.
    candidates.sort(key=lambda t: _lexicographic_pick_key(t[1]))
    best_key = _lexicographic_pick_key(candidates[0][1])
    tier = [c for c in candidates if _lexicographic_pick_key(c[1]) == best_key]
    chosen = tier[rng.randrange(len(tier))]
    return chosen


def score_allocation(
    allocation: DateSlotAllocation,
    *,
    history: Optional[GenerationHistory] = None,
) -> AllocationScore:
    """
    Lower is better.
    Penalties are computed from the produced seat assignments and room grids.
    """
    same_course_pairs = 0
    worst_case_pairs = 0
    single_seat_benches = 0
    red_rooms: Set[str] = set()

    for room in allocation.rooms:
        for r in range(room.rows):
            for c in range(room.cols):
                a, b = room.grid[r][c]
                if (a is None) ^ (b is None):
                    single_seat_benches += 1
                if room.course_grid is None or room.meta_grid is None:
                    continue
                ca, cb = room.course_grid[r][c]
                ma, mb = room.meta_grid[r][c]
                if ca and cb and ca == cb:
                    same_course_pairs += 1
                    if ma and mb and ma.joining_year == mb.joining_year and ma.branch_code == mb.branch_code:
                        worst_case_pairs += 1
                        red_rooms.add(room.room_number)

    repeat_room = 0
    repeat_seat = 0
    repeat_mate = 0
    if history is not None:
        assignments = extract_seat_assignments(allocation)
        for roll, a in assignments.items():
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

    # Penalize reds not concentrated at the end:
    # if any red room appears before the last room in allocation order, add penalty.
    red_not_last = 0
    if red_rooms and allocation.rooms:
        room_order = [r.room_number for r in allocation.rooms]
        last_room = room_order[-1]
        if last_room in red_rooms:
            red_not_last = len([rn for rn in red_rooms if rn != last_room])
        else:
            red_not_last = len(red_rooms)

    internal_empty_benches, side_serial_inversions = _allocation_walk_metrics(allocation)

    # Worst-case dominates; other terms only break ties among equal worst-case counts.
    total = (
        500_000 * worst_case_pairs
        + 50_000 * internal_empty_benches
        + 800 * side_serial_inversions
        + 220 * same_course_pairs
        + 2200 * repeat_seat
        + 900 * repeat_mate
        + 120 * repeat_room
        + 10 * single_seat_benches
        + 12_000 * red_not_last
    )
    return AllocationScore(
        total=total,
        same_course_pairs=same_course_pairs,
        worst_case_pairs=worst_case_pairs,
        single_seat_benches=single_seat_benches,
        repeat_room=repeat_room,
        repeat_seat=repeat_seat,
        repeat_mate=repeat_mate,
        red_not_last=red_not_last,
        internal_empty_benches=internal_empty_benches,
        side_serial_inversions=side_serial_inversions,
    )

def _is_overflow(student_count: int, rooms: Dict[str, dict]) -> bool:
    """
    Overflow means total demand exceeds total available seating across all rooms.
    Only in this case we allow same-course pairing as a last resort.
    """
    total_capacity = 0
    for cfg in rooms.values():
        try:
            total_capacity += int(cfg.get("capacity", 0))
        except Exception:
            continue
    return student_count > total_capacity


_ROLL_RE = re.compile(
    r"^(?P<yy>\d{2})(?P<program>(?:PHD|[a-zA-Z]))(?P<branch>[a-zA-Z]{2})(?P<serial>\d+)$",
    re.IGNORECASE,
)


def parse_roll_meta(roll: str) -> RollMeta:
    """
    Parse roll numbers like 24bcs132 or 25PHDEC05 into:
      joining_year=24, program='b' or 'phd', branch_code='cs', serial=132
    """
    m = _ROLL_RE.match(str(roll).strip())
    if not m:
        raise AllocationError(f"Invalid roll number format: {roll}")
    return RollMeta(
        joining_year=int(m.group("yy")),
        program=m.group("program").lower(),
        branch_code=m.group("branch").lower(),
        serial=int(m.group("serial")),
    )


def _stable_student_key(s: StudentExam) -> tuple:
    # Senior first (smaller joining_year = older batch)
    return (s.meta.joining_year, s.meta.branch_code, s.meta.serial, s.roll, s.course_code)


def _pick_first_available(
    candidates_sorted: Sequence[int],
    unseated: set[int],
    predicate,
) -> Optional[int]:
    for cid in candidates_sorted:
        if cid not in unseated:
            continue
        if predicate(cid):
            return cid
    return None


def rough_min_same_cohort_worst_benches_lower_bound(
    n_by_joining_year_branch: Dict[Tuple[int, str], int],
) -> int:
    """
    For a **single shared course** slot, a coarse lower bound on benches where **both**
    seats must come from the same ``(joining_year, branch_code)`` bucket (often
    worst-case if course matches). Uses only counts, not full pairing.

    If the largest bucket has ``n`` and total is ``N``, at least ``2n - N`` students
    from that bucket cannot be matched to distinct outsiders; they consume at least
    ``(2n - N) // 2`` full benches of two bucket members (one may remain as a half-bench).
    """
    if not n_by_joining_year_branch:
        return 0
    n_max = max(n_by_joining_year_branch.values())
    n_total = sum(n_by_joining_year_branch.values())
    excess = 2 * n_max - n_total
    if excess <= 0:
        return 0
    return excess // 2


def pair_students_for_benches(
    students: Sequence[StudentExam],
    *,
    allow_same_course_everywhere: bool,
    allow_same_course_if_forced: bool = False,
    rng: Optional[random.Random] = None,
    history: Optional[GenerationHistory] = None,
) -> Tuple[List[Tuple[Optional[str], Optional[str]]], List[str]]:
    """
    Returns (benches, unseated_rolls).

    Bench pairing preferences (best -> worst), enforcing course separation until forced:
      1) different joining year
      2) same year, different branch
      3) same year + same branch, different course
      4) last resort: same course, but **other** ``(joining_year, branch_code)`` queues are
         exhausted before taking seat B from the anchor’s own cohort (avoids ``24BCS130|24BCS131``
         while ``24BEC*`` / ``24BDS*`` still remain).

    When ``rng`` is set, each cohort deque is cyclically rotated once at the start so serial
    ``…001`` is not always the first head for that group (any year/branch, e.g. future ``25BCS``).
    With ``rng is None``, queues stay in sorted order for tests.

    Among tied choices for the next seat-A cohort, prefer a queue head that can still
    use (1)–(3) so forced same-group same-course benches move toward the tail of the bench
    stream (no post-hoc reordering of the master sequence).
    """
    if not students:
        return [], []

    # Deterministic, policy-driven pairing.
    #
    # For each chosen "A", pick "B" by strict priority:
    #   1) different joining year
    #   2) same year, different branch
    #   3) same year, same branch, different course
    #   4) last resort: same course — first from **other** cohorts only, then anchor cohort
    #
    # Note: we still preserve within-group roll order by using per-(year,branch) queues.
    ordered = sorted(students, key=_stable_student_key)

    # Build deques per (year, branch) to preserve order inside each group.
    group_queues: Dict[tuple[int, str], deque[StudentExam]] = {}
    for s in ordered:
        group_queues.setdefault((s.meta.joining_year, s.meta.branch_code), deque()).append(s)

    if rng is not None:
        for q in group_queues.values():
            if len(q) > 1:
                rot = rng.randrange(len(q))
                for _ in range(rot):
                    q.append(q.popleft())

    def _branch_priority_map(key_list: List[tuple[int, str]]) -> Dict[str, int]:
        """
        Dynamic branch order: larger remaining cohorts first (any of cs/ds/ec/…),
        then alphabetical tie-break. Lets the dominant branch for this exam
        (e.g. EC-heavy vs CS-heavy) lead instead of a fixed cs→ds→ec rule.
        """
        if not key_list:
            return {}
        tot: Dict[str, int] = defaultdict(int)
        for k in key_list:
            tot[k[1]] += key_size(k)
        branches = sorted({k[1] for k in key_list}, key=lambda b: (-tot[b], str(b).lower()))
        return {b: i for i, b in enumerate(branches)}

    def total_remaining() -> int:
        return sum(len(q) for q in group_queues.values())

    def non_empty_keys() -> List[tuple[int, str]]:
        return [k for k, q in group_queues.items() if q]

    def key_size(k: tuple[int, str]) -> int:
        return len(group_queues.get(k, deque()))

    active_a_key: Optional[tuple[int, str]] = None

    def peek_take_from_keys(
        keys: List[tuple[int, str]],
        *,
        anchor: StudentExam,
        avoid_course: Optional[str],
        allow_same_course: bool,
    ) -> bool:
        """Whether ``take_from_keys`` would take someone (deterministic; no RNG, no pop)."""
        anchor_ds24 = (
            anchor.meta.joining_year == 24 and anchor.meta.branch_code.lower() == "ds"
        )

        def front_metrics(k: tuple[int, str]) -> Tuple[int, int, int, Tuple[int, int, str], int]:
            q = group_queues.get(k)
            if not q:
                return (99, 99, 99, (99, 99, ""), 0)
            sk = (anchor.meta.joining_year, anchor.meta.branch_code)
            if k == sk and q[0].roll == anchor.roll:
                if len(q) < 2:
                    return (99, 99, 99, (99, 99, ""), 0)
                front = q[1]
            else:
                front = q[0]
            worst = 1 if _is_worst_case_adjacent_students(anchor, front) else 0
            rep_mate = 0
            if history is not None:
                prev = history.mates_seen.get(anchor.roll)
                if prev and front.roll in prev:
                    rep_mate = 1
            same_course = 1 if (avoid_course is not None and front.course_code == avoid_course) else 0
            yy, br = k[0], str(k[1]).lower()
            if anchor_ds24 and yy == 23:
                mate_order = {"ec": 0, "cs": 1, "ds": 2}.get(br, 9)
                cohort_pri = (-yy, mate_order, br)
            else:
                cr = _cohort_policy_rank((k[0], k[1]))
                cohort_pri = (cr[0], 0, cr[1])
            # Prefer **smaller** remaining same-year other-branch queues first so scarce
            # mates (e.g. 24BDS) pair to 24BCS before huge 24BEC blocks absorb every anchor;
            # ``-key_size`` would always open the largest branch first and could skip BDS.
            pool_tie = key_size(k)
            return (worst, rep_mate, same_course, cohort_pri, pool_tie)

        keys_sorted = sorted(keys, key=front_metrics)
        for k in keys_sorted:
            q = group_queues.get(k)
            if not q:
                continue
            sk = (anchor.meta.joining_year, anchor.meta.branch_code)
            if k == sk and q[0].roll == anchor.roll:
                if len(q) < 2:
                    continue
                front = q[1]
            else:
                front = q[0]
            if allow_same_course:
                return True
            if avoid_course is None or front.course_code != avoid_course:
                return True
        return False

    def take_from_keys(
        keys: List[tuple[int, str]],
        *,
        anchor: StudentExam,
        avoid_course: Optional[str],
        allow_same_course: bool,
    ) -> Optional[StudentExam]:
        anchor_ds24 = (
            anchor.meta.joining_year == 24 and anchor.meta.branch_code.lower() == "ds"
        )

        def front_metrics(k: tuple[int, str]) -> Tuple[int, int, int, Tuple[int, int, str], int]:
            q = group_queues.get(k)
            if not q:
                return (99, 99, 99, (99, 99, ""), 0)
            front = q[0]
            worst = 1 if _is_worst_case_adjacent_students(anchor, front) else 0
            rep_mate = 0
            if history is not None:
                prev = history.mates_seen.get(anchor.roll)
                if prev and front.roll in prev:
                    rep_mate = 1
            same_course = 1 if (avoid_course is not None and front.course_code == avoid_course) else 0
            # For 24BDS-led benches, prefer 23BEC (ec) then 23BCS (cs) as year-diff mates so
            # the right column reads one cohort block before the next (global cs-vs-ec sort
            # would pick cs first). Other anchors keep the generic cohort rank.
            yy, br = k[0], str(k[1]).lower()
            if anchor_ds24 and yy == 23:
                mate_order = {"ec": 0, "cs": 1, "ds": 2}.get(br, 9)
                cohort_pri = (-yy, mate_order, br)
            else:
                cr = _cohort_policy_rank((k[0], k[1]))
                cohort_pri = (cr[0], 0, cr[1])
            pool_tie = key_size(k)
            return (worst, rep_mate, same_course, cohort_pri, pool_tie)

        def _tie_serial(k: tuple[int, str]) -> int:
            q = group_queues.get(k)
            if not q:
                return 10**9
            return q[0].meta.serial

        keys_sorted = sorted(keys, key=front_metrics)
        if keys_sorted:
            top_n = min(8, len(keys_sorted))
            top = keys_sorted[:top_n]
            rest = keys_sorted[top_n:]
            top_sorted = sorted(top, key=front_metrics)
            best_pen = front_metrics(top_sorted[0])
            best = [k for k in top_sorted if front_metrics(k) == best_pen]
            best = sorted(best, key=_tie_serial)
            keys_sorted = best + [k for k in top_sorted if k not in set(best)] + rest

        for k in keys_sorted:
            q = group_queues.get(k)
            if not q:
                continue
            # Strict sequence constraint: we may only take from the front of each group queue.
            # This ensures a group runs 001..N in order, without wraps or skipping.
            front = q[0]
            if allow_same_course:
                return q.popleft()
            if avoid_course is None or front.course_code != avoid_course:
                return q.popleft()
        return None

    def anchor_has_non_worst_partner(a: StudentExam) -> bool:
        """True if priorities 1–3 can still seat this anchor (not forced into same-group same-course)."""
        keys_year_diff = [k for k in non_empty_keys() if k[0] != a.meta.joining_year]
        if peek_take_from_keys(
            keys_year_diff,
            anchor=a,
            avoid_course=None if allow_same_course_everywhere else a.course_code,
            allow_same_course=allow_same_course_everywhere,
        ):
            return True
        if peek_take_from_keys(keys_year_diff, anchor=a, avoid_course=None, allow_same_course=False):
            return True
        keys_branch_diff = [
            k
            for k in non_empty_keys()
            if k[0] == a.meta.joining_year and k[1] != a.meta.branch_code
        ]
        if peek_take_from_keys(
            keys_branch_diff,
            anchor=a,
            avoid_course=None if allow_same_course_everywhere else a.course_code,
            allow_same_course=allow_same_course_everywhere,
        ):
            return True
        if peek_take_from_keys(keys_branch_diff, anchor=a, avoid_course=None, allow_same_course=False):
            return True
        same_group_key = (a.meta.joining_year, a.meta.branch_code)
        return peek_take_from_keys(
            [same_group_key],
            anchor=a,
            avoid_course=None if allow_same_course_everywhere else a.course_code,
            allow_same_course=allow_same_course_everywhere,
        )

    def pick_next_a() -> StudentExam:
        """
        Pick A in a way that finishes one (year,branch) completely before moving
        to another. This preserves continuous roll sequences per branch.

        When both ``(24, \"ds\")`` and ``(23, \"cs\")`` queues are non-empty (24BDS* and
        23BCS* students), seat A is always taken from **24BDS** first until that queue
        empties. Otherwise the default size-based sort opens a long ``(23BCS, 24BCS)``
        block first, consumes every 23BCS as seat A, and later 24BDS rows can only pair
        with same-year ``24BCS`` on seat B — which breaks vertical cohort blocks on the
        sheet under DS-led columns.
        """
        nonlocal active_a_key
        if active_a_key is None or not group_queues.get(active_a_key):
            keys = non_empty_keys()
            br_rank = _branch_priority_map(keys)
            # When both 24BDS and 23BCS cohorts are still open, always take seat A from
            # 24BDS first until that queue empties. Otherwise the default branch-size sort
            # leads with the huge (23BCS, 24BCS) block, every 23BCS is consumed as seat A,
            # and later 24BDS rows can only pair with same-year 24BCS — splices CS under a
            # partly filled 23BEC column on the sheet.
            ds_key = (24, "ds")
            bcs23_key = (23, "cs")  # 23BCS* rolls (branch_code is "cs", not "bcs")
            if (
                ds_key in group_queues
                and group_queues[ds_key]
                and bcs23_key in group_queues
                and group_queues[bcs23_key]
            ):
                active_a_key = ds_key
            else:
                ranked = sorted(
                    keys,
                    key=lambda kk: (br_rank[kk[1]], kk[0], -key_size(kk), kk[1]),
                )
                r0 = br_rank[ranked[0][1]]
                tier = [k for k in ranked if br_rank[k[1]] == r0]
                tier_good = [k for k in tier if anchor_has_non_worst_partner(group_queues[k][0])]
                tier_bad = [k for k in tier if k not in tier_good]
                pref = tier_good + tier_bad
                if rng is None:
                    active_a_key = pref[0]
                else:
                    top_n = min(3, len(pref))
                    active_a_key = pref[rng.randrange(top_n)]
        return group_queues[active_a_key].popleft()

    benches_out: List[Tuple[Optional[str], Optional[str]]] = []

    while total_remaining() > 0:
        a = pick_next_a()
        if total_remaining() == 0:
            benches_out.append((a.roll, None))
            break

        # Priority 1: different year (and prefer different course)
        keys_year_diff = [k for k in non_empty_keys() if k[0] != a.meta.joining_year]
        # Optimization: try to avoid same-course when possible (unless relaxed mode),
        # but don't fail the priority if it's not available.
        b = take_from_keys(
            keys_year_diff,
            anchor=a,
            avoid_course=None if allow_same_course_everywhere else a.course_code,
            allow_same_course=allow_same_course_everywhere,
        )
        if b is None:
            # For priority (1) we do NOT enforce different course; only year matters.
            b = take_from_keys(keys_year_diff, anchor=a, avoid_course=None, allow_same_course=False)

        # Priority 2: same year, different branch (and prefer different course)
        if b is None:
            keys_branch_diff = [
                k
                for k in non_empty_keys()
                if k[0] == a.meta.joining_year and k[1] != a.meta.branch_code
            ]
            # Optimization: try to avoid same-course when possible (unless relaxed mode),
            # but don't fail the priority if it's not available.
            b = take_from_keys(
                keys_branch_diff,
                anchor=a,
                avoid_course=None if allow_same_course_everywhere else a.course_code,
                allow_same_course=allow_same_course_everywhere,
            )
            if b is None:
                # For priority (2) we do NOT enforce different course; only branch matters.
                b = take_from_keys(keys_branch_diff, anchor=a, avoid_course=None, allow_same_course=False)

        # Priority 3: same year, same branch, different course (within same group)
        if b is None:
            same_group_key = (a.meta.joining_year, a.meta.branch_code)
            b = take_from_keys(
                [same_group_key],
                anchor=a,
                avoid_course=None if allow_same_course_everywhere else a.course_code,
                allow_same_course=allow_same_course_everywhere,
            )

        # Priority 4 (worst): same-course allowed, but other cohorts before anchor cohort
        if b is None:
            allow_same = bool(allow_same_course_everywhere or allow_same_course_if_forced)
            sk = (a.meta.joining_year, a.meta.branch_code)
            other_keys = [k for k in non_empty_keys() if k != sk]
            if other_keys:
                b = take_from_keys(
                    other_keys,
                    anchor=a,
                    avoid_course=a.course_code,
                    allow_same_course=allow_same,
                )
                if b is None:
                    b = take_from_keys(
                        other_keys,
                        anchor=a,
                        avoid_course=None,
                        allow_same_course=True,
                    )
            if b is None:
                b = take_from_keys(
                    non_empty_keys(),
                    anchor=a,
                    avoid_course=a.course_code,
                    allow_same_course=allow_same,
                )
                if b is None:
                    b = take_from_keys(
                        non_empty_keys(),
                        anchor=a,
                        avoid_course=None,
                        allow_same_course=True,
                    )

        if b is None and total_remaining() > 0:
            b = take_from_keys(
                non_empty_keys(),
                anchor=a,
                avoid_course=None,
                allow_same_course=True,
            )

        benches_out.append((a.roll, b.roll if b else None))

    return benches_out, []


def _bench_worst_delta_on_b_swap(
    out: List[Tuple[Optional[str], Optional[str]]],
    i: int,
    j: int,
    *,
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
) -> int:
    """Change in worst-case count if seat B is moved from bench j to half-bench i."""
    ai, _bi = out[i]
    aj, bj = out[j]
    old_w = int(_is_worst_case_bench(out[i], roll_to_course, roll_to_meta)) + int(
        _is_worst_case_bench(out[j], roll_to_course, roll_to_meta)
    )
    new_w = int(_is_worst_case_bench((ai, bj), roll_to_course, roll_to_meta)) + int(
        _is_worst_case_bench((aj, None), roll_to_course, roll_to_meta)
    )
    return old_w - new_w


def _reduce_half_benches_by_b_swap(
    benches: List[Tuple[Optional[str], Optional[str]]],
    *,
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
) -> List[Tuple[Optional[str], Optional[str]]]:
    """Move seat B from a full bench onto a half-bench when it does not increase red count."""
    out = list(benches)
    n = len(out)
    half_indices = [i for i in range(n) if out[i][0] and not out[i][1]]
    if not half_indices:
        return out
    full_indices = [j for j in range(n) if out[j][0] and out[j][1]]

    max_rounds = 16
    partner_window = 40
    for _ in range(max_rounds):
        improved = False
        for i in half_indices:
            ai, bi = out[i]
            if not ai or bi:
                continue
            partners = _bounded_bench_partners(i, full_indices, window=partner_window)
            best_delta = 0
            best_j: Optional[int] = None
            for j in partners:
                if j == i:
                    continue
                delta = _bench_worst_delta_on_b_swap(
                    out, i, j, roll_to_course=roll_to_course, roll_to_meta=roll_to_meta
                )
                if delta > best_delta:
                    best_delta = delta
                    best_j = j
            if best_j is not None:
                aj, bj = out[best_j]
                out[i] = (ai, bj)
                out[best_j] = (aj, None)
                improved = True
                break
        if not improved:
            break
        half_indices = [i for i in range(n) if out[i][0] and not out[i][1]]
        full_indices = [j for j in range(n) if out[j][0] and out[j][1]]
        if not half_indices:
            break
    return out


def allocate_to_rooms(
    benches: Sequence[Tuple[Optional[str], Optional[str]]],
    *,
    rooms_in_order: Sequence[tuple[str, dict]],
    seats_per_bench: int = 2,
    roll_to_course: Optional[Dict[str, str]] = None,
    roll_to_meta: Optional[Dict[str, RollMeta]] = None,
    rng: Optional[random.Random] = None,
) -> Tuple[List[RoomAllocation], List[str]]:
    """
    Streams bench pairs into rooms sequentially, respecting each room's capacity cap.

    Fill order: **wrapped column-major** from the **top-left** (``r0 = 0``, ``c0 = 0``):
    COL1 left to right, then wrap to the next column after each full column of rows.
    If ``capacity`` does not use every seat slot in the grid (``fill_limit < rows*cols*2``),
    unused cells pack at the **end** of the walk — typically the bottom of the **last**
    column (e.g. 56 seats in an 8×4×2 room leaves four empty bench rows in COL4).

    ``rng`` is accepted for API compatibility; grid walk does not randomize start position
    (that would read as right-to-left or scrambled column order on the sheet). Within each logical
    column (``rows`` consecutive cells), seat **A** and seat **B** (when present) each
    follow an initial cohort phase (year+branch) with **at most one** controlled
    transition to a second phase on that side, so one column can show e.g. a long
    24BCS block on the left while the right column steps through two 23* cohorts
    without forcing an early column break. A **third** phase on the same side in
    the same column still **places** the bench (dense fill) so no empty row appears
    between occupied benches; the column may then show three phase runs on that side.

    If capacity < rows*cols*seats_per_bench, only the first ``capacity`` seats in fill
    order are used; remaining seats stay empty.
    """
    roll_to_course_d = roll_to_course or {}
    roll_to_meta_d = roll_to_meta or {}
    bench_idx = 0
    room_allocations: List[RoomAllocation] = []

    for room_number, cfg in rooms_in_order:
        rows = int(cfg["rows"])
        cols = int(cfg["cols"])
        capacity = int(cfg["capacity"])

        total_seat_slots = rows * cols * seats_per_bench
        fill_limit = min(capacity, total_seat_slots)
        bench_limit = (fill_limit + (seats_per_bench - 1)) // seats_per_bench  # ceil(fill_limit/2)

        # Build empty grid
        grid: List[List[Tuple[Optional[str], Optional[str]]]] = [
            [(None, None) for _ in range(cols)] for _ in range(rows)
        ]

        # Always COL1 → COL2 → … so roll sequence reads left-to-right across the room.
        r0, c0 = 0, 0

        positions = _room_fill_positions(rows, cols, bench_limit)

        col_a_phase: Optional[Tuple[int, str]] = None
        col_a_transition_used = False
        col_b_phase: Optional[Tuple[int, str]] = None
        col_b_transition_used = False
        placed_benches = 0

        pos_i = 0
        while pos_i < len(positions):
            if bench_idx >= len(benches):
                break

            r, c = positions[pos_i]
            row_in_col = pos_i % rows
            if row_in_col == 0:
                col_a_phase = None
                col_a_transition_used = False
                col_b_phase = None
                col_b_transition_used = False

            a, b_val = benches[bench_idx]
            pha = _bench_phase_id((a, None), roll_to_meta_d)

            phb: Optional[Tuple[int, str]] = None
            if b_val:
                phb = _bench_phase_id((b_val, None), roll_to_meta_d)

            next_a = col_a_phase
            next_at = col_a_transition_used
            if next_a is None:
                next_a = pha
            elif pha == next_a:
                pass
            elif not next_at:
                next_a = pha
                next_at = True
            else:
                next_a = pha

            next_b = col_b_phase
            next_bt = col_b_transition_used
            if b_val and phb is not None:
                if next_b is None:
                    next_b = phb
                elif phb == next_b:
                    pass
                elif not next_bt:
                    next_b = phb
                    next_bt = True
                else:
                    next_b = phb

            col_a_phase, col_a_transition_used = next_a, next_at
            col_b_phase, col_b_transition_used = next_b, next_bt
            bench_idx += 1
            placed_benches += 1
            if (placed_benches * seats_per_bench) > fill_limit:
                b_val = None
            grid[r][c] = (a, b_val)
            pos_i += 1

        course_grid: Optional[List[List[Tuple[Optional[str], Optional[str]]]]] = None
        if roll_to_course is not None:
            course_grid = [[(None, None) for _ in range(cols)] for _ in range(rows)]
            for rr in range(rows):
                for cc in range(cols):
                    ra, rb = grid[rr][cc]
                    ca = roll_to_course.get(ra) if ra else None
                    cb = roll_to_course.get(rb) if rb else None
                    course_grid[rr][cc] = (ca, cb)

        meta_grid: Optional[List[List[Tuple[Optional[RollMeta], Optional[RollMeta]]]]] = None
        if roll_to_meta is not None:
            meta_grid = [[(None, None) for _ in range(cols)] for _ in range(rows)]
            for rr in range(rows):
                for cc in range(cols):
                    ra, rb = grid[rr][cc]
                    ma = roll_to_meta.get(ra) if ra else None
                    mb = roll_to_meta.get(rb) if rb else None
                    meta_grid[rr][cc] = (ma, mb)

        room_allocations.append(
            RoomAllocation(
                room_number=str(room_number),
                rows=rows,
                cols=cols,
                capacity=capacity,
                grid=grid,
                course_grid=course_grid,
                meta_grid=meta_grid,
            )
        )

        if bench_idx >= len(benches):
            break

    remaining: List[str] = []
    for i in range(bench_idx, len(benches)):
        a, b = benches[i]
        if a:
            remaining.append(a)
        if b:
            remaining.append(b)

    return room_allocations, remaining


def _phase_bucket_sort_key(
    bb: Tuple[Optional[str], Optional[str]],
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
    first_pos: Dict[Tuple[Optional[str], Optional[str]], int],
) -> Tuple[int, int, int, Tuple[int, int, int, int, str, int, int, int, int]]:
    """Primary order: seat A year, branch block rank, A serial — then ``_placement_stream_key``."""
    a, _b = bb
    if not a or a not in roll_to_meta:
        return (10**9, 99, 10**9) + ((10**6,) * 9)
    ma = roll_to_meta[a]
    return (
        ma.joining_year,
        _year_branch_block_rank(ma.branch_code.lower()),
        ma.serial,
        *_placement_stream_key(bb, roll_to_course, roll_to_meta, first_pos),
    )


def _concat_benches_by_phase_perm(
    benches: List[Tuple[Optional[str], Optional[str]]],
    phase_order: Tuple[Tuple[int, str], ...],
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
) -> List[Tuple[Optional[str], Optional[str]]]:
    first_pos: Dict[Tuple[Optional[str], Optional[str]], int] = {}
    for i, bench in enumerate(benches):
        first_pos.setdefault(bench, i)
    buckets: Dict[Tuple[int, str], List[Tuple[Optional[str], Optional[str]]]] = defaultdict(list)
    for b in benches:
        buckets[_bench_phase_id(b, roll_to_meta)].append(b)
    out: List[Tuple[Optional[str], Optional[str]]] = []
    for ph in phase_order:
        blk = buckets.pop(ph, [])
        blk.sort(
            key=lambda bb: _phase_bucket_sort_key(bb, roll_to_course, roll_to_meta, first_pos),
        )
        out.extend(blk)
    for ph in sorted(buckets.keys(), key=lambda t: (-t[0], _year_branch_block_rank(t[1]), t[1])):
        blk = buckets[ph]
        blk.sort(
            key=lambda bb: _phase_bucket_sort_key(bb, roll_to_course, roll_to_meta, first_pos),
        )
        out.extend(blk)
    return out


def _pick_best_phase_order_stream(
    benches: List[Tuple[Optional[str], Optional[str]]],
    *,
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
    rooms_in_order: Sequence[tuple[str, dict]],
    date: str,
    slot: Literal["FN", "AN"],
    history: Optional[GenerationHistory],
) -> List[Tuple[Optional[str], Optional[str]]]:
    """
    Try all permutations of seat-A phase ids (bounded); pick the bench order that
    scores best after a dry-run ``allocate_to_rooms`` (deterministic grid start).

    Permutations are evaluated with **largest seat-A phase first** up front so ties
    favour long contiguous cohort runs; room walk order can still vary via ``rng``
    in ``allocate_date_slot``.
    """
    if len(benches) <= 1:
        return list(benches)
    phase_set = {_bench_phase_id(b, roll_to_meta) for b in benches}
    counts = _bench_phase_counts(benches, roll_to_meta)
    phases_by_size = sorted(
        phase_set,
        key=lambda ph: (-counts.get(ph, 0), -ph[0], _year_branch_block_rank(ph[1])),
    )
    if len(phases_by_size) > 8:
        # Factorial search is impractical; keep a single deterministic phase-major order.
        return _concat_benches_by_phase_perm(
            list(benches), tuple(phases_by_size), roll_to_course, roll_to_meta
        )
    phases_t = tuple(sorted(phase_set, key=lambda ph: (ph[0], _year_branch_block_rank(ph[1]), ph[1])))
    size_first_perm = tuple(phases_by_size)
    perm_list = list(permutations(phases_t))
    perm_list = [p for p in perm_list if _perm_respects_year_branch_block_order(p)]
    if not perm_list:
        perm_list = list(permutations(phases_t))
    perm_list.sort(key=lambda p: (0 if p == size_first_perm else 1, p))
    _MAX_PHASE_PERM_TRIES = 24
    if len(perm_list) > _MAX_PHASE_PERM_TRIES:
        perm_list = perm_list[:_MAX_PHASE_PERM_TRIES]

    def _fast_layout_key(alloc: DateSlotAllocation) -> Tuple[int, int, int]:
        gaps, inv = _allocation_walk_metrics(alloc)
        wc = 0
        for room in alloc.rooms:
            if room.meta_grid is None or room.course_grid is None:
                continue
            for r in range(room.rows):
                for c in range(room.cols):
                    ma, mb = room.meta_grid[r][c]
                    ca, cb = room.course_grid[r][c]
                    if (
                        ca
                        and cb
                        and ca == cb
                        and ma
                        and mb
                        and ma.joining_year == mb.joining_year
                        and ma.branch_code == mb.branch_code
                    ):
                        wc += 1
        return (wc, gaps, inv)

    ranked: List[Tuple[Tuple[int, int, int], List[Tuple[Optional[str], Optional[str]]]]] = []
    for perm in perm_list:
        stream = _concat_benches_by_phase_perm(list(benches), perm, roll_to_course, roll_to_meta)
        rooms, rem = allocate_to_rooms(
            stream,
            rooms_in_order=rooms_in_order,
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
            rng=None,
        )
        alloc = DateSlotAllocation(date=str(date), slot=slot, rooms=rooms, unseated=sorted(rem))
        ranked.append((_fast_layout_key(alloc), stream))

    ranked.sort(key=lambda t: t[0])
    best_stream: List[Tuple[Optional[str], Optional[str]]] = ranked[0][1]
    best_key: Optional[Tuple[int, ...]] = None
    for _fast_k, stream in ranked[:5]:
        rooms, rem = allocate_to_rooms(
            stream,
            rooms_in_order=rooms_in_order,
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
            rng=None,
        )
        alloc = DateSlotAllocation(date=str(date), slot=slot, rooms=rooms, unseated=sorted(rem))
        s = score_allocation(alloc, history=history)
        k = _lexicographic_pick_key(s)
        if best_key is None or k < best_key:
            best_key = k
            best_stream = stream
        if (
            s.worst_case_pairs == 0
            and s.internal_empty_benches == 0
            and s.side_serial_inversions == 0
        ):
            break
    return best_stream


def _partition_benches_into_seat_a_strips(
    benches: List[Tuple[Optional[str], Optional[str]]],
    roll_to_meta: Dict[str, RollMeta],
) -> List[List[Tuple[Optional[str], Optional[str]]]]:
    """
    Split into **strips** with **minimal cuts**: a new strip only when seat **A**'s cohort
    ``(joining_year, branch_code)`` changes (serial gaps inside the same cohort do **not**
    cut). Missing/unknown seat A ends the current strip and becomes a length-1 strip.
    This keeps almost the whole same-cohort run as **one** strip unless another cohort
    appears on seat A (typically **0 or 1** cut per long same-cohort block in practice).
    """
    strips: List[List[Tuple[Optional[str], Optional[str]]]] = []
    cur: List[Tuple[Optional[str], Optional[str]]] = []
    last_key: Optional[Tuple[int, str]] = None

    for bench in benches:
        a, _b = bench
        if not a or a not in roll_to_meta:
            if cur:
                strips.append(cur)
                cur = []
            last_key = None
            strips.append([bench])
            continue
        ma = roll_to_meta[a]
        key = (ma.joining_year, ma.branch_code.lower())
        if cur and last_key != key:
            strips.append(cur)
            cur = []
        cur.append(bench)
        last_key = key
    if cur:
        strips.append(cur)
    return strips


def _reorder_bench_strips_tail_worst(
    benches: List[Tuple[Optional[str], Optional[str]]],
    *,
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
    rng: Optional[random.Random],
) -> List[Tuple[Optional[str], Optional[str]]]:
    """
    Permute **only** whole strips: worst-heavy strips tend **later**, deterministically.
    Reject the reorder if it increases per-side serial inversions vs the input stream.
    """
    _ = rng
    if len(benches) <= 1:
        return benches
    strips = _partition_benches_into_seat_a_strips(benches, roll_to_meta)
    if len(strips) <= 1:
        return benches

    baseline_inv = _count_bench_stream_side_serial_inversions(benches, roll_to_meta)

    scored: List[Tuple[int, int, List[Tuple[Optional[str], Optional[str]]]]] = []
    for strip in strips:
        w = sum(
            1
            for bb in strip
            if _is_worst_case_bench(bb, roll_to_course, roll_to_meta)
        )
        has_w = 1 if w > 0 else 0
        scored.append((has_w, w, strip))

    order = sorted(range(len(scored)), key=lambda i: (scored[i][0], scored[i][1]))
    candidate = [bb for i in order for bb in scored[i][2]]
    if _count_bench_stream_side_serial_inversions(candidate, roll_to_meta) <= baseline_inv:
        return candidate
    return benches


def _prefer_newer_joining_year_seat_a(
    bench: Tuple[Optional[str], Optional[str]],
    roll_to_meta: Dict[str, RollMeta],
) -> Tuple[Optional[str], Optional[str]]:
    """
    Put the **newer** joining year on seat A when both seats are the same branch so
    phase bucketing and column reads follow ``24BCS*`` on the left before ``23BCS*``
    mates (pairing sometimes emitted the older roll as A for queue reasons).
    """
    a, b = bench
    if not a or not b or a not in roll_to_meta or b not in roll_to_meta:
        return bench
    ma, mb = roll_to_meta[a], roll_to_meta[b]
    if (
        mb.joining_year > ma.joining_year
        and ma.branch_code.lower() == mb.branch_code.lower()
    ):
        return (b, a)
    return bench


def allocate_date_slot(
    *,
    date: str,
    slot: Literal["FN", "AN"],
    students: Sequence[tuple[str, str]],  # (roll, course_code)
    rooms: Dict[str, dict],
    room_order: Optional[Sequence[str]] = None,
    allow_same_course_everywhere: bool = False,
    rng: Optional[random.Random] = None,
    history: Optional[GenerationHistory] = None,
) -> DateSlotAllocation:
    """
    Build benches from ``pair_students_for_benches``, optionally **swap seat B** between
    two benches to cut Excel-red pairs while leaving each seat A unchanged, then reorder
    for placement heuristics, pick a phase stream, and fill rooms in column-major order.

    **Sequence:** only **strip** moves are allowed for tail-red concentration: after phase
    ordering, we partition into maximal seat-A runs that change only when **cohort**
    ``(joining_year, branch)`` changes—**no** extra cuts on serial gaps—then **permute
    those whole strips** when ``rng`` is set. We do **not** reorder arbitrary chunks, split
    inside a strip, or globally separate every worst-case bench from non-worst—order
    **inside** each strip stays strict.

    Use ``allocate_date_slot_best_of_k`` with a larger ``k`` to search pairing/rotation
    outcomes; strip reorder is an additional tail-red concentration step.
    """
    student_objs: List[StudentExam] = []
    roll_to_course: Dict[str, str] = {}
    roll_to_meta: Dict[str, RollMeta] = {}
    for roll, course_code in students:
        roll_str = str(roll)
        course_str = str(course_code).upper()
        roll_to_course[roll_str] = course_str
        roll_to_meta[roll_str] = parse_roll_meta(roll_str)
        student_objs.append(
            StudentExam(
                roll=roll_str,
                course_code=course_str,
                meta=roll_to_meta[roll_str],
            )
        )

    benches, unpaired = pair_students_for_benches(
        student_objs,
        allow_same_course_everywhere=allow_same_course_everywhere,
        allow_same_course_if_forced=_is_overflow(len(student_objs), rooms),
        rng=rng,
        history=history,
    )

    benches = [_prefer_newer_joining_year_seat_a(b, roll_to_meta) for b in benches]

    benches = _minimize_worst_benches_by_cross_b_swaps(
        list(benches),
        roll_to_course=roll_to_course,
        roll_to_meta=roll_to_meta,
    )
    benches = _reduce_half_benches_by_b_swap(
        benches,
        roll_to_course=roll_to_course,
        roll_to_meta=roll_to_meta,
    )

    benches = _reorder_benches_for_placement(
        list(benches),
        roll_to_course=roll_to_course,
        roll_to_meta=roll_to_meta,
        rng=rng,
    )

    # Strip-level reorder (when rng is set) permutes whole seat-A cohort strips; we still
    # avoid arbitrary per-bench shuffles that would scramble order inside a strip.

    def room_sort_key(room_num: str) -> int:
        digits = "".join(ch for ch in str(room_num) if ch.isdigit())
        return int(digits) if digits else 0

    room_numbers = list(rooms.keys())
    if room_order:
        # Use provided order, but keep only known rooms (no rotation; explicit override).
        ordered = [r for r in room_order if r in rooms]
    else:
        R = sorted(room_numbers, key=room_sort_key)
        # Cyclic campus order for physical fill: same sequence as numeric sort, but
        # start at a random offset so early benches are not always C202-first.
        if rng is not None and R:
            k = rng.randrange(len(R))
            ordered = R[k:] + R[:k]
        else:
            ordered = R

    rooms_in_order = [(rn, rooms[rn]) for rn in ordered]
    benches = _pick_best_phase_order_stream(
        list(benches),
        roll_to_course=roll_to_course,
        roll_to_meta=roll_to_meta,
        rooms_in_order=rooms_in_order,
        date=str(date),
        slot=slot,
        history=history,
    )
    benches = _reorder_bench_strips_tail_worst(
        benches,
        roll_to_course=roll_to_course,
        roll_to_meta=roll_to_meta,
        rng=rng,
    )
    room_allocs, overflow_unseated = allocate_to_rooms(
        benches,
        rooms_in_order=rooms_in_order,
        roll_to_course=roll_to_course,
        roll_to_meta=roll_to_meta,
        rng=rng,
    )

    # Unpaired from pairing stage + overflow from capacity stage
    unseated = sorted(set(unpaired + overflow_unseated))

    return DateSlotAllocation(
        date=str(date),
        slot=slot,
        rooms=room_allocs,
        unseated=unseated,
    )

