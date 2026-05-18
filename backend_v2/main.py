from __future__ import annotations

import io
import os
import random
import secrets
import sys
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import Body, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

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
from v2.config import AllocationMode
from v2.allocate import allocate_slot_best_of_k
from v2.excel_renderer import build_workbook
from v2.history import GenerationHistory, extract_seat_assignments
from v2.scoring import score_allocation
from v2.summary import build_slot_summary

OUTPUT_DIR = ROOT_DIR / "output_v2"
EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

app = FastAPI(title="Exam Seating V2")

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


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": "v2"}


@app.post("/upload")
async def upload_and_process(
    timetable: UploadFile = File(...),
    students: UploadFile = File(...),
    rooms: UploadFile = File(...),
):
    paths: list[str] = []
    try:
        timetable_path = _save_upload(timetable, "timetable.csv")
        students_path = _save_upload(students, "students.csv")
        rooms_path = _save_upload(rooms, "rooms.csv")
        paths = [timetable_path, students_path, rooms_path]

        payload = ingest_and_group(timetable_path, students_path, rooms_path)
        return JSONResponse(payload)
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
                "version": "v2",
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
def list_files():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    files = sorted(p.name for p in OUTPUT_DIR.iterdir() if p.is_file() and p.suffix.lower() == ".xlsx")
    return {"files": files}


@app.get("/preview/{name}")
def preview_file(name: str):
    path = OUTPUT_DIR / name
    if not path.is_file() or path.suffix.lower() != ".xlsx":
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path, media_type=EXCEL_MIME, filename=name)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8001)
