from __future__ import annotations

import random
from collections import deque
from typing import Deque, Dict, List, Optional, Sequence, Tuple

from seating.config import AllocationMode, allow_same_course_pairing
from seating.flow import CohortKey, cohort_key
from seating.models import Bench, Student


def _build_course_queues(
    students: Sequence[Tuple[str, str]],
) -> Dict[str, Deque[Student]]:
    """Group by course; preserve sorted roll order within each course."""
    by_course: Dict[str, List[Student]] = {}
    for roll, course in students:
        roll_s = str(roll).strip()
        course_s = str(course).strip().upper()
        by_course.setdefault(course_s, []).append(Student(roll_s, course_s))
    queues: Dict[str, Deque[Student]] = {}
    for course, lst in by_course.items():
        lst.sort(key=lambda s: s.roll)
        queues[course] = deque(lst)
    return queues


def _total_remaining(queues: Dict[str, Deque[Student]]) -> int:
    return sum(len(q) for q in queues.values())


def _non_empty_courses(queues: Dict[str, Deque[Student]]) -> List[str]:
    return sorted(c for c, q in queues.items() if q)


def _other_courses(queues: Dict[str, Deque[Student]], anchor_course: str) -> List[str]:
    return [c for c in _non_empty_courses(queues) if c != anchor_course]


def _pick_active_course(
    queues: Dict[str, Deque[Student]],
    current: Optional[str],
) -> str:
    if current and queues.get(current):
        return current
    candidates = _non_empty_courses(queues)
    if not candidates:
        raise RuntimeError("no students left")
    return max(candidates, key=lambda c: (len(queues[c]), c))


def _pop_front_course(
    queues: Dict[str, Deque[Student]],
    course: str,
) -> Student:
    return queues[course].popleft()


def _try_continue_b_stream(
    queues: Dict[str, Deque[Student]],
    anchor: Student,
    *,
    active_b_course: Optional[str],
    active_b_cohort: Optional[CohortKey],
) -> Optional[Student]:
    if active_b_course and active_b_course != anchor.course_code:
        q = queues.get(active_b_course)
        if q:
            return _pop_front_course(queues, active_b_course)

    if active_b_cohort:
        for course in _non_empty_courses(queues):
            if course == anchor.course_code:
                continue
            front = queues[course][0]
            if cohort_key(front.roll) == active_b_cohort:
                return _pop_front_course(queues, course)
    return None


def _pick_new_b_course(
    queues: Dict[str, Deque[Student]],
    anchor: Student,
) -> Optional[str]:
    others = _other_courses(queues, anchor.course_code)
    if not others:
        return None
    return max(others, key=lambda c: (len(queues[c]), queues[c][0].roll, c))


def _pick_same_course_mate(
    queues: Dict[str, Deque[Student]],
    anchor: Student,
) -> Optional[Student]:
    q = queues.get(anchor.course_code)
    if q:
        return _pop_front_course(queues, anchor.course_code)
    return None


def _pick_mate_b(
    queues: Dict[str, Deque[Student]],
    anchor: Student,
    *,
    allow_same_course: bool,
    active_b_course: Optional[str],
    active_b_cohort: Optional[CohortKey],
) -> Optional[Student]:
    continued = _try_continue_b_stream(
        queues,
        anchor,
        active_b_course=active_b_course,
        active_b_cohort=active_b_cohort,
    )
    if continued is not None:
        return continued

    new_course = _pick_new_b_course(queues, anchor)
    if new_course:
        return _pop_front_course(queues, new_course)

    if allow_same_course:
        return _pick_same_course_mate(queues, anchor)
    return None


def consolidate_adjacent_half_benches(benches: List[Bench]) -> List[Bench]:
    """
    Merge consecutive same-course half-benches into one conflict bench (balanced packing).
    """
    out: List[Bench] = []
    i = 0
    while i < len(benches):
        if (
            i + 1 < len(benches)
            and benches[i].is_half
            and benches[i + 1].is_half
            and benches[i].course_a == benches[i + 1].course_a
        ):
            b1, b2 = benches[i], benches[i + 1]
            out.append(
                Bench(
                    seat_a=b1.seat_a,
                    seat_b=b2.seat_a,
                    course_a=b1.course_a,
                    course_b=b2.course_a,
                    is_conflict=True,
                )
            )
            i += 2
            continue
        out.append(benches[i])
        i += 1
    return out


def pair_students_into_benches(
    students: Sequence[Tuple[str, str]],
    *,
    mode: AllocationMode = "balanced",
    is_overflow: bool = False,
    rng: Optional[random.Random] = None,
) -> List[Bench]:
    if not students:
        return []

    queues = _build_course_queues(students)
    is_single_course = len(queues) <= 1

    if rng is not None:
        for q in queues.values():
            if len(q) > 1:
                rot = rng.randrange(len(q))
                for _ in range(rot):
                    q.append(q.popleft())

    benches: List[Bench] = []
    active_course: Optional[str] = None
    active_b_course: Optional[str] = None
    active_b_cohort: Optional[CohortKey] = None

    while _total_remaining(queues) > 0:
        active_course = _pick_active_course(queues, active_course)
        anchor = _pop_front_course(queues, active_course)

        if anchor.course_code == active_b_course:
            active_b_course = None
            active_b_cohort = None

        others_exist = bool(_other_courses(queues, anchor.course_code))
        allow_same = allow_same_course_pairing(
            mode=mode,
            is_overflow=is_overflow,
            only_anchor_course_remains=not others_exist,
            is_single_course_exam=is_single_course,
        )

        if _total_remaining(queues) == 0:
            benches.append(
                Bench(
                    seat_a=anchor.roll,
                    seat_b=None,
                    course_a=anchor.course_code,
                    course_b=None,
                    is_conflict=False,
                )
            )
            break

        mate = _pick_mate_b(
            queues,
            anchor,
            allow_same_course=allow_same,
            active_b_course=active_b_course,
            active_b_cohort=active_b_cohort,
        )
        if mate is None:
            benches.append(
                Bench(
                    seat_a=anchor.roll,
                    seat_b=None,
                    course_a=anchor.course_code,
                    course_b=None,
                    is_conflict=False,
                )
            )
            active_b_course = None
            active_b_cohort = None
            continue

        is_conflict = mate.course_code == anchor.course_code
        if is_conflict:
            active_b_course = None
            active_b_cohort = None
        else:
            active_b_course = mate.course_code
            active_b_cohort = cohort_key(mate.roll)

        benches.append(
            Bench(
                seat_a=anchor.roll,
                seat_b=mate.roll,
                course_a=anchor.course_code,
                course_b=mate.course_code,
                is_conflict=is_conflict,
            )
        )

    if mode == "balanced":
        from seating.packing import consolidate_half_benches_globally

        benches = consolidate_half_benches_globally(benches)
    return benches
