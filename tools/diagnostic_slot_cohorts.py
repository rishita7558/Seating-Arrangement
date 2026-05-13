"""
Print per-slot cohort counts and a coarse lower bound on unavoidable same-cohort
same-course benches (single-course slots), to tell "math vs bug" apart.

Usage (from repo root):
  python tools/diagnostic_slot_cohorts.py
  python tools/diagnostic_slot_cohorts.py --date 15-04-2026 --slot FN
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from allocator import parse_roll_meta, rough_min_same_cohort_worst_benches_lower_bound
from ingestion import (
    build_exam_roster_by_date_slot,
    load_students,
    load_timetable,
)


def main() -> None:
    p = argparse.ArgumentParser(description="Cohort counts + rough worst-bench lower bound per slot.")
    p.add_argument("--date", default=None, help="e.g. 15-04-2026 (default: all dates)")
    p.add_argument("--slot", default=None, choices=["FN", "AN"], help="default: FN and AN")
    args = p.parse_args()

    root = ROOT_DIR
    input_dir = root / "Input"
    timetable = load_timetable(str(input_dir / "course_data.csv"))
    students = load_students(str(input_dir / "student_data.csv"))
    roster_by_date_slot = build_exam_roster_by_date_slot(timetable, students)

    dates = sorted(roster_by_date_slot.keys())
    if args.date:
        dates = [d for d in dates if d == args.date]
        if not dates:
            print(f"No roster for date {args.date!r}")
            return

    for date in dates:
        slots: list[str] = ["FN", "AN"]
        if args.slot:
            slots = [args.slot]
        for slot in slots:
            if slot not in roster_by_date_slot[date]:
                continue
            roster = roster_by_date_slot[date][slot]
            if not roster:
                continue
            unique_courses = {c for _, c in roster}
            n_by: dict[tuple[int, str], int] = defaultdict(int)
            for roll, _course in roster:
                m = parse_roll_meta(roll)
                n_by[(m.joining_year, m.branch_code.lower())] += 1

            print(f"=== {date} {slot}  (students={len(roster)}, distinct_courses={len(unique_courses)}) ===")
            for key in sorted(n_by.keys(), key=lambda t: (-t[0], t[1])):
                yy, br = key
                print(f"  ({yy:02d}, {br:>2s}): {n_by[key]:4d}")

            if len(unique_courses) <= 1:
                lb = rough_min_same_cohort_worst_benches_lower_bound(dict(n_by))
                print(
                    f"  [single-course slot] rough min same-cohort full benches "
                    f"(often worst if same course): {lb}"
                )
            else:
                print("  [multi-course] rough bound not printed (pairing mixes courses).")
            print()


if __name__ == "__main__":
    main()
