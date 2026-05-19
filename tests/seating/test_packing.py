import unittest

from seating.allocate import allocate_slot
from seating.config import allow_same_course_pairing
from seating.packing import compact_bench_stream_to_tail, consolidate_half_benches_globally
from seating.pairing import pair_students_into_benches
from seating.models import Bench


class TestPacking(unittest.TestCase):
    def test_balanced_pairs_tail_same_course_instead_of_halves(self):
        """When only one course remains, balanced mode uses conflict benches not halves."""
        students = [(f"24BCS{i:03d}", "CS304") for i in range(1, 7)]
        students += [(f"24MEC{i:03d}", "ME201") for i in range(1, 5)]
        benches = pair_students_into_benches(students, mode="balanced", is_overflow=False)
        halves = [b for b in benches if b.is_half]
        conflicts = [b for b in benches if b.is_conflict]
        self.assertLessEqual(len(halves), 1)
        self.assertGreater(len(conflicts), 0)

    def test_consolidate_halves_globally(self):
        benches = [
            Bench("A1", None, "C1", None, False),
            Bench("A2", None, "C1", None, False),
        ]
        merged = consolidate_half_benches_globally(benches)
        self.assertEqual(len(merged), 1)
        self.assertTrue(merged[0].is_conflict)
        self.assertEqual(merged[0].seat_b, "A2")

    def test_compact_stream_order(self):
        benches = [
            Bench("A1", None, "C1", None, False),
            Bench("A2", "B2", "C1", "C2", False),
            Bench("A3", "B3", "C1", "C1", True),
        ]
        ordered = compact_bench_stream_to_tail(benches)
        tiers = [0 if not b.is_half and not b.is_conflict else 1 if b.is_conflict else 2 for b in ordered]
        self.assertEqual(tiers, sorted(tiers))

    def test_strict_allows_same_only_when_overflow(self):
        self.assertFalse(
            allow_same_course_pairing(
                mode="strict",
                is_overflow=False,
                only_anchor_course_remains=True,
                is_single_course_exam=False,
            )
        )
        self.assertTrue(
            allow_same_course_pairing(
                mode="strict",
                is_overflow=True,
                only_anchor_course_remains=False,
                is_single_course_exam=False,
            )
        )

    def test_balanced_allows_same_when_only_course_left(self):
        self.assertTrue(
            allow_same_course_pairing(
                mode="balanced",
                is_overflow=False,
                only_anchor_course_remains=True,
                is_single_course_exam=False,
            )
        )


if __name__ == "__main__":
    unittest.main()
