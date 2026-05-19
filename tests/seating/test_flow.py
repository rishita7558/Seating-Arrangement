import unittest

from seating.flow import count_column_cohort_resumption_breaks, cohort_key
from seating.models import RoomAllocation
from seating.pairing import pair_students_into_benches


class TestFlowContinuity(unittest.TestCase):
    def test_b_stream_continues_until_course_exhausted(self):
        """Seat B should not switch to a smaller cohort mid-stream."""
        students = []
        for i in range(1, 20):
            students.append((f"24BCS{i:03d}", "C_24BCS"))
        for i in range(51, 58):
            students.append((f"23BCS{i:03d}", "C_BCS"))
        students.append(("23BDS005", "C_BDS"))

        benches = pair_students_into_benches(students)
        b_rolls = [b.seat_b for b in benches if b.seat_b and b.seat_b.startswith("23BCS")]
        self.assertEqual(
            b_rolls,
            [f"23BCS{i:03d}" for i in range(51, 58)],
        )
        bds_indices = [i for i, b in enumerate(benches) if b.seat_b == "23BDS005"]
        bcs_indices = [i for i, b in enumerate(benches) if b.seat_b and b.seat_b.startswith("23BCS")]
        self.assertTrue(bds_indices and bcs_indices)
        self.assertGreater(min(bds_indices), max(bcs_indices))

    def test_cohort_resumption_break_detected(self):
        grid = [
            [("24BCS001", "23BCS051"), (None, None)],
            [("24BCS002", "23BCS052"), (None, None)],
            [("24BCS003", "23BDS005"), (None, None)],
            [("24BCS004", "23BCS056"), (None, None)],
        ]
        course_grid = [[(None, None)] * 2 for _ in range(4)]
        room = RoomAllocation(
            room_number="C204",
            rows=4,
            cols=2,
            capacity=16,
            grid=grid,
            course_grid=course_grid,
        )
        breaks = count_column_cohort_resumption_breaks([room])
        self.assertEqual(breaks, 1)

    def test_cohort_key_from_roll(self):
        self.assertEqual(cohort_key("23BCS051"), (23, "bcs"))


if __name__ == "__main__":
    unittest.main()
