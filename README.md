# Seating Arrangement System

A CSV-driven seating arrangement system with a React + Tailwind frontend and a FastAPI backend.

## Project structure

- backend/ - FastAPI server
- frontend/ - React UI (Vite + Tailwind)
- Input/ - Sample CSV files
- ingestion.py, grouping.py - core processing modules

## Prerequisites

- Python 3.10+
- Node.js 18+

## Run the backend

From the repo root:

```bash
py -m pip install -r backend/requirements.txt
py backend/main.py
```

The backend runs on http://localhost:8000

## Run the frontend

From the repo root:

```bash
cd frontend
npm install
npm run dev
```

The frontend runs on the URL shown in the terminal (usually http://localhost:5173 or 5174).

## How to use the website

1. Open the frontend URL in your browser.
2. Upload the three CSV files:
   - Timetable CSV: Input/course_data.csv
   - Student List CSV: Input/student_data.csv
   - Room Configuration CSV: Input/classroom_data.csv
3. Click Process Data to parse and validate files.
4. Review the summaries:
   - Courses by Slot
   - Students by Course
   - Rooms Summary
5. Click Generate Grouped Data to build slot-wise grouped output.
6. Use Show Full Student List to reveal roll numbers per course.
7. (Optional) Open the Developer Debug Panel to view raw JSON and copy it.

## API endpoints

- POST /upload - accepts the three CSV files
- POST /group - accepts courses_by_slot and students_by_course

## Notes

- If a course exists in the timetable but has no students, it is returned as a warning in the upload response.
- Vite is configured to proxy /upload and /group to the backend on port 8000.
