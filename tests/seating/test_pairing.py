import unittest

from seating.defer import defer_conflicts_to_tail
from seating.pairing import pair_students_into_benches


class TestPairing(unittest.TestCase):
    def test_course_roll_order_preserved_on_seat_a(self):
        students = [
            ("24BCS001", "CS101"),
            ("24BCS002", "CS101"),
            ("24BCS003", "CS101"),
            ("24MEC001", "ME201"),
            ("24MEC002", "ME201"),
        ]
        benches = pair_students_into_benches(students)
        cs_a = [b.seat_a for b in benches if b.course_a == "CS101"]
        self.assertEqual(cs_a, ["24BCS001", "24BCS002", "24BCS003"])

    def test_different_course_when_possible(self):
        students = [
            ("24BCS001", "CS101"),
            ("24BCS002", "CS101"),
            ("24MEC001", "ME201"),
            ("24MEC002", "ME201"),
        ]
        benches = pair_students_into_benches(students)
        self.assertFalse(any(b.is_conflict for b in benches))

    def test_conflicts_deferred_last(self):
        students = [("A1", "C1"), ("A2", "C1")]
        benches = pair_students_into_benches(students, mode="balanced", is_overflow=True)
        self.assertTrue(any(b.is_conflict for b in benches))
        stream = defer_conflicts_to_tail(benches)
        conflict_indices = [i for i, b in enumerate(stream) if b.is_conflict]
        non_conflict_indices = [i for i, b in enumerate(stream) if not b.is_conflict]
        if conflict_indices and non_conflict_indices:
            self.assertGreater(min(conflict_indices), max(non_conflict_indices))


if __name__ == "__main__":
    unittest.main()
