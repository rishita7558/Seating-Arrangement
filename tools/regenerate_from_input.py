import io
import random
import secrets
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from allocator import GenerationHistory, allocate_date_slot_best_of_k, extract_seat_assignments
from excel_renderer import build_workbook_for_date_slot
from ingestion import (
    build_exam_roster_by_date_slot,
    build_rooms_dict,
    load_rooms,
    load_students,
    load_timetable,
    validate_rooms,
)


def safe_write_bytes(path: Path, content: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(0, 50):
        candidate = path if attempt == 0 else path.with_name(f"{path.stem}_{attempt}{path.suffix}")
        try:
            candidate.write_bytes(content)
            return candidate
        except PermissionError:
            continue
    raise PermissionError(f"Unable to write file (locked): {path}")


def safe_write_text(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(0, 50):
        candidate = path if attempt == 0 else path.with_name(f"{path.stem}_{attempt}{path.suffix}")
        try:
            candidate.write_text(content, encoding="utf-8")
            return candidate
        except PermissionError:
            continue
    raise PermissionError(f"Unable to write file (locked): {path}")


def main() -> None:
    root = ROOT_DIR
    input_dir = root / "Input"
    out_dir = root / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    timetable = load_timetable(str(input_dir / "course_data.csv"))
    students = load_students(str(input_dir / "student_data.csv"))
    rooms_df = validate_rooms(load_rooms(str(input_dir / "classroom_data.csv")))
    rooms = build_rooms_dict(rooms_df)

    roster_by_date_slot = build_exam_roster_by_date_slot(timetable, students)

    unseated_rows: list[str] = ["date,slot,roll_number"]

    generated_files: list[str] = []

    generation_rng = random.Random(secrets.randbits(64))
    history = GenerationHistory()

    for date in sorted(roster_by_date_slot.keys()):
        for slot in ["FN", "AN"]:
            if slot not in roster_by_date_slot[date]:
                continue

            roster = roster_by_date_slot[date][slot]
            if not roster:
                continue

            unique_courses = {course for _, course in roster}
            allow_relaxed = len(unique_courses) <= 1

            allocation, _score = allocate_date_slot_best_of_k(
                date=date,
                slot=slot,  # type: ignore[arg-type]
                students=roster,
                rooms=rooms,
                allow_same_course_everywhere=allow_relaxed,
                history=history,
                k=40,
                rng=generation_rng,
            )
            history.record(extract_seat_assignments(allocation))

            wb = build_workbook_for_date_slot(date=date, slot=slot, rooms=allocation.rooms)  # type: ignore[arg-type]
            xlsx_bytes = io.BytesIO()
            wb.save(xlsx_bytes)
            xlsx_bytes.seek(0)

            safe_date = date.replace("/", "-").replace("\\", "-").replace(":", "-")
            filename = f"{safe_date}_{slot}.xlsx"
            final_path = safe_write_bytes(out_dir / filename, xlsx_bytes.read())
            generated_files.append(final_path.name)

            for roll in allocation.unseated:
                unseated_rows.append(f"{safe_date},{slot},{roll}")

    safe_write_text(out_dir / "unseated.csv", "\n".join(unseated_rows) + "\n")

    print(f"generated {len(generated_files)} excel files")
    for name in sorted(generated_files):
        print(name)


if __name__ == "__main__":
    main()

