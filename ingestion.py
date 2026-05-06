import pandas as pd

from grouping import build_slot_data


class DataIngestionError(Exception):
    """Raised when input data is invalid or cannot be processed."""


def _read_csv(path: str, expected_columns: list[str]) -> pd.DataFrame:
    try:
        df = pd.read_csv(path, dtype=str)
    except FileNotFoundError as exc:
        raise DataIngestionError(f"File not found: {path}") from exc
    except Exception as exc:
        raise DataIngestionError(f"Failed to read CSV: {path}") from exc

    missing = [col for col in expected_columns if col not in df.columns]
    if missing:
        raise DataIngestionError(f"Missing columns in {path}: {missing}")

    df = df[expected_columns].copy()
    return df


def _strip_all(df: pd.DataFrame) -> pd.DataFrame:
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()
    return df


def _require_no_missing(df: pd.DataFrame, context: str) -> None:
    if df.isna().any().any() or (df == "").any().any():
        raise DataIngestionError(f"Missing values found in {context}")


def _normalize_course_codes(df: pd.DataFrame, column: str) -> pd.DataFrame:
    df[column] = df[column].str.upper()
    return df


def _default_room_config() -> dict:
    return {"rows": 4, "cols": 6, "capacity": 48}


def load_timetable(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str)
    df = _strip_all(df)

    column_map = {
        "Course Code": "course_code",
        "Course Name": "course_name",
        "Date": "date",
        "Slot (FN/AN)": "slot",
        "course_code": "course_code",
        "course_name": "course_name",
        "date": "date",
        "slot": "slot",
    }
    df = df.rename(columns=column_map)
    expected = ["course_code", "course_name", "date", "slot"]
    missing = [col for col in expected if col not in df.columns]
    if missing:
        raise DataIngestionError(f"Missing columns in {path}: {missing}")
    df = df[expected].copy()
    df = _strip_all(df)
    _require_no_missing(df, "timetable.csv")
    df = _normalize_course_codes(df, "course_code")

    valid_slots = {"FN", "AN"}
    if not df["slot"].isin(valid_slots).all():
        invalid = sorted(df.loc[~df["slot"].isin(valid_slots), "slot"].unique())
        raise DataIngestionError(f"Invalid slot values in timetable.csv: {invalid}")

    return df


def load_students(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str)
    df = _strip_all(df)
    column_map = {
        "Roll Number": "roll_number",
        "Registered Course": "course_code",
        "roll_number": "roll_number",
        "course_code": "course_code",
    }
    df = df.rename(columns=column_map)
    expected = ["roll_number", "course_code"]
    missing = [col for col in expected if col not in df.columns]
    if missing:
        raise DataIngestionError(f"Missing columns in {path}: {missing}")
    df = df[expected].copy()
    df = _strip_all(df)
    _require_no_missing(df, "students.csv")
    df = _normalize_course_codes(df, "course_code")
    return df


def _coerce_room_int(value: str, context: str) -> int:
    try:
        return int(str(value).strip())
    except Exception as exc:
        raise DataIngestionError(f"Invalid integer for {context}: {value}") from exc


def load_rooms(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str)
    df = _strip_all(df)
    column_map = {
        "Room": "room_number",
        "Seating Capacity": "capacity",
        "Structure": "structure",
        "room_number": "room_number",
        "columns": "columns",
        "rows": "rows",
        "students_per_bench": "students_per_bench",
        "capacity": "capacity",
    }
    df = df.rename(columns=column_map)

    if "structure" in df.columns:
        structure_parts = df["structure"].str.split("*", expand=True)
        if structure_parts.shape[1] == 3:
            # Structure is provided as columns*rows*students_per_bench (e.g., 3*8*2).
            df["columns"] = structure_parts[0]
            df["rows"] = structure_parts[1]
            df["students_per_bench"] = structure_parts[2]

    expected = ["room_number", "columns", "rows", "students_per_bench", "capacity"]
    missing = [col for col in expected if col not in df.columns]
    if missing:
        raise DataIngestionError(f"Missing columns in {path}: {missing}")
    df = df[expected].copy()
    df = _strip_all(df)

    # Coerce numeric fields, but allow missing for defaults.
    for col in ["room_number", "columns", "rows", "students_per_bench", "capacity"]:
        df[col] = df[col].replace({"": pd.NA})

    required_room = df["room_number"].isna()
    if required_room.any():
        raise DataIngestionError("Missing room_number in rooms.csv")

    def _room_number_value(value: str) -> int:
        digits = "".join(ch for ch in str(value) if ch.isdigit())
        return _coerce_room_int(digits, "room_number") if digits else 0

    df["room_number"] = df["room_number"].astype(str).str.strip()
    df["room_number_value"] = df["room_number"].apply(_room_number_value)

    # Ignore ground floor rooms (<200)
    df = df[df["room_number_value"] >= 200].copy()

    def _coerce_optional(col: pd.Series, label: str) -> pd.Series:
        return col.apply(lambda v: _coerce_room_int(v, label) if pd.notna(v) else pd.NA)

    df["columns"] = _coerce_optional(df["columns"], "columns")
    df["rows"] = _coerce_optional(df["rows"], "rows")
    df["students_per_bench"] = _coerce_optional(df["students_per_bench"], "students_per_bench")
    df["capacity"] = _coerce_optional(df["capacity"], "capacity")

    return df


def validate_rooms(df: pd.DataFrame) -> pd.DataFrame:
    for col in ["columns", "rows", "students_per_bench", "capacity"]:
        df[col] = df[col].replace({pd.NA: None})

    for idx, row in df.iterrows():
        if row["capacity"] is not None and row["capacity"] not in (48, 56):
            raise DataIngestionError(
                f"Invalid capacity in rooms.csv for room {row['room_number']}: {row['capacity']}"
            )

    return df


def build_courses_by_slot(timetable_df: pd.DataFrame) -> dict[str, list[str]]:
    courses_by_slot: dict[str, list[str]] = {"FN": [], "AN": []}
    for slot, group in timetable_df.groupby("slot"):
        courses_by_slot[slot] = sorted(group["course_code"].unique())
    return courses_by_slot


def build_courses_by_date_slot(timetable_df: pd.DataFrame) -> dict[str, dict[str, list[str]]]:
    """
    Returns: date -> slot -> [course_codes]
    """
    result: dict[str, dict[str, list[str]]] = {}
    for (date, slot), group in timetable_df.groupby(["date", "slot"]):
        date = str(date).strip()
        slot = str(slot).strip()
        result.setdefault(date, {})
        result[date][slot] = sorted(group["course_code"].unique())
    return result


def build_students_by_course(students_df: pd.DataFrame) -> dict[str, list[str]]:
    students_by_course: dict[str, list[str]] = {}
    for course_code, group in students_df.groupby("course_code"):
        students_by_course[course_code] = sorted(group["roll_number"].unique())
    return students_by_course


def build_rooms_dict(rooms_df: pd.DataFrame) -> dict[str, dict[str, int]]:
    rooms: dict[str, dict[str, int]] = {}
    defaults = _default_room_config()

    for _, row in rooms_df.iterrows():
        room_number = str(row["room_number"])
        rows = row["rows"] if row["rows"] is not None else defaults["rows"]
        cols = row["columns"] if row["columns"] is not None else defaults["cols"]
        students_per_bench = (
            row["students_per_bench"] if row["students_per_bench"] is not None else 2
        )
        capacity = row["capacity"] if row["capacity"] is not None else rows * cols * students_per_bench

        rooms[room_number] = {
            "rows": int(rows),
            "cols": int(cols),
            "capacity": int(capacity),
        }

    return rooms


def ingest_data(timetable_path: str, students_path: str, rooms_path: str) -> tuple[dict, dict, dict]:
    timetable_df = load_timetable(timetable_path)
    students_df = load_students(students_path)
    rooms_df = load_rooms(rooms_path)
    rooms_df = validate_rooms(rooms_df)

    courses_by_slot = build_courses_by_slot(timetable_df)
    students_by_course = build_students_by_course(students_df)
    missing_courses = sorted(
        {
            course
            for courses in courses_by_slot.values()
            for course in courses
            if course not in students_by_course
        }
    )
    rooms = build_rooms_dict(rooms_df)

    return courses_by_slot, students_by_course, rooms, missing_courses


def build_exam_roster_by_date_slot(
    timetable_df: pd.DataFrame,
    students_df: pd.DataFrame,
) -> dict[str, dict[str, list[tuple[str, str]]]]:
    """
    Build roster per (date,slot): date -> slot -> [(roll_number, course_code)].

    Only includes courses scheduled in the timetable for that date+slot.
    If a student appears in multiple scheduled courses within the same date+slot,
    we keep the first encountered (deterministic by timetable order) and drop duplicates.
    """
    courses_by_date_slot = build_courses_by_date_slot(timetable_df)

    # Preserve timetable order by iterating timetable_df rows.
    timetable_df = timetable_df.copy()
    timetable_df["date"] = timetable_df["date"].astype(str).str.strip()
    timetable_df["slot"] = timetable_df["slot"].astype(str).str.strip()

    result: dict[str, dict[str, list[tuple[str, str]]]] = {}
    for date, slot_map in courses_by_date_slot.items():
        result.setdefault(date, {})
        for slot, courses in slot_map.items():
            course_set = set(courses)
            filtered = students_df[students_df["course_code"].isin(course_set)].copy()

            # Some students may be registered for multiple courses; per assumptions,
            # in a given slot they should appear once. Dedupe by roll_number.
            seen: set[str] = set()
            roster: list[tuple[str, str]] = []

            # Deterministic ordering: by roll then course_code (stable, predictable)
            filtered = filtered.sort_values(["roll_number", "course_code"], kind="stable")
            for _, row in filtered.iterrows():
                roll = str(row["roll_number"]).strip()
                course_code = str(row["course_code"]).strip().upper()
                if roll in seen:
                    continue
                seen.add(roll)
                roster.append((roll, course_code))

            result[date][slot] = roster
    return result


def ingest_and_group(
    timetable_path: str,
    students_path: str,
    rooms_path: str,
) -> tuple[dict, dict, dict, dict, set]:
    courses_by_slot, students_by_course, rooms, missing_courses = ingest_data(
        timetable_path, students_path, rooms_path
    )
    slot_data, single_course_slots = build_slot_data(courses_by_slot, students_by_course)
    return (
        courses_by_slot,
        students_by_course,
        rooms,
        slot_data,
        single_course_slots,
        missing_courses,
    )
