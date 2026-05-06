from __future__ import annotations

from typing import Dict, Iterable, List, Set, Tuple


class GroupingError(Exception):
    """Raised when slot grouping encounters invalid data."""


def _dedupe_preserve_order(items: Iterable[str]) -> List[str]:
    seen: Set[str] = set()
    result: List[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def build_slot_data(
    courses_by_slot: Dict[str, List[str]],
    students_by_course: Dict[str, List[str]],
) -> Tuple[Dict[str, Dict[str, List[str]]], Set[str]]:
    """
    Build slot-to-course-to-students mapping.

    Returns a tuple of (slot_data, single_course_slots).
    """
    slot_data: Dict[str, Dict[str, List[str]]] = {"FN": {}, "AN": {}}
    single_course_slots: Set[str] = set()

    for slot, courses in courses_by_slot.items():
        if slot not in slot_data:
            slot_data[slot] = {}

        unique_courses = _dedupe_preserve_order(courses)
        if len(unique_courses) == 1:
            single_course_slots.add(slot)

        seen_students: Set[str] = set()
        for course in unique_courses:
            raw_students = students_by_course.get(course, [])
            students = _dedupe_preserve_order(raw_students)

            # Remove duplicates safely within the slot.
            filtered_students: List[str] = []
            for student in students:
                if student in seen_students:
                    continue
                seen_students.add(student)
                filtered_students.append(student)

            slot_data[slot][course] = filtered_students

    return slot_data, single_course_slots
