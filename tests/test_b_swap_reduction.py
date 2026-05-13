"""Post-pairing B swaps reduce worst-case benches without changing seat A."""

from __future__ import annotations

import unittest

from allocator import (
    _count_worst_benches,
    _minimize_worst_benches_by_cross_b_swaps,
    parse_roll_meta,
)


class TestCrossBSwapReduction(unittest.TestCase):
    def test_two_worst_benches_become_zero_red(self) -> None:
        roll_to_meta = {
            "24BCS001": parse_roll_meta("24BCS001"),
            "24BCS002": parse_roll_meta("24BCS002"),
            "24BEC001": parse_roll_meta("24BEC001"),
            "24BEC002": parse_roll_meta("24BEC002"),
        }
        roll_to_course = {r: "CS" for r in roll_to_meta}
        benches = [
            ("24BCS001", "24BCS002"),
            ("24BEC001", "24BEC002"),
        ]
        self.assertEqual(_count_worst_benches(benches, roll_to_course, roll_to_meta), 2)
        out = _minimize_worst_benches_by_cross_b_swaps(
            list(benches),
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
        )
        self.assertEqual(_count_worst_benches(out, roll_to_course, roll_to_meta), 0)
        anchors = [bb[0] for bb in out]
        self.assertEqual(set(anchors), {"24BCS001", "24BEC001"})

    def test_seat_a_unchanged_per_index(self) -> None:
        roll_to_meta = {f"24BCS{i:03d}": parse_roll_meta(f"24BCS{i:03d}") for i in (1, 2, 3)}
        roll_to_meta["24BEC001"] = parse_roll_meta("24BEC001")
        roll_to_course = {r: "CS" for r in roll_to_meta}
        benches = [
            ("24BCS001", "24BCS002"),
            ("24BCS003", "24BEC001"),
        ]
        out = _minimize_worst_benches_by_cross_b_swaps(
            list(benches),
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
        )
        for k, (a_old, _b_old) in enumerate(benches):
            self.assertEqual(out[k][0], a_old)


if __name__ == "__main__":
    unittest.main()
