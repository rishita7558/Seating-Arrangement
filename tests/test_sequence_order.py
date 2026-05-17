"""Per-side cohort serial monotonicity in room fill order."""

from __future__ import annotations

import unittest

from allocator import (
    DateSlotAllocation,
    _count_side_serial_inversions,
    allocate_date_slot,
    allocate_to_rooms,
    parse_roll_meta,
)


class TestSequenceOrder(unittest.TestCase):
    def test_single_cohort_both_sides_monotonic(self) -> None:
        rolls = [f"24BCS{i:03d}" for i in range(1, 9)]
        roll_to_meta = {r: parse_roll_meta(r) for r in rolls}
        roll_to_course = {r: "CS" for r in rolls}
        benches = [(rolls[i], rolls[i + 1]) for i in range(0, len(rolls), 2)]
        rooms_in_order = [("R1", {"rows": 4, "cols": 2, "capacity": 16})]

        allocs, rem = allocate_to_rooms(
            benches,
            rooms_in_order=rooms_in_order,
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
            rng=None,
        )
        self.assertEqual(rem, [])
        alloc = DateSlotAllocation(date="d", slot="FN", rooms=allocs, unseated=[])
        self.assertEqual(_count_side_serial_inversions(alloc, roll_to_meta), 0)

    def test_allocate_date_slot_low_inversions(self) -> None:
        students = [(f"24BCS{i:03d}", "CS") for i in range(1, 17)]
        students += [(f"24BEC{i:03d}", "CS") for i in range(1, 9)]
        rooms = {"R1": {"rows": 8, "cols": 2, "capacity": 32}}
        alloc = allocate_date_slot(
            date="2026-04-16",
            slot="FN",
            students=students,
            rooms=rooms,
            allow_same_course_everywhere=True,
            rng=None,
        )
        roll_to_meta = {r: parse_roll_meta(r) for r, _ in students}
        inv = _count_side_serial_inversions(alloc, roll_to_meta)
        self.assertLessEqual(inv, 4, msg=f"expected few inversions, got {inv}")


if __name__ == "__main__":
    unittest.main()
