"""
Generate dummy student registrations for the seating-arrangement project.

Rules:
- 4th-sem (deterministic; every student gets every listed course):
    24bcs001..24bcs170 -> CS206, CS265, CS266, CS267, CS304
    24bds001..24bds085 -> DA263, DA264, DA265
    24bec001..24bec085 -> EC255, EC264, EC265, EC267, EC268, EC301
- 6th-sem (random; each student picks exactly 5 courses from the
  6th-sem pool, picking at most one course per (date, slot)):
    23bcs001..23bcs170, 23bds001..23bds085, 23bec001..23bec085

Outputs:
- Input/student_data.csv (header: Roll Number,Registered Course)
- Input/student_data.xlsx (same two columns, styled)

Run:
    py tools/generate_dummy_students.py
"""

from __future__ import annotations

import csv
import random
import secrets
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from ingestion import load_timetable

FOURTH_SEM_BCS_COURSES = ["CS206", "CS265", "CS266", "CS267", "CS304"]
FOURTH_SEM_BDS_COURSES = ["DA263", "DA264", "DA265"]
FOURTH_SEM_BEC_COURSES = ["EC255", "EC264", "EC265", "EC267", "EC268", "EC301"]

FOURTH_SEM_COURSES: set[str] = (
    set(FOURTH_SEM_BCS_COURSES)
    | set(FOURTH_SEM_BDS_COURSES)
    | set(FOURTH_SEM_BEC_COURSES)
)

SIXTH_SEM_PICK = 5

BCS_COUNT = 170
BDS_COUNT = 85
BEC_COUNT = 85


def _roll(prefix: str, idx: int) -> str:
    return f"{prefix}{idx:03d}"


def _build_courses_by_slot(
    timetable_df: pd.DataFrame, course_pool: set[str]
) -> Dict[Tuple[str, str], List[str]]:
    by_slot: Dict[Tuple[str, str], List[str]] = defaultdict(list)
    for _, row in timetable_df.iterrows():
        course = str(row["course_code"]).strip().upper()
        if course not in course_pool:
            continue
        date = str(row["date"]).strip()
        slot = str(row["slot"]).strip()
        if course not in by_slot[(date, slot)]:
            by_slot[(date, slot)].append(course)
    return dict(by_slot)


def _course_to_slot(timetable_df: pd.DataFrame) -> Dict[str, Tuple[str, str]]:
    mapping: Dict[str, Tuple[str, str]] = {}
    for _, row in timetable_df.iterrows():
        course = str(row["course_code"]).strip().upper()
        date = str(row["date"]).strip()
        slot = str(row["slot"]).strip()
        mapping[course] = (date, slot)
    return mapping


def _generate_fourth_sem_rows() -> List[Tuple[str, str]]:
    rows: List[Tuple[str, str]] = []
    for i in range(1, BCS_COUNT + 1):
        roll = _roll("24bcs", i)
        for course in FOURTH_SEM_BCS_COURSES:
            rows.append((roll, course))
    for i in range(1, BDS_COUNT + 1):
        roll = _roll("24bds", i)
        for course in FOURTH_SEM_BDS_COURSES:
            rows.append((roll, course))
    for i in range(1, BEC_COUNT + 1):
        roll = _roll("24bec", i)
        for course in FOURTH_SEM_BEC_COURSES:
            rows.append((roll, course))
    return rows


def _generate_sixth_sem_rows(
    rng: random.Random,
    sixth_courses_by_slot: Dict[Tuple[str, str], List[str]],
) -> List[Tuple[str, str]]:
    rows: List[Tuple[str, str]] = []
    slots = sorted(sixth_courses_by_slot.keys())
    if len(slots) < SIXTH_SEM_PICK:
        raise RuntimeError(
            f"Need at least {SIXTH_SEM_PICK} 6th-sem (date, slot) pairs but found {len(slots)}."
        )

    sixth_sem_rolls: List[str] = []
    for prefix, count in (("23bcs", BCS_COUNT), ("23bds", BDS_COUNT), ("23bec", BEC_COUNT)):
        for i in range(1, count + 1):
            sixth_sem_rolls.append(_roll(prefix, i))

    for roll in sixth_sem_rolls:
        chosen_slots = rng.sample(slots, SIXTH_SEM_PICK)
        chosen_slots.sort()
        for slot in chosen_slots:
            course = rng.choice(sixth_courses_by_slot[slot])
            rows.append((roll, course))
    return rows


def _write_csv(rows: List[Tuple[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["Roll Number", "Registered Course"])
        for roll, course in rows:
            writer.writerow([roll, course])


def _write_xlsx(rows: List[Tuple[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "Students"

    thin = Side(style="thin", color="CCCCCC")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill("solid", fgColor="1F2937")
    header_font = Font(bold=True, color="FFFFFF")
    center = Alignment(horizontal="center", vertical="center")

    headers = ["Roll Number", "Registered Course"]
    for col_idx, value in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col_idx, value=value)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center
        cell.border = border

    for row_idx, (roll, course) in enumerate(rows, start=2):
        for col_idx, value in enumerate([roll, course], start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            cell.alignment = center
            cell.border = border

    ws.freeze_panes = "A2"
    ws.column_dimensions[get_column_letter(1)].width = 16
    ws.column_dimensions[get_column_letter(2)].width = 22

    wb.save(path)


def _verify_no_per_student_conflicts(
    rows: List[Tuple[str, str]], course_to_slot: Dict[str, Tuple[str, str]]
) -> List[str]:
    seen: Dict[str, set[Tuple[str, str]]] = defaultdict(set)
    bad: List[str] = []
    for roll, course in rows:
        slot = course_to_slot.get(course)
        if slot is None:
            continue
        if slot in seen[roll]:
            bad.append(f"{roll} has two exams in {slot}")
        else:
            seen[roll].add(slot)
    return bad


def _print_report(rows: List[Tuple[str, str]]) -> None:
    print(f"total registrations: {len(rows)}")

    by_branch: Dict[str, set[str]] = defaultdict(set)
    for roll, _ in rows:
        prefix = roll[:5]
        by_branch[prefix].add(roll)
    for prefix in ("24bcs", "24bds", "24bec", "23bcs", "23bds", "23bec"):
        print(f"  {prefix}: {len(by_branch.get(prefix, set()))} unique students")

    counts = Counter(course for _, course in rows)
    print("per-course student counts:")
    for course in sorted(counts.keys()):
        print(f"  {course}: {counts[course]}")


def main() -> None:
    # Full randomness by default (new dataset each run) while staying deterministic
    # within a single run and still enforcing all constraints.
    rng = random.Random(secrets.randbits(64))

    timetable_path = ROOT_DIR / "Input" / "course_data.csv"
    timetable_df = load_timetable(str(timetable_path))

    all_courses = {str(c).strip().upper() for c in timetable_df["course_code"].unique()}
    sixth_pool = all_courses - FOURTH_SEM_COURSES

    sixth_courses_by_slot = _build_courses_by_slot(timetable_df, sixth_pool)
    course_to_slot = _course_to_slot(timetable_df)

    fourth_rows = _generate_fourth_sem_rows()
    sixth_rows = _generate_sixth_sem_rows(rng, sixth_courses_by_slot)
    rows = fourth_rows + sixth_rows

    bad = _verify_no_per_student_conflicts(rows, course_to_slot)
    if bad:
        print("ERROR: per-student (date, slot) conflicts detected:")
        for line in bad[:10]:
            print(f"  {line}")
        sys.exit(1)

    out_csv = ROOT_DIR / "Input" / "student_data.csv"
    _write_csv(rows, out_csv)

    print(f"wrote {out_csv}")
    _print_report(rows)
    print("conflict check: OK")


if __name__ == "__main__":
    main()
