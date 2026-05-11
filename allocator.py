from __future__ import annotations

import random
import re
from dataclasses import dataclass
from collections import deque
from typing import Dict, Iterable, List, Literal, Optional, Sequence, Tuple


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

    # Special case: relaxed mode (single-course slot): just pair sequentially.
    if allow_same_course_everywhere:
        benches: List[Tuple[Optional[str], Optional[str]]] = []
        q = deque(ordered)
        while q:
            a = q.popleft()
            b = q.popleft() if q else None
            benches.append((a.roll, b.roll if b else None))
        return benches, []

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
                top_n = min(3, len(ranked))
                active_a_key = ranked[rng.randrange(top_n)]
        return group_queues[active_a_key].popleft()

    def take_from_keys(
        keys: List[tuple[int, str]],
        *,
        avoid_course: Optional[str],
        allow_same_course: bool,
    ) -> Optional[StudentExam]:
        # Deterministic: senior year first, then preferred branch order,
        # then largest remaining, then branch code.
        keys_sorted = sorted(keys, key=lambda kk: (kk[0], _branch_rank(kk[1]), -key_size(kk), kk[1]))
        if rng is not None and keys_sorted:
            # Controlled randomness: choose among the top few candidate groups.
            top_n = min(3, len(keys_sorted))
            top = keys_sorted[:top_n]
            rest = keys_sorted[top_n:]
            rng.shuffle(top)
            keys_sorted = top + rest

        for k in keys_sorted:
            q = group_queues.get(k)
            if not q:
                continue
            if allow_same_course:
                return q.popleft()

            if avoid_course is None:
                return q.popleft()

            # Try to find a candidate with different course without destroying order.
            for idx in range(min(25, len(q))):
                if q[idx].course_code != avoid_course:
                    q.rotate(-idx)
                    picked = q.popleft()
                    q.rotate(idx)
                    return picked
        return None

    benches_out: List[Tuple[Optional[str], Optional[str]]] = []

    while total_remaining() > 0:
        a = pick_next_a()
        if total_remaining() == 0:
            benches_out.append((a.roll, None))
            break

        # Priority 1: different year (and prefer different course)
        keys_year_diff = [k for k in non_empty_keys() if k[0] != a.meta.joining_year]
        # Optimization: try to avoid same-course even across years when possible,
        # but don't fail the priority if it's not available.
        b = take_from_keys(keys_year_diff, avoid_course=a.course_code, allow_same_course=False)
        if b is None:
            # For priority (1) we do NOT enforce different course; only year matters.
            b = take_from_keys(keys_year_diff, avoid_course=None, allow_same_course=False)

        # Priority 2: same year, different branch (and prefer different course)
        if b is None:
            keys_branch_diff = [
                k
                for k in non_empty_keys()
                if k[0] == a.meta.joining_year and k[1] != a.meta.branch_code
            ]
            # Optimization: try to avoid same-course even across branches when possible,
            # but don't fail the priority if it's not available.
            b = take_from_keys(keys_branch_diff, avoid_course=a.course_code, allow_same_course=False)
            if b is None:
                # For priority (2) we do NOT enforce different course; only branch matters.
                b = take_from_keys(keys_branch_diff, avoid_course=None, allow_same_course=False)

        # Priority 3: same year, same branch, different course (within same group)
        if b is None:
            same_group_key = (a.meta.joining_year, a.meta.branch_code)
            b = take_from_keys([same_group_key], avoid_course=a.course_code, allow_same_course=False)

        # Priority 4 (worst): any remaining student, even same course
        if b is None:
            # Only allow same-course adjacency here (or globally relaxed mode).
            # First try to avoid same-course if the policy requires it, then fall back.
            allow_same = bool(allow_same_course_everywhere or allow_same_course_if_forced)
            b = take_from_keys(non_empty_keys(), avoid_course=a.course_code, allow_same_course=allow_same)
            if b is None:
                b = take_from_keys(non_empty_keys(), avoid_course=None, allow_same_course=True)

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
    )

    # Deterministic placement: do NOT rotate the bench list.
    # Keeping the bench stream order stable means worst-case (red) benches and
    # any odd singleton land in the last rooms used, matching reference layouts.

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

