# Seating Arrangement System

Automates exam seating allocation from CSV inputs (course timetable, student registrations, and classroom configurations) to generate structured FN/AN seating plans with allocation constraints.

## Features

- Upload CSV files: course_data, student_data, classroom_data
- Automatic saving of uploaded files to the Input folder
- Data validation and preprocessing
- Student grouping by FN/AN slot
- Seat allocation with basic rules (adjacent seats prefer different courses; same course allowed only in overflow)
- Excel output generation with FN and AN sheets
- Output file viewer in the UI
- Download individual output files or a ZIP bundle
- Expandable UI sections for easier review
- Dummy data support for quick demos

## Project structure

- frontend/ - React UI (Vite + Tailwind)
- backend/ - FastAPI server
- Input/ - Uploaded and sample CSV files
- output/ - Generated seating plan files
- src/ - Core allocation and processing modules

## Input format

course_data.csv
- Course Code
- Course Name
- Date
- Slot (FN/AN)

student_data.csv
- Roll Number
- Registered Course

classroom_data.csv
- Room
- Seating Capacity
- Structure

## How to run

Frontend

```bash
cd frontend
npm install
npm run dev
```

Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

## Usage

1. Upload the three CSV files.
2. Process data to validate and preprocess inputs.
3. Review grouped data by slot.
4. Generate seating plans.
5. View or download the output Excel files.

## Output description

- Files are stored in the output folder
- Naming format:
   - DD-MM-YYYY_FN.xlsx
   - DD-MM-YYYY_AN.xlsx
   - unseated.xlsx
- Each file contains:
   - Room layout
   - Bench-wise roll numbers
   - Orientation notes (board/window/door)

## Constraints and rules

- Adjacent seats are assigned different courses when possible.
- Same-course adjacency is allowed only during overflow.
- Supports 48- and 56-seat room layouts.


## Future improvements

- Integration with timetable systems
- Authentication and role-based access
- Real-time updates during processing