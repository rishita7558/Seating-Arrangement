"""Strip-level bench reorder: worst-heavy strips move later."""

from __future__ import annotations

import unittest

from allocator import (
    _partition_benches_into_seat_a_strips,
    _reorder_bench_strips_tail_worst,
    parse_roll_meta,
)


class TestStripPartition(unittest.TestCase):
    def test_consecutive_serial_same_strip(self) -> None:
        roll_to_meta = {f"24BCS{i:03d}": parse_roll_meta(f"24BCS{i:03d}") for i in (1, 2, 3)}
        benches = [(f"24BCS{i:03d}", "x") for i in (1, 2, 3)]
        strips = _partition_benches_into_seat_a_strips(benches, roll_to_meta)
        self.assertEqual(len(strips), 1)
        self.assertEqual(len(strips[0]), 3)

    def test_serial_gap_same_cohort_one_strip(self) -> None:
        """Serial gap does not cut; same (year, branch) on seat A stays one strip."""
        roll_to_meta = {
            "24BCS001": parse_roll_meta("24BCS001"),
            "24BCS003": parse_roll_meta("24BCS003"),
        }
        benches = [("24BCS001", "a"), ("24BCS003", "b")]
        strips = _partition_benches_into_seat_a_strips(benches, roll_to_meta)
        self.assertEqual(len(strips), 1)
        self.assertEqual(len(strips[0]), 2)

    def test_cohort_change_splits(self) -> None:
        roll_to_meta = {
            "24BCS001": parse_roll_meta("24BCS001"),
            "24BEC001": parse_roll_meta("24BEC001"),
        }
        benches = [("24BCS001", "a"), ("24BEC001", "b")]
        strips = _partition_benches_into_seat_a_strips(benches, roll_to_meta)
        self.assertEqual(len(strips), 2)


class TestStripReorder(unittest.TestCase):
    def test_worst_strip_moves_after_safe_strip(self) -> None:
        import random

        roll_to_meta = {
            "24BCS001": parse_roll_meta("24BCS001"),
            "24BCS002": parse_roll_meta("24BCS002"),
            "24BEC001": parse_roll_meta("24BEC001"),
            "23BCS001": parse_roll_meta("23BCS001"),
        }
        roll_to_course = {r: "CS" for r in roll_to_meta}
        # Two strips: (24,cs) worst bench, then (24,ec) safe cross-year/branch
        benches = [("24BCS001", "24BCS002"), ("24BEC001", "23BCS001")]
        out = _reorder_bench_strips_tail_worst(
            benches,
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
            rng=random.Random(0),
        )
        self.assertEqual(out[0][0], "24BEC001")


if __name__ == "__main__":
    unittest.main()
