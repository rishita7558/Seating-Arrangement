import os
import sys
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from grouping import build_slot_data
from ingestion import (
    DataIngestionError,
    ingest_and_group,
)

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


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
