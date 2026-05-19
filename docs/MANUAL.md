# Seating Arrangement System — User Manual

This manual explains how to install, prepare data, generate seating plans, and interpret results using the web UI or command line.

---

## Table of contents

1. [What this system does](#1-what-this-system-does)
2. [Quick start](#2-quick-start)
3. [Preparing your CSV files](#3-preparing-your-csv-files)
4. [Using the web interface](#4-using-the-web-interface)
5. [Allocation modes](#5-allocation-modes)
6. [Understanding the output](#6-understanding-the-output)
7. [Command-line usage](#7-command-line-usage)
8. [API reference](#8-api-reference)
9. [Troubleshooting](#9-troubleshooting)
10. [FAQ](#10-faq)

---

## 1. What this system does

The Seating Arrangement System takes three CSV files—exam timetable, student registrations, and classroom layout—and produces **Excel seating plans** for every exam date and slot (FN / AN).

For each slot it:

- Groups students by course and exam session
- Pairs students onto benches (two seats per bench when possible)
- Places benches into rooms in **numeric room order** (e.g. C202 → C203 → C204)
- Prefers **different courses** on adjacent seats; same-course pairing is allowed only when necessary (overflow, single-course exams, or balanced-mode tail packing)
- Writes one workbook per date/slot plus an **unseated** report for students who could not be placed

---

## 2. Quick start

### Prerequisites

- **Python 3.10+** with `pip`
- **Node.js 18+** with `npm` (for the web UI)

### Install and run

**Terminal 1 — backend**

```bash
cd Seating-Arrangement
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000
```

**Terminal 2 — frontend**

```bash
cd Seating-Arrangement/frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

### Minimum workflow

1. Upload **course**, **student**, and **classroom** CSV files.
2. Click **Save Files** — data is validated and stored under `Input/`.
3. Select **Balanced** or **Strict** mode.
4. Click **Generate Seating Plans**.
5. Download files from **Output Files** or use **Download All Files (ZIP)**.

Sample CSVs are in `test_data/mid sem/` and `test_data/end sem/` for testing.

---

## 3. Preparing your CSV files

All three files must be valid CSV (comma-separated). The system accepts either **friendly headers** (recommended) or **lowercase internal names**.

### 3.1 Course timetable (`course_data.csv`)

| Column | Required | Description |
|--------|----------|-------------|
| Course Code | Yes | Unique course identifier (e.g. `CS310`) |
| Course Name | Yes | Display name |
| Date | Yes | Exam date (e.g. `13-02-2026`) |
| Slot (FN/AN) | Yes | `FN` or `AN` only |

**Example**

```csv
Course Code,Course Name,Date,Slot (FN/AN)
CS310,Database Management System,13-02-2026,FN
CS266,Database Management System,13-02-2026,FN
EC268,Embedded System Design,14-02-2026,AN
```

**Rules**

- Slot must be exactly `FN` or `AN`.
- Course codes are normalized to uppercase.
- No empty cells in required columns.

---

### 3.2 Student registrations (`student_data.csv`)

| Column | Required | Description |
|--------|----------|-------------|
| Roll Number | Yes | Student ID (e.g. `24bcs001`) |
| Registered Course | Yes | Course code the student is registered for |

**Example**

```csv
Roll Number,Registered Course
24bcs001,CS310
24bcs001,CS266
24bds042,DS351
```

**Rules**

- One row per student–course registration.
- A student may appear on multiple rows if registered for multiple courses on the same day.
- Course codes must match the timetable (case-insensitive).
- Students registered for courses not in the timetable are reported as warnings after upload.

---

### 3.3 Classroom layout (`classroom_data.csv`)

| Column | Required | Description |
|--------|----------|-------------|
| Room | Yes | Room label (e.g. `C202`) |
| Seating Capacity | Yes | Total seats (typically **48** or **56**) |
| Structure | Yes | Layout as `columns*rows*students_per_bench` |

**Example**

```csv
Room,Seating Capacity,Structure
C202,48,6*4*2
C203,56,7*4*2
C204,48,6*4*2
```

**Structure format:** `columns*rows*students_per_bench`

- Example `6*4*2` → 6 columns, 4 rows, 2 students per bench → 48 seats.
- Rooms on the ground floor (room number &lt; 200) are **ignored**.
- Supported capacities: **48** and **56**.

---

## 4. Using the web interface

### 4.1 Upload and validate

1. Use the three upload areas: **Course Data**, **Student Data**, **Classroom Data**.
2. Each file is checked locally for expected headers and a short preview.
3. Click **Save Files** to upload to the server.

On success:

- Files are saved to `Input/` as `course_data.csv`, `student_data.csv`, `classroom_data.csv`.
- Processed summaries appear in expandable sections: **Courses by Slot**, **Students by Course**, **Rooms Summary**.

If validation fails, an error banner explains the problem (missing columns, invalid slot, bad capacity, etc.).

### 4.2 Review grouped data (optional)

Click **Generate Grouped Data** to build a per-slot view of which students belong to which course. Use **Show Full Student List** to expand roll numbers in the **Grouped Data** section.

This step is optional; **Generate Seating Plans** does not require it.

### 4.3 Generate seating plans

1. Choose **Mode** (see [Section 5](#5-allocation-modes)).
2. Click **Generate Seating Plans**.
3. Wait for the success message with the file count.
4. Open **Output Files** to download individual Excel files or the ZIP bundle.

### 4.4 Download outputs

| Action | Result |
|--------|--------|
| **Download** on a date/slot card | Single `.xlsx` seating plan |
| **Download** under Unseated Students | `unseated.csv` listing overflow students |
| **Download All Files (ZIP)** | All `.xlsx` and `unseated.csv` in one archive |

---

## 5. Allocation modes

| Mode | Best for | Behavior |
|------|----------|----------|
| **Balanced** (default) | Typical exam halls | Maximizes room utilization. Allows controlled same-course benches near the **tail** of the seating stream when only one course remains in a cohort. |
| **Strict** | Minimizing adjacent same-course pairs | Heavily penalizes conflict benches. May leave more half-empty benches or use more rooms to avoid same-course adjacency. |

**When to use Strict**

- Policy requires minimizing students from the same course sitting next to each other.
- You can accept lower utilization or more fragmented room usage.

**When to use Balanced**

- Default production runs.
- Large cohorts with many courses in one slot.
- You want fewer empty seats and tighter room packing.

---

## 6. Understanding the output

### 6.1 File naming

| File | Meaning |
|------|---------|
| `DD-MM-YYYY_FN.xlsx` | Forenoon seating for that date |
| `DD-MM-YYYY_AN.xlsx` | Afternoon seating for that date |
| `unseated.csv` | Students who could not be assigned a seat |

All generated files live in the `output/` folder.

### 6.2 Excel workbook layout

Each `.xlsx` file contains:

- **One sheet per room** used in that slot
- **Summary sheet** with metrics: students seated, conflict benches, half benches, utilization %, rooms used, repeat-placement counts

**Room sheets**

- Grid shows benches and roll numbers (or empty cells for unused seats).
- **Red highlighting** marks a **conflict bench** (both seats same course when policy disallows it).
- Grey cells indicate unused capacity.
- Board / window orientation labels are included for invigilation layout.

### 6.3 Unseated report

`unseated.csv` columns:

```text
date,slot,roll_number
15-04-2026,FN,24bcs199
```

Students appear here when total capacity across available rooms is insufficient for the slot roster.

### 6.4 Room fill order

Rooms are always considered in **numeric order** by room number (C202 before C203 before C204). Earlier rooms are filled before later ones open.

---

## 7. Command-line usage

### Regenerate from saved Input files

After uploading via the UI (or copying CSVs into `Input/` manually):

```bash
python tools/regenerate.py
python tools/regenerate.py --mode strict
```

This writes the same Excel outputs to `output/` and prints a per-slot summary table in the terminal. It also creates `allocation_summary.csv` with detailed metrics.

### Generate dummy student data (development)

```bash
python tools/generate_dummy_students.py
```

Writes sample `Input/student_data.csv` (and `.xlsx`) for demos.

### Run tests

```bash
pip install pytest
python -m pytest tests/seating/
```

---

## 8. API reference

Base URL when running locally: **http://localhost:8000**

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/health` | Service health check |
| `POST` | `/upload` | Upload `timetable`, `students`, `rooms` (multipart); saves to `Input/`, returns processed JSON |
| `POST` | `/process` | JSON body: `{ courses_by_slot, students_by_course }` → grouped slot data |
| `POST` | `/generate?mode=balanced\|strict` | Upload three CSVs and generate all slot workbooks |
| `GET` | `/files` | List output files with metadata |
| `GET` | `/files/{filename}` | Download a single output file |
| `GET` | `/download-zip` | ZIP of all output files |

Interactive API docs: **http://localhost:8000/docs**

---

## 9. Troubleshooting

| Problem | Likely cause | What to do |
|---------|--------------|------------|
| Upload fails: missing columns | Wrong CSV headers | Match formats in [Section 3](#3-preparing-your-csv-files) |
| Invalid slot values | Slot not `FN` or `AN` | Fix timetable column |
| Invalid capacity | Room not 48 or 56 | Correct **Seating Capacity** |
| No output files listed | Generation not run yet | Click **Generate Seating Plans** |
| Many unseated students | Not enough room capacity | Add rooms or reduce registrations |
| File write error / locked | Excel file open in `output/` | Close the workbook and regenerate |
| Frontend cannot reach API | Backend not running | Start `uvicorn` on port 8000 |
| `python-multipart` error | Missing dependency | `pip install -r backend/requirements.txt` |

---

## 10. FAQ

**Can I use only the command line without the UI?**  
Yes. Place the three CSVs in `Input/` and run `python tools/regenerate.py`.

**Are uploaded files stored permanently?**  
Uploads overwrite `Input/course_data.csv`, `student_data.csv`, and `classroom_data.csv`. Output files accumulate in `output/` until you delete them.

**Does the system handle single-course exams?**  
Yes. When only one course is in a slot, same-course pairing is allowed everywhere for that slot.

**What is a “conflict bench”?**  
A bench where both seats are assigned to students from the **same course** in a multi-course exam, subject to mode and overflow rules. These appear in red on room sheets and in the Summary counts.

**Can I regenerate one date only?**  
The UI and CLI regenerate **all** dates and slots in the timetable. For a subset, temporarily trim `course_data.csv` and related student rows.

---

## Project layout (reference)

```text
Seating-Arrangement/
├── frontend/          Web UI (React + Vite)
├── backend/           API server (FastAPI)
├── seating/           Allocation engine
├── Input/             Uploaded CSVs (gitignored)
├── output/            Generated plans (gitignored)
├── tools/             CLI utilities
├── test_data/         Sample CSV sets
└── docs/              Documentation (this manual)
```

For a short developer overview, see the root [README.md](../README.md).
