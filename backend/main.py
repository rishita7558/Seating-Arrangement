import os
import random
import sys
import tempfile
import io
import zipfile  # (kept for backward compatibility; not used by /generate now)
import shutil
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.append(str(ROOT_DIR))

INPUT_DIR = ROOT_DIR / "Input"
OUTPUT_DIR = ROOT_DIR / "output"
EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

from grouping import build_slot_data
import secrets

from allocator import AllocationError, GenerationHistory, allocate_date_slot_best_of_k, extract_seat_assignments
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


def _clear_output_dir() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for entry in OUTPUT_DIR.iterdir():
        try:
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()
        except OSError:
            continue


_clear_output_dir()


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


def _is_safe_output_path(candidate: Path) -> bool:
    try:
        return OUTPUT_DIR.resolve() in candidate.resolve().parents
    except OSError:
        return False


def _list_output_files() -> list[Path]:
    if not OUTPUT_DIR.exists():
        return []
    return sorted(path for path in OUTPUT_DIR.iterdir() if path.is_file() and path.suffix == ".xlsx")


def _render_workbook_preview(path: Path) -> str:
    sheets = pd.read_excel(path, sheet_name=None, dtype=str)
    sections = []
    for name, df in sheets.items():
        safe_df = df.fillna("")
        table_html = safe_df.to_html(index=False, classes="sheet-table", escape=True)
        sections.append(
            "\n".join(
                [
                    f"<section class=\"sheet\">",
                    f"<h2>{name}</h2>",
                    table_html,
                    "</section>",
                ]
            )
        )

    body = "\n".join(sections) if sections else "<p>No data found.</p>"
    return "\n".join(
        [
            "<!doctype html>",
            "<html lang=\"en\">",
            "<head>",
            "<meta charset=\"utf-8\" />",
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />",
            f"<title>Preview: {path.name}</title>",
            "<style>",
            "body { font-family: Arial, sans-serif; margin: 24px; color: #0f172a; }",
            "h1 { font-size: 20px; margin-bottom: 16px; }",
            "h2 { font-size: 16px; margin: 20px 0 8px; }",
            ".sheet { margin-bottom: 28px; }",
            ".sheet-table { border-collapse: collapse; width: 100%; font-size: 12px; }",
            ".sheet-table th, .sheet-table td { border: 1px solid #e2e8f0; padding: 6px; }",
            ".sheet-table th { background: #f8fafc; text-align: left; }",
            "</style>",
            "</head>",
            "<body>",
            f"<h1>{path.name}</h1>",
            body,
            "</body>",
            "</html>",
        ]
    )


@app.post("/upload")
async def upload_files(
    course_data: UploadFile = File(...),
    student_data: UploadFile = File(...),
    classroom_data: UploadFile = File(...),
):
    if not course_data or not student_data or not classroom_data:
        raise HTTPException(status_code=400, detail="All three files are required")
    try:
        course_path = _save_upload_to_input(course_data, "course_data.csv")
        student_path = _save_upload_to_input(student_data, "student_data.csv")
        classroom_path = _save_upload_to_input(classroom_data, "classroom_data.csv")

        print(f"Saved file: {course_path}")
        print(f"Saved file: {student_path}")
        print(f"Saved file: {classroom_path}")
        print("Files uploaded and saved successfully")

        return {
            "status": "success",
            "message": "Files uploaded and saved successfully",
            "saved_files": [
                "course_data.csv",
                "student_data.csv",
                "classroom_data.csv",
            ],
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Failed to save uploaded files") from exc


@app.post("/process")
async def process_saved_files():
    course_path = INPUT_DIR / "course_data.csv"
    student_path = INPUT_DIR / "student_data.csv"
    classroom_path = INPUT_DIR / "classroom_data.csv"

    if not course_path.exists() or not student_path.exists() or not classroom_path.exists():
        raise HTTPException(status_code=400, detail="Input files are missing in the Input folder")

    try:
        (
            courses_by_slot,
            students_by_course,
            rooms_dict,
            slot_data,
            single_course_slots,
            missing_courses,
        ) = _process_files(str(course_path), str(student_path), str(classroom_path))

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
    except AllocationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except pd.errors.ParserError as exc:
        raise HTTPException(status_code=400, detail="Invalid CSV format") from exc


@app.get("/files")
async def list_output_files():
    files = []
    for path in _list_output_files():
        name = path.name
        if name == "unseated.xlsx":
            files.append(
                {
                    "name": name,
                    "type": "unseated",
                    "url": f"/files/{name}",
                }
            )
            continue

        date = None
        slot = None
        if "_" in name:
            base = name.rsplit(".xlsx", 1)[0]
            parts = base.split("_")
            if len(parts) == 2:
                date, slot = parts[0], parts[1]

        files.append(
            {
                "name": name,
                "date": date,
                "slot": slot,
                "type": "normal",
                "url": f"/files/{name}",
            }
        )

    return {"files": files}


@app.get("/files/{filename}")
async def download_output_file(filename: str):
    if not filename.endswith(".xlsx"):
        raise HTTPException(status_code=404, detail="File not found")

    candidate = (OUTPUT_DIR / filename).resolve()
    if not _is_safe_output_path(candidate) or not candidate.exists():
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(
        candidate,
        media_type=EXCEL_MIME,
        filename=filename,
        headers={"Content-Disposition": f"inline; filename=\"{filename}\""},
    )


@app.get("/preview/{filename}")
async def preview_output_file(filename: str):
    if not filename.endswith(".xlsx"):
        raise HTTPException(status_code=404, detail="File not found")

    candidate = (OUTPUT_DIR / filename).resolve()
    if not _is_safe_output_path(candidate) or not candidate.exists():
        raise HTTPException(status_code=404, detail="File not found")

    try:
        html = _render_workbook_preview(candidate)
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Failed to render preview") from exc

    return HTMLResponse(content=html)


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
                    rooms=rooms_dict,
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
