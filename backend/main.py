from __future__ import annotations

import io
import os
import random
import secrets
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import Body, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

from grouping import build_slot_data
from ingestion import (
    DataIngestionError,
    build_exam_roster_by_date_slot,
    build_rooms_dict,
    ingest_and_group,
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

INPUT_DIR = ROOT_DIR / "Input"
OUTPUT_DIR = ROOT_DIR / "output"
FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"
EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

app = FastAPI(title="Exam Seating Arrangement")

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


def _save_upload_to_input(upload: UploadFile, target_name: str) -> Path:
    _ensure_csv(upload, target_name)
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    target_path = INPUT_DIR / target_name
    try:
        upload.file.seek(0)
        with target_path.open("wb") as buffer:
            shutil.copyfileobj(upload.file, buffer)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to save {target_name}") from exc
    return target_path


def _safe_write_bytes(path: Path, content: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(50):
        candidate = path if attempt == 0 else path.with_name(f"{path.stem}_{attempt}{path.suffix}")
        try:
            candidate.write_bytes(content)
            return candidate
        except PermissionError:
            continue
    raise HTTPException(status_code=500, detail=f"Unable to write file (locked): {path}")


def _safe_write_text(path: Path, content: str, *, encoding: str = "utf-8") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(50):
        candidate = path if attempt == 0 else path.with_name(f"{path.stem}_{attempt}{path.suffix}")
        try:
            candidate.write_text(content, encoding=encoding)
            return candidate
        except PermissionError:
            continue
    raise HTTPException(status_code=500, detail=f"Unable to write file (locked): {path}")


def _ingest_response(timetable_path: str, students_path: str, rooms_path: str) -> dict[str, Any]:
    # pyrefly: ignore[bad-unpacking]
    (
        courses_by_slot,
        students_by_course,
        rooms_dict,
        slot_data,
        single_course_slots,
        missing_courses,
    ) = ingest_and_group(timetable_path, students_path, rooms_path)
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


def _is_safe_output_path(candidate: Path) -> bool:
    try:
        return OUTPUT_DIR.resolve() in candidate.resolve().parents
    except OSError:
        return False


def _list_output_files() -> list[Path]:
    if not OUTPUT_DIR.exists():
        return []
    allowed = {".xlsx", ".csv"}
    return sorted(
        path
        for path in OUTPUT_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in allowed
    )


def _file_metadata(path: Path) -> dict[str, Any]:
    name = path.name
    if name == "unseated.csv":
        return {"name": name, "type": "unseated", "url": f"/files/{name}"}

    date = None
    slot = None
    if "_" in name and name.lower().endswith(".xlsx"):
        base = name.rsplit(".xlsx", 1)[0]
        parts = base.split("_")
        if len(parts) == 2:
            date, slot = parts[0], parts[1]

    return {
        "name": name,
        "date": date,
        "slot": slot,
        "type": "normal",
        "url": f"/files/{name}",
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "app": "exam-seating"}


@app.post("/upload")
async def upload_and_process(
    timetable: UploadFile = File(...),
    students: UploadFile = File(...),
    rooms: UploadFile = File(...),
):
    try:
        course_path = _save_upload_to_input(timetable, "course_data.csv")
        student_path = _save_upload_to_input(students, "student_data.csv")
        classroom_path = _save_upload_to_input(rooms, "classroom_data.csv")

        payload = _ingest_response(
            str(course_path),
            str(student_path),
            str(classroom_path),
        )
        return JSONResponse(payload)
    except DataIngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except pd.errors.ParserError as exc:
        raise HTTPException(status_code=400, detail="Invalid CSV format") from exc


@app.post("/process")
async def process_grouping(payload: dict[str, Any] = Body(...)):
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
    mode: AllocationMode = Query(
        "balanced",
        description="balanced: allow controlled tail conflicts for utilization; "
        "strict: minimize conflicts (may create more half-benches)",
    ),
):
    if not timetable or not students or not rooms:
        raise HTTPException(status_code=400, detail="All three files are required")

    paths: list[str] = []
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

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        unseated_rows: list[str] = ["date,slot,roll_number"]
        generated_files: list[str] = []
        slot_summaries: list[dict[str, Any]] = []

        generation_rng = random.Random(secrets.randbits(64))
        history = GenerationHistory()

        for date in sorted(roster_by_date_slot.keys()):
            for slot in ["FN", "AN"]:
                if slot not in roster_by_date_slot[date]:
                    continue
                roster = roster_by_date_slot[date][slot]
                if not roster:
                    continue

                allocation, _score = allocate_slot_best_of_k(
                    date=date,
                    slot=slot,  # type: ignore[arg-type]
                    students=roster,
                    rooms=rooms_dict,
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

                wb = build_workbook(
                    date=date,
                    slot=slot,  # type: ignore[arg-type]
                    rooms=allocation.rooms,
                    summary=summary,
                )
                xlsx_bytes = io.BytesIO()
                wb.save(xlsx_bytes)
                xlsx_bytes.seek(0)

                safe_date = date.replace("/", "-").replace("\\", "-").replace(":", "-")
                filename = f"{safe_date}_{slot}.xlsx"
                final_path = _safe_write_bytes(OUTPUT_DIR / filename, xlsx_bytes.read())
                generated_files.append(final_path.name)

                for roll in allocation.unseated:
                    unseated_rows.append(f"{safe_date},{slot},{roll}")

                slot_summaries.append(
                    {
                        "date": safe_date,
                        "slot": slot,
                        "students": summary.total_students,
                        "conflict_benches": summary.conflict_benches,
                        "empty_seat_slots": summary.empty_seat_slots,
                        "utilization_pct": summary.utilization_pct,
                        "score": score.total,
                        "stream_fragmentation": score.stream_fragmentation,
                        "half_benches": score.half_benches,
                        "repeat_room": score.repeat_room,
                        "repeat_seat": score.repeat_seat,
                        "repeat_mate": score.repeat_mate,
                        "mode": mode,
                    }
                )

        _safe_write_text(OUTPUT_DIR / "unseated.csv", "\n".join(unseated_rows) + "\n")

        return JSONResponse(
            {
                "status": "success",
                "mode": mode,
                "output_dir": str(OUTPUT_DIR),
                "excel_files": sorted(generated_files),
                "slot_summaries": slot_summaries,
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


@app.get("/files")
async def list_output_files():
    files = [_file_metadata(path) for path in _list_output_files()]
    return {"files": files}


@app.get("/files/{filename}")
async def download_output_file(filename: str):
    suffix = Path(filename).suffix.lower()
    if suffix not in {".xlsx", ".csv"}:
        raise HTTPException(status_code=404, detail="File not found")

    candidate = (OUTPUT_DIR / filename).resolve()
    if not _is_safe_output_path(candidate) or not candidate.exists():
        raise HTTPException(status_code=404, detail="File not found")

    media_type = EXCEL_MIME if suffix == ".xlsx" else "text/csv"
    return FileResponse(
        candidate,
        media_type=media_type,
        filename=filename,
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@app.get("/download-zip")
async def download_output_zip():
    files = _list_output_files()
    if not files:
        raise HTTPException(status_code=404, detail="No output files found")

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", compression=zipfile.ZIP_DEFLATED) as zip_file:
        for path in files:
            zip_file.write(path, arcname=path.name)

    zip_buffer.seek(0)
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=output_files.zip"},
    )


if FRONTEND_DIST_DIR.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST_DIR, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
