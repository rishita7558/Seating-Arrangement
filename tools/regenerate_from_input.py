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
    physical_order_rows: list[str] = [
        "date,slot,physical_start_room,physical_end_room,xlsx_filename\n",
    ]

    allocation_checks_csv: list[str] = [
        "date,slot,worst_case,internal_gaps,serial_inv,repeat_seat,repeat_mate,"
        "repeat_room,same_course\n",
    ]

    regen_seed = secrets.randbits(64)
    generation_rng = random.Random(regen_seed)
    history = GenerationHistory()

    print(f"regenerate RNG seed: {regen_seed}")
    print(
        f"{'date':<12} {'slot':<4} {'worst':>6} {'gaps':>5} {'inv':>5} "
        f"{'r_seat':>7} {'r_mate':>7} {'r_room':>7} {'same_cr':>8}"
    )
    print("-" * 72)

    for date in sorted(roster_by_date_slot.keys()):
        for slot in ["FN", "AN"]:
            if slot not in roster_by_date_slot[date]:
                continue

            roster = roster_by_date_slot[date][slot]
            if not roster:
                continue

            unique_courses = {course for _, course in roster}
            allow_relaxed = len(unique_courses) <= 1

            safe_date = date.replace("/", "-").replace("\\", "-").replace(":", "-")
            print(f"allocating {safe_date} {slot} ({len(roster)} students)...", flush=True)

            allocation, score = allocate_date_slot_best_of_k(
                date=date,
                slot=slot,  # type: ignore[arg-type]
                students=roster,
                rooms=rooms,
                allow_same_course_everywhere=allow_relaxed,
                history=history,
                k=40,
                rng=generation_rng,
            )
            print(
                f"{safe_date:<12} {slot:<4} {score.worst_case_pairs:>6} "
                f"{score.internal_empty_benches:>5} {score.side_serial_inversions:>5} "
                f"{score.repeat_seat:>7} {score.repeat_mate:>7} {score.repeat_room:>7} "
                f"{score.same_course_pairs:>8}"
            )
            allocation_checks_csv.append(
                f"{safe_date},{slot},{score.worst_case_pairs},"
                f"{score.internal_empty_benches},{score.side_serial_inversions},"
                f"{score.repeat_seat},{score.repeat_mate},{score.repeat_room},"
                f"{score.same_course_pairs}\n"
            )
            history.record(extract_seat_assignments(allocation))

            wb = build_workbook_for_date_slot(date=date, slot=slot, rooms=allocation.rooms)  # type: ignore[arg-type]
            xlsx_bytes = io.BytesIO()
            wb.save(xlsx_bytes)
            xlsx_bytes.seek(0)

            filename = f"{safe_date}_{slot}.xlsx"
            final_path = safe_write_bytes(out_dir / filename, xlsx_bytes.read())
            generated_files.append(final_path.name)

            if allocation.rooms:
                phys_start = allocation.rooms[0].room_number
                phys_end = allocation.rooms[-1].room_number
            else:
                phys_start = ""
                phys_end = ""
            physical_order_rows.append(
                f"{safe_date},{slot},{phys_start},{phys_end},{final_path.name}\n"
            )

            for roll in allocation.unseated:
                unseated_rows.append(f"{safe_date},{slot},{roll}")

    safe_write_text(out_dir / "unseated.csv", "\n".join(unseated_rows) + "\n")
    safe_write_text(out_dir / "physical_room_order.csv", "".join(physical_order_rows))
    safe_write_text(out_dir / "allocation_checks_report.csv", "".join(allocation_checks_csv))

    print("-" * 72)
    print(f"wrote {out_dir / 'allocation_checks_report.csv'}")
    print(f"generated {len(generated_files)} excel files")
    for name in sorted(generated_files):
        print(name)


if __name__ == "__main__":
    main()

