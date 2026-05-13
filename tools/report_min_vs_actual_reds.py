"""
Compare:
  * rough_min: single-course-only lower bound from cohort counts (not always tight).
  * reds: worst_case_pairs in the chosen allocation = min over k=64 candidates for that
    slot's RNG draw (then tie-broken by history/repeats when regenerate runs).

One sequential pass matches tools/regenerate_from_input.py (shared GenerationHistory).
"""

from __future__ import annotations

import random
import secrets
import sys
from collections import defaultdict
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from allocator import (
    GenerationHistory,
    allocate_date_slot_best_of_k,
    extract_seat_assignments,
    parse_roll_meta,
    rough_min_same_cohort_worst_benches_lower_bound,
)
from ingestion import (
    build_exam_roster_by_date_slot,
    build_rooms_dict,
    load_rooms,
    load_students,
    load_timetable,
    validate_rooms,
)


def _rough_for_roster(roster: list[tuple[str, str]], single_course: bool) -> str:
    if not single_course:
        return "N/A"
    n_by: dict[tuple[int, str], int] = defaultdict(int)
    for roll, _c in roster:
        m = parse_roll_meta(roll)
        n_by[(m.joining_year, m.branch_code.lower())] += 1
    lb = rough_min_same_cohort_worst_benches_lower_bound(dict(n_by))
    return str(lb)


def main() -> None:
    k = 64
    regen_seed = secrets.randbits(64)
    root = ROOT_DIR
    inp = root / "Input"
    timetable = load_timetable(str(inp / "course_data.csv"))
    students = load_students(str(inp / "student_data.csv"))
    rooms = build_rooms_dict(validate_rooms(load_rooms(str(inp / "classroom_data.csv"))))
    roster_by = build_exam_roster_by_date_slot(timetable, students)

    rng = random.Random(regen_seed)
    history = GenerationHistory()

    print(
        f"k={k}, sequential RNG seed={regen_seed} "
        "(same pattern as regenerate: one RNG, shared history).\n"
        "rough_min = coarse lower bound if entire slot were one shared course (multi-course: N/A).\n"
        "reds = worst_case_pairs counted on the chosen grid = min over k candidates on worst_case, "
        "then tie-breaks; each slot's k tries use fresh bits from this RNG stream.\n"
        "Last regenerate used a different random seed, so xlsx reds may differ from this row.\n"
    )
    print(f"{'date':<12} {'slot':<4} {'crs':>3} {'rough_min':>9} {'reds':>5}")
    print("-" * 40)

    by_date: dict[str, list[tuple[str, int]]] = {}
    for date in sorted(roster_by.keys()):
        for slot in ("FN", "AN"):
            if slot not in roster_by[date]:
                continue
            roster = roster_by[date][slot]
            if not roster:
                continue
            uniq = {c for _, c in roster}
            single = len(uniq) <= 1
            allow_relaxed = single
            rough_s = _rough_for_roster(list(roster), single)

            alloc, score = allocate_date_slot_best_of_k(
                date=date,
                slot=slot,
                students=roster,
                rooms=rooms,
                allow_same_course_everywhere=allow_relaxed,
                history=history,
                k=k,
                rng=rng,
            )
            history.record(extract_seat_assignments(alloc))
            reds = score.worst_case_pairs
            print(f"{date:<12} {slot:<4} {len(uniq):>3} {rough_s:>9} {reds:>5}")
            by_date.setdefault(date, []).append((slot, reds, rough_s))

    print("-" * 40)
    print("Per date (sum of reds over slots this run; rough_min only where both slots single-course):")
    for date in sorted(by_date.keys()):
        total_reds = sum(r for _s, r, _w in by_date[date])
        print(f"  {date}  reds_sum={total_reds}")


if __name__ == "__main__":
    main()
