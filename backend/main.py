import os
import random
import sys
import tempfile
import io
import zipfile  # (kept for backward compatibility; not used by /generate now)
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from grouping import build_slot_data
from allocator import allocate_date_slot
from ingestion import (
    DataIngestionError,
    ingest_and_group,
    load_timetable,
    load_students,
    load_rooms,
    validate_rooms,
    build_rooms_dict,
    build_exam_roster_by_date_slot,
)
from excel_renderer import build_workbook_for_date_slot

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _ensure_csv(upload: UploadFile, label: str) -> None:
    if not upload.filename or not upload.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail=f"{label} must be a .csv file")


def _save_upload(upload: UploadFile, label: str) -> str:
    _ensure_csv(upload, label)
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as tmp:
            tmp.write(upload.file.read())
            return tmp.name
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read {label}") from exc


def _safe_write_bytes(path: Path, content: bytes) -> Path:
    """
    Write bytes to disk, auto-suffixing filename if locked (e.g., Excel open).
    Returns the final path used.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(0, 50):
        candidate = path if attempt == 0 else path.with_name(f"{path.stem}_{attempt}{path.suffix}")
        try:
            candidate.write_bytes(content)
            return candidate
        except PermissionError:
            continue
    raise PermissionError(f"Unable to write file (locked?): {path}")


def _safe_write_text(path: Path, content: str, encoding: str = "utf-8") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(0, 50):
        candidate = path if attempt == 0 else path.with_name(f"{path.stem}_{attempt}{path.suffix}")
        try:
            candidate.write_text(content, encoding=encoding)
            return candidate
        except PermissionError:
            continue
    raise PermissionError(f"Unable to write file (locked?): {path}")


def _process_files(
    timetable_path: str,
    students_path: str,
    rooms_path: str,
) -> tuple[dict, dict, dict, dict, set, list[str]]:
    return ingest_and_group(timetable_path, students_path, rooms_path)


@app.post("/upload")
async def upload_files(
    timetable: UploadFile = File(...),
    students: UploadFile = File(...),
    rooms: UploadFile = File(...),
):
    if not timetable or not students or not rooms:
        raise HTTPException(status_code=400, detail="All three files are required")

    paths = []
    try:
        timetable_path = _save_upload(timetable, "timetable.csv")
        students_path = _save_upload(students, "students.csv")
        rooms_path = _save_upload(rooms, "rooms.csv")
        paths = [timetable_path, students_path, rooms_path]

        (
            courses_by_slot,
            students_by_course,
            rooms_dict,
            slot_data,
            single_course_slots,
            missing_courses,
        ) = _process_files(timetable_path, students_path, rooms_path)

        return {
            "status": "success",
            "courses_by_slot": courses_by_slot,
            "students_by_course": students_by_course,
            "rooms": rooms_dict,
            "slot_data": slot_data,
            "single_course_slots": sorted(single_course_slots),
            "warnings": {
                "missing_courses": missing_courses,
            },
        }
    except DataIngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except pd.errors.ParserError as exc:
        raise HTTPException(status_code=400, detail="Invalid CSV format") from exc
    finally:
        for path in paths:
            try:
                os.remove(path)
            except OSError:
                pass


@app.post("/group")
async def group_data(payload: dict[str, Any] = Body(...)):
    courses_by_slot = payload.get("courses_by_slot")
    students_by_course = payload.get("students_by_course")

    if not isinstance(courses_by_slot, dict) or not isinstance(students_by_course, dict):
        raise HTTPException(status_code=400, detail="Invalid payload")

    slot_data, single_course_slots = build_slot_data(
        courses_by_slot=courses_by_slot,
        students_by_course=students_by_course,
    )

    response: dict[str, Any] = {"slot_data": {}}
    for slot, course_map in slot_data.items():
        response["slot_data"][slot] = {
            "courses": list(course_map.keys()),
            "students_by_course": course_map,
            "is_single_course": slot in single_course_slots,
        }

    return response


@app.post("/generate")
async def generate_seating_plans(
    timetable: UploadFile = File(...),
    students: UploadFile = File(...),
    rooms: UploadFile = File(...),
):
    """
    Generates seating plans for all (date,slot) pairs in the timetable.

    Output: writes Excel files into ROOT/output/:
      - {date}_{FN|AN}.xlsx files
      - unseated.csv (summary of overflow, if any)

    Returns JSON summary (no zip).
    """
    if not timetable or not students or not rooms:
        raise HTTPException(status_code=400, detail="All three files are required")

    paths = []
    try:
        timetable_path = _save_upload(timetable, "timetable.csv")
        students_path = _save_upload(students, "students.csv")
        rooms_path = _save_upload(rooms, "rooms.csv")
        paths = [timetable_path, students_path, rooms_path]

        timetable_df = load_timetable(timetable_path)
        students_df = load_students(students_path)
        rooms_df = validate_rooms(load_rooms(rooms_path))
        rooms_dict = build_rooms_dict(rooms_df)

        roster_by_date_slot = build_exam_roster_by_date_slot(timetable_df, students_df)

        output_dir = ROOT_DIR / "output"
        output_dir.mkdir(parents=True, exist_ok=True)

        unseated_rows: list[str] = ["date,slot,roll_number"]
        generated_files: list[str] = []

        for date in sorted(roster_by_date_slot.keys()):
            for slot in ["FN", "AN"]:
                if slot not in roster_by_date_slot[date]:
                    continue

                roster = roster_by_date_slot[date][slot]
                if not roster:
                    continue

                unique_courses = {course for _, course in roster}
                allow_relaxed = len(unique_courses) <= 1

                allocation = allocate_date_slot(
                    date=date,
                    slot=slot,  # type: ignore[arg-type]
                    students=roster,
                    rooms=rooms_dict,
                    allow_same_course_everywhere=allow_relaxed,
                    rng=random.Random(),
                )

                wb = build_workbook_for_date_slot(date=date, slot=slot, rooms=allocation.rooms)  # type: ignore[arg-type]
                xlsx_bytes = io.BytesIO()
                wb.save(xlsx_bytes)
                xlsx_bytes.seek(0)

                safe_date = date.replace("/", "-").replace("\\", "-").replace(":", "-")
                filename = f"{safe_date}_{slot}.xlsx"
                xlsx_content = xlsx_bytes.read()
                final_path = _safe_write_bytes(output_dir / filename, xlsx_content)
                generated_files.append(final_path.name)

                for roll in allocation.unseated:
                    unseated_rows.append(f"{safe_date},{slot},{roll}")

        unseated_csv = "\n".join(unseated_rows) + "\n"
        _safe_write_text(output_dir / "unseated.csv", unseated_csv, encoding="utf-8")

        return JSONResponse(
            {
                "status": "success",
                "output_dir": str(output_dir),
                "excel_files": sorted(generated_files),
                "reports": ["unseated.csv"],
            }
        )

    except DataIngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except pd.errors.ParserError as exc:
        raise HTTPException(status_code=400, detail="Invalid CSV format") from exc
    finally:
        for path in paths:
            try:
                os.remove(path)
            except OSError:
                pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
