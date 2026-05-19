from __future__ import annotations

import argparse
import io
import random
import secrets
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from ingestion import (
    build_exam_roster_by_date_slot,
    build_rooms_dict,
    load_rooms,
    load_students,
    load_timetable,
    validate_rooms,
)
from seating.allocate import allocate_slot_best_of_k
from seating.config import AllocationMode
from seating.excel_renderer import build_workbook
from seating.history import GenerationHistory, extract_seat_assignments
from seating.scoring import score_allocation
from seating.summary import build_slot_summary


def safe_write_bytes(path: Path, content: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(50):
        candidate = path if attempt == 0 else path.with_name(f"{path.stem}_{attempt}{path.suffix}")
        try:
            candidate.write_bytes(content)
            return candidate
        except PermissionError:
            continue
    raise PermissionError(f"Unable to write file (locked): {path}")


def safe_write_text(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(50):
        candidate = path if attempt == 0 else path.with_name(f"{path.stem}_{attempt}{path.suffix}")
        try:
            candidate.write_text(content, encoding="utf-8")
            return candidate
        except PermissionError:
            continue
    raise PermissionError(f"Unable to write file (locked): {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Regenerate seating plans from Input/")
    parser.add_argument(
        "--mode",
        choices=("balanced", "strict"),
        default="balanced",
        help="balanced (default): controlled tail conflicts; strict: minimize conflicts",
    )
    args = parser.parse_args()
    mode: AllocationMode = args.mode  # type: ignore[assignment]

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
    summary_csv: list[str] = [
        "date,slot,mode,students,conflict_benches,half_benches,repeat_room,"
        "repeat_seat,repeat_mate,internal_empty,internal_half,empty_seats,"
        "fragmentation,utilization_pct,rooms_used,score\n",
    ]

    regen_seed = secrets.randbits(64)
    generation_rng = random.Random(regen_seed)
    history = GenerationHistory()
    print(f"Regenerate mode={mode} seed={regen_seed}")
    print(
        f"{'date':<12} {'slot':<4} {'stud':>5} {'conf':>5} {'half':>5} "
        f"{'r_rm':>5} {'r_st':>5} {'r_mt':>5} {'empty':>6} {'rooms':>6} {'util%':>7}"
    )
    print("-" * 86)

    for date in sorted(roster_by_date_slot.keys()):
        for slot in ["FN", "AN"]:
            if slot not in roster_by_date_slot[date]:
                continue
            roster = roster_by_date_slot[date][slot]
            if not roster:
                continue

            safe_date = date.replace("/", "-").replace("\\", "-").replace(":", "-")
            print(f"allocating {safe_date} {slot} ({len(roster)} students)...", flush=True)

            allocation, _score = allocate_slot_best_of_k(
                date=date,
                slot=slot,  # type: ignore[arg-type]
                students=roster,
                rooms=rooms,
                k=20,
                rng=generation_rng,
                mode=mode,
            )
            score = score_allocation(allocation, mode=mode, history=history)
            summary = build_slot_summary(
                allocation,
                student_count=len(roster),
                empty_seat_slots=score.empty_seat_slots,
                repeat_room=score.repeat_room,
                repeat_seat=score.repeat_seat,
                repeat_mate=score.repeat_mate,
            )
            history.record(extract_seat_assignments(allocation))

            print(
                f"{safe_date:<12} {slot:<4} {summary.total_students:>5} "
                f"{summary.conflict_benches:>5} {summary.half_benches:>5} "
                f"{score.repeat_room:>5} {score.repeat_seat:>5} {score.repeat_mate:>5} "
                f"{summary.empty_seat_slots:>6} "
                f"{len(summary.rooms_used):>6} {summary.utilization_pct:>7.1f}"
            )
            summary_csv.append(
                f"{safe_date},{slot},{mode},{summary.total_students},"
                f"{summary.conflict_benches},{summary.half_benches},"
                f"{score.repeat_room},{score.repeat_seat},{score.repeat_mate},"
                f"{score.internal_empty_benches},{score.internal_half_benches},"
                f"{summary.empty_seat_slots},{score.stream_fragmentation},"
                f"{summary.utilization_pct:.2f},{len(summary.rooms_used)},"
                f"{score.total}\n"
            )

            wb = build_workbook(
                date=date,
                slot=slot,  # type: ignore[arg-type]
                rooms=allocation.rooms,
                summary=summary,
            )
            buf = io.BytesIO()
            wb.save(buf)
            filename = f"{safe_date}_{slot}.xlsx"
            safe_write_bytes(out_dir / filename, buf.getvalue())

            for roll in allocation.unseated:
                unseated_rows.append(f"{safe_date},{slot},{roll}")

    safe_write_text(out_dir / "unseated.csv", "\n".join(unseated_rows) + "\n")
    safe_write_text(out_dir / "allocation_summary.csv", "".join(summary_csv))
    print(f"\nWrote Excel files to {out_dir}")


if __name__ == "__main__":
    main()
