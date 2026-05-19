# Seating Arrangement System

Automates exam seating allocation from CSV inputs (course timetable, student registrations, and classroom configurations) to generate structured FN/AN seating plans with allocation constraints.

**Full user guide:** [docs/MANUAL.md](docs/MANUAL.md) — setup, CSV formats, UI walkthrough, modes, output interpretation, CLI, and API.

## Features

- Upload CSV files: course timetable, student registrations, classroom layout
- Data validation and preprocessing
- Student grouping by FN/AN slot
- Seat allocation with bench-pairing rules and two modes: **balanced** and **strict**
- Excel output with room layouts, bench assignments, and a Summary sheet
- Output file viewer and ZIP download in the UI
- CLI regeneration from saved `Input/` files

## Project structure

- `frontend/` — React UI (Vite + Tailwind)
- `backend/` — FastAPI server (port 8000)
- `seating/` — Allocation engine (pairing, placement, scoring, Excel renderer)
- `ingestion.py`, `grouping.py` — Shared CSV ingestion and slot grouping
- `Input/` — Uploaded CSV files (not committed by default)
- `output/` — Generated seating plans (not committed)
- `tools/regenerate.py` — CLI to regenerate all slots from `Input/`
- `tests/seating/` — Unit tests for the allocation engine

## Input format

**course_data.csv**
- Course Code, Course Name, Date, Slot (FN/AN)

**student_data.csv**
- Roll Number, Registered Course

**classroom_data.csv**
- Room, Seating Capacity, Structure

## How to run

**Backend**

```bash
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000
```

**Frontend**

```bash
cd frontend
npm install
npm run dev
```

Open the UI (default `http://localhost:5173`). The dev server proxies API calls to port 8000.

## Usage

1. Upload the three CSV files and click **Save Files** (validates and saves to `Input/`).
2. Review courses, students, and rooms in the expandable sections.
3. Optionally click **Generate Grouped Data** to inspect slot groupings.
4. Choose **Balanced** or **Strict** mode, then click **Generate Seating Plans**.
5. Download individual files or use **Download All Files (ZIP)**.

## Allocation modes

- **balanced** (default): allows controlled same-course benches in the tail to improve room packing and reduce half-empty benches.
- **strict**: minimizes same-course bench conflicts aggressively (may leave more single-seat benches).

Pass `?mode=balanced|strict` on `POST /generate`, or `--mode` on the CLI.

## CLI regeneration

```bash
python tools/regenerate.py
python tools/regenerate.py --mode strict
```

Reads `Input/course_data.csv`, `Input/student_data.csv`, `Input/classroom_data.csv` and writes Excel files to `output/`.

## Output

- Files are stored in `output/`
- Naming: `DD-MM-YYYY_FN.xlsx`, `DD-MM-YYYY_AN.xlsx`, `unseated.csv`
- Each Excel file includes room layouts and a **Summary** sheet (conflict benches, utilization, etc.)
- Same-course conflict benches are highlighted in red

Rooms are filled in numeric order (C202 → C203 → C204 → …).

## Tests

```bash
python -m pytest tests/seating/
```
