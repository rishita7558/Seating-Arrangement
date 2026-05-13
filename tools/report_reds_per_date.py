"""Print worst_case_pairs (Excel reds) per slot after allocate_date_slot_best_of_k."""

from __future__ import annotations

import random
import secrets
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from allocator import allocate_date_slot_best_of_k
from ingestion import (
    build_exam_roster_by_date_slot,
    build_rooms_dict,
    load_rooms,
    load_students,
    load_timetable,
    validate_rooms,
)


def main() -> None:
    k = 64
    root = ROOT_DIR
    inp = root / "Input"
    timetable = load_timetable(str(inp / "course_data.csv"))
    students = load_students(str(inp / "student_data.csv"))
    rooms = build_rooms_dict(validate_rooms(load_rooms(str(inp / "classroom_data.csv"))))
    roster_by = build_exam_roster_by_date_slot(timetable, students)
    rng = random.Random(secrets.randbits(64))

    print(f"k={k} (same as tools/regenerate_from_input.py). Metric: worst_case_pairs (reds).\n")
    print(f"{'date':<12} {'slot':<4} {'students':>8} {'courses':>4} {'reds':>6}")
    print("-" * 44)

    by_date: dict[str, list[tuple[str, int]]] = {}
    for date in sorted(roster_by.keys()):
        for slot in ("FN", "AN"):
            if slot not in roster_by[date]:
                continue
            roster = roster_by[date][slot]
            if not roster:
                continue
            uniq = {c for _, c in roster}
            allow_relaxed = len(uniq) <= 1
            _alloc, score = allocate_date_slot_best_of_k(
                date=date,
                slot=slot,
                students=roster,
                rooms=rooms,
                allow_same_course_everywhere=allow_relaxed,
                history=None,
                k=k,
                rng=random.Random(rng.getrandbits(64)),
            )
            reds = score.worst_case_pairs
            print(f"{date:<12} {slot:<4} {len(roster):>8} {len(uniq):>4} {reds:>6}")
            by_date.setdefault(date, []).append((slot, reds))

    print("-" * 44)
    print(f"{'date':<12} {'FN':>6} {'AN':>6} {'sum':>6}  (least reds this run achieves per slot)")
    for date in sorted(by_date.keys()):
        fn = next((r for s, r in by_date[date] if s == "FN"), None)
        an = next((r for s, r in by_date[date] if s == "AN"), None)
        sm = (fn or 0) + (an or 0)
        fns = "" if fn is None else str(fn)
        ans = "" if an is None else str(an)
        print(f"{date:<12} {fns:>6} {ans:>6} {sm:>6}")


if __name__ == "__main__":
    main()
