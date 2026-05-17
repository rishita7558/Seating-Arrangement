"""
Allocation checks report (same scoring as regenerate, shared GenerationHistory).

Writes: output/allocation_checks_report.csv
Columns: date,slot,worst_case,repeat_seat,repeat_mate,repeat_room,same_course

Does not build Excel (faster than full regenerate). Keep loop in sync with
tools/regenerate_from_input.py (k, history, allow_relaxed).
"""

from __future__ import annotations

import random
import secrets
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from allocator import GenerationHistory, allocate_date_slot_best_of_k, extract_seat_assignments
from ingestion import (
    build_exam_roster_by_date_slot,
    build_rooms_dict,
    load_rooms,
    load_students,
    load_timetable,
    validate_rooms,
)

CSV_HEADER = (
    "date,slot,worst_case,internal_gaps,serial_inversions,"
    "repeat_seat,repeat_mate,repeat_room,same_course\n"
)


def main() -> None:
    root = ROOT_DIR
    input_dir = root / "Input"
    out_dir = root / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    timetable = load_timetable(str(input_dir / "course_data.csv"))
    students = load_students(str(input_dir / "student_data.csv"))
    rooms = build_rooms_dict(validate_rooms(load_rooms(str(input_dir / "classroom_data.csv"))))
    roster_by_date_slot = build_exam_roster_by_date_slot(timetable, students)

    regen_seed = secrets.randbits(64)
    generation_rng = random.Random(regen_seed)
    history = GenerationHistory()
    k = 64

    lines = [CSV_HEADER]
    print(f"RNG seed: {regen_seed}  (k={k}, shared GenerationHistory)\n")
    print(
        f"{'date':<12} {'slot':<4} {'worst_case':>10} {'int_gaps':>9} {'inv':>6} "
        f"{'repeat_seat':>11} {'repeat_mate':>11} {'repeat_room':>11} {'same_course':>11}"
    )
    print("-" * 95)

    for date in sorted(roster_by_date_slot.keys()):
        for slot in ["FN", "AN"]:
            if slot not in roster_by_date_slot[date]:
                continue
            roster = roster_by_date_slot[date][slot]
            if not roster:
                continue
            unique_courses = {course for _, course in roster}
            allow_relaxed = len(unique_courses) <= 1

            allocation, score = allocate_date_slot_best_of_k(
                date=date,
                slot=slot,  # type: ignore[arg-type]
                students=roster,
                rooms=rooms,
                allow_same_course_everywhere=allow_relaxed,
                history=history,
                k=k,
                rng=generation_rng,
            )
            history.record(extract_seat_assignments(allocation))

            safe_date = date.replace("/", "-").replace("\\", "-").replace(":", "-")
            lines.append(
                f"{safe_date},{slot},{score.worst_case_pairs},"
                f"{score.internal_empty_benches},{score.side_serial_inversions},"
                f"{score.repeat_seat},{score.repeat_mate},{score.repeat_room},"
                f"{score.same_course_pairs}\n"
            )
            print(
                f"{safe_date:<12} {slot:<4} {score.worst_case_pairs:>10} "
                f"{score.internal_empty_benches:>9} {score.side_serial_inversions:>6} "
                f"{score.repeat_seat:>11} {score.repeat_mate:>11} "
                f"{score.repeat_room:>11} {score.same_course_pairs:>11}"
            )

    out_path = out_dir / "allocation_checks_report.csv"
    out_path.write_text("".join(lines), encoding="utf-8")
    print("-" * 95)
    print(f"Wrote {out_path.relative_to(root)}")


if __name__ == "__main__":
    main()
