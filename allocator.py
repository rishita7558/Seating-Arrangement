from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from collections import deque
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


def _reorder_benches_for_placement(
    benches: List[Tuple[Optional[str], Optional[str]]],
    *,
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
    rng: Optional[random.Random],
) -> List[Tuple[Optional[str], Optional[str]]]:
    """
    Order benches for sequential room fill (C202 first): non-worst-case pairs first,
    same-course same-year same-branch pairs last so reds cluster in later rooms.
    Tie-break with rng when present. Room repeat across days is not optimized here
    (selection + repeat_seat penalty handle that).
    """
    if len(benches) <= 1:
        return list(benches)

    enriched: List[Tuple[int, float, int, Tuple[Optional[str], Optional[str]]]] = []
    for i, bench in enumerate(benches):
        w = 1 if _is_worst_case_bench(bench, roll_to_course, roll_to_meta) else 0
        tie = rng.random() if rng is not None else 0.0
        enriched.append((w, tie, i, bench))
    enriched.sort(key=lambda t: (t[0], t[1], t[2]))
    return [t[3] for t in enriched]


def _first_worst_bench_index(
    benches: Sequence[Tuple[Optional[str], Optional[str]]],
    roll_to_course: Dict[str, str],
    roll_to_meta: Dict[str, RollMeta],
) -> int:
    for i, bench in enumerate(benches):
        if _is_worst_case_bench(bench, roll_to_course, roll_to_meta):
            return i
    return len(benches)


def _history_has_records(history: Optional[GenerationHistory]) -> bool:
    if history is None:
        return False
    if history.rooms_seen:
        return True
    if history.seats_seen:
        return True
    if history.mates_seen:
        return True
    return False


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


def _is_worst_case_adjacent_students(a: StudentExam, b: StudentExam) -> bool:
    """Same course + same joining year + same branch (Excel red / worst-case bench)."""
    if a.course_code != b.course_code:
        return False
    return a.meta.joining_year == b.meta.joining_year and a.meta.branch_code == b.meta.branch_code


def _lexicographic_pick_key(s: AllocationScore) -> Tuple[int, ...]:
    """
    Waterfall selection among K candidates (lower tuple is better):

    1) worst_case_pairs — cannot trade away for anything else
    2) repeat_seat — exact same bench later (highest Check-2 priority)
    3) repeat_mate, repeat_room — other cross-slot comfort
    4) red_not_last — cluster reds toward last sheet
    5) same_course_pairs, single_seat_benches — within-slot quality
    6) total — weighted aggregate tie-breaker

    Random choice only when two candidates match this entire tuple (diversity / Check 1).
    """
    return (
        s.worst_case_pairs,
        s.repeat_seat,
        s.repeat_mate,
        s.repeat_room,
        s.red_not_last,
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

    # Worst-case dominates; other terms only break ties among equal worst-case counts.
    total = (
        500_000 * worst_case_pairs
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
      4) last resort only: same course (allowed only if no alternative exists)
    """
    if not students:
        return [], []

    # Deterministic, policy-driven pairing.
    #
    # For each chosen "A", pick "B" by strict priority:
    #   1) different joining year
    #   2) same year, different branch
    #   3) same year, same branch, different course
    #   4) worst case: same year, same branch, same course (only if nothing else exists)
    #
    # Note: we still preserve within-group roll order by using per-(year,branch) queues.
    ordered = sorted(students, key=_stable_student_key)

    # Build deques per (year, branch) to preserve order inside each group.
    group_queues: Dict[tuple[int, str], deque[StudentExam]] = {}
    for s in ordered:
        group_queues.setdefault((s.meta.joining_year, s.meta.branch_code), deque()).append(s)

    # Note: we intentionally do NOT randomize per-group starting offsets here.
    # Keeping deterministic per-(year,branch) queues makes the output match
    # the reference schedules (stable stream merge; worst-case tends to cluster
    # toward the end rather than appearing in the middle).

    # Branch ordering for "finish a branch then next" visual continuity.
    # Smaller rank = earlier preference.
    branch_rank: Dict[str, int] = {"cs": 0, "ds": 1, "ec": 2}
    def _branch_rank(b: str) -> int:
        return branch_rank.get(str(b).lower(), 99)

    def total_remaining() -> int:
        return sum(len(q) for q in group_queues.values())

    def non_empty_keys() -> List[tuple[int, str]]:
        return [k for k, q in group_queues.items() if q]

    def key_size(k: tuple[int, str]) -> int:
        return len(group_queues.get(k, deque()))

    active_a_key: Optional[tuple[int, str]] = None
    def pick_next_a() -> StudentExam:
        """
        Pick A in a way that finishes one (year,branch) completely before moving
        to another. This preserves continuous roll sequences per branch.
        """
        nonlocal active_a_key
        if active_a_key is None or not group_queues.get(active_a_key):
            keys = non_empty_keys()
            # Choose next group deterministically: senior year first, then preferred branches,
            # then largest group (stable-ish), then branch code.
            ranked = sorted(
                keys,
                key=lambda kk: (kk[0], _branch_rank(kk[1]), -key_size(kk), kk[1]),
            )
            if rng is None:
                active_a_key = ranked[0]
            else:
                # Controlled randomness: choose among the top few ranked groups.
                # This keeps the preference ordering intact while avoiding the same
                # exact stream alignment across runs.
                top_n = min(6, len(ranked))
                active_a_key = ranked[rng.randrange(top_n)]
        return group_queues[active_a_key].popleft()

    def take_from_keys(
        keys: List[tuple[int, str]],
        *,
        anchor: StudentExam,
        avoid_course: Optional[str],
        allow_same_course: bool,
    ) -> Optional[StudentExam]:
        def front_metrics(k: tuple[int, str]) -> Tuple[int, int, int, int]:
            q = group_queues.get(k)
            if not q:
                return (99, 99, 99, 0)
            front = q[0]
            worst = 1 if _is_worst_case_adjacent_students(anchor, front) else 0
            rep_mate = 0
            if history is not None:
                prev = history.mates_seen.get(anchor.roll)
                if prev and front.roll in prev:
                    rep_mate = 1
            same_course = 1 if (avoid_course is not None and front.course_code == avoid_course) else 0
            neg_size = -key_size(k)
            return (worst, rep_mate, same_course, neg_size)

        def base_geo(k: tuple[int, str]) -> Tuple[int, int, int, str]:
            return (k[0], _branch_rank(k[1]), -key_size(k), k[1])

        keys_sorted = sorted(keys, key=lambda kk: (front_metrics(kk), base_geo(kk)))
        if rng is not None and keys_sorted:
            # Wider search among queue heads → more chances to avoid worst-case pairs.
            top_n = min(8, len(keys_sorted))
            top = keys_sorted[:top_n]
            rest = keys_sorted[top_n:]
            top_sorted = sorted(top, key=front_metrics)
            best_pen = front_metrics(top_sorted[0])
            best = [k for k in top_sorted if front_metrics(k) == best_pen]
            rng.shuffle(best)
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

        # Priority 4 (worst): any remaining student, even same course
        if b is None:
            # Only allow same-course adjacency here (or globally relaxed mode).
            # First try to avoid same-course if the policy requires it, then fall back.
            allow_same = bool(allow_same_course_everywhere or allow_same_course_if_forced)
            b = take_from_keys(non_empty_keys(), anchor=a, avoid_course=a.course_code, allow_same_course=allow_same)
            if b is None:
                b = take_from_keys(non_empty_keys(), anchor=a, avoid_course=None, allow_same_course=True)

        benches_out.append((a.roll, b.roll if b else None))

    return benches_out, []


def allocate_to_rooms(
    benches: Sequence[Tuple[Optional[str], Optional[str]]],
    *,
    rooms_in_order: Sequence[tuple[str, dict]],
    seats_per_bench: int = 2,
    roll_to_course: Optional[Dict[str, str]] = None,
    roll_to_meta: Optional[Dict[str, RollMeta]] = None,
) -> Tuple[List[RoomAllocation], List[str]]:
    """
    Streams bench pairs into rooms sequentially, respecting each room's capacity cap.

    If capacity < rows*cols*seats_per_bench, only the first `capacity` seats in fill order are used;
    remaining seats stay empty.
    """
    # Place benches as atomic units in room order.
    # This preserves "flow" within each seat position (A-stream and B-stream)
    # and avoids visually breaking sequences by alternating A/B seats globally.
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

        # Fill in strict column-wise order:
        # top->bottom within a column (front->back), then left->right across columns.
        #
        # This matches the institutional expectation that sequential roll numbers
        # appear "behind" each other in the same column rather than side-by-side.
        benches_filled = 0
        for c in range(cols):
            for r in range(rows):
                if benches_filled >= bench_limit:
                    break
                a: Optional[str] = None
                b_val: Optional[str] = None
                if bench_idx < len(benches):
                    a, b_val = benches[bench_idx]
                bench_idx += 1
                benches_filled += 1

                # Respect an odd fill_limit (rare because capacities are even, but keep correct).
                # If we're at the last allowed seat, drop the B seat.
                if (benches_filled * seats_per_bench) > fill_limit:
                    b_val = None

                grid[r][c] = (a, b_val)
            if benches_filled >= bench_limit:
                break

        course_grid: Optional[List[List[Tuple[Optional[str], Optional[str]]]]] = None
        if roll_to_course is not None:
            course_grid = [[(None, None) for _ in range(cols)] for _ in range(rows)]
            for r in range(rows):
                for c in range(cols):
                    ra, rb = grid[r][c]
                    ca = roll_to_course.get(ra) if ra else None
                    cb = roll_to_course.get(rb) if rb else None
                    course_grid[r][c] = (ca, cb)

        meta_grid: Optional[List[List[Tuple[Optional[RollMeta], Optional[RollMeta]]]]] = None
        if roll_to_meta is not None:
            meta_grid = [[(None, None) for _ in range(cols)] for _ in range(rows)]
            for r in range(rows):
                for c in range(cols):
                    ra, rb = grid[r][c]
                    ma = roll_to_meta.get(ra) if ra else None
                    mb = roll_to_meta.get(rb) if rb else None
                    meta_grid[r][c] = (ma, mb)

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

        # Stop early if we've consumed all benches.
        if bench_idx >= len(benches):
            break

    # Any remaining seated candidates beyond room capacity become unseated.
    remaining: List[str] = []
    for i in range(bench_idx, len(benches)):
        a, b = benches[i]
        if a:
            remaining.append(a)
        if b:
            remaining.append(b)

    return room_allocations, remaining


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

    # Extra variation for single-course slots: swap seat sides within a bench.
    # This keeps strict roll sequence intact (no skipping), but changes the
    # physical seat identity across runs (left/right) to reduce copying risk.
    if allow_same_course_everywhere and rng is not None:
        benches = [(b, a) if (a and b and rng.randrange(2) == 1) else (a, b) for (a, b) in benches]

    benches = _reorder_benches_for_placement(
        list(benches),
        roll_to_course=roll_to_course,
        roll_to_meta=roll_to_meta,
        rng=rng,
    )

    # Global bench rotation: random full rotation destroys history-aware ordering.
    # When we already have exam history, skip rotation and rely on ordering + best-of-K.
    if rng is not None and benches:
        if _history_has_records(history):
            pass
        else:
            # Preserve tail of worst-case benches in late rooms while varying early layout (Check 1).
            fi = _first_worst_bench_index(benches, roll_to_course, roll_to_meta)
            if fi > 1:
                rotation = rng.randrange(fi)
                if rotation:
                    benches = benches[rotation:] + benches[:rotation]
            elif fi == 0 and len(benches) > 1:
                rotation = rng.randrange(len(benches))
                if rotation:
                    benches = benches[rotation:] + benches[:rotation]

    def room_sort_key(room_num: str) -> int:
        digits = "".join(ch for ch in str(room_num) if ch.isdigit())
        return int(digits) if digits else 0

    room_numbers = list(rooms.keys())
    if room_order:
        # Use provided order, but keep only known rooms
        ordered = [r for r in room_order if r in rooms]
    else:
        ordered = sorted(room_numbers, key=room_sort_key)

    rooms_in_order = [(rn, rooms[rn]) for rn in ordered]
    room_allocs, overflow_unseated = allocate_to_rooms(
        benches,
        rooms_in_order=rooms_in_order,
        roll_to_course=roll_to_course,
        roll_to_meta=roll_to_meta,
    )

    # Unpaired from pairing stage + overflow from capacity stage
    unseated = sorted(set(unpaired + overflow_unseated))

    return DateSlotAllocation(
        date=str(date),
        slot=slot,
        rooms=room_allocs,
        unseated=unseated,
    )

