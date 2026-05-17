"""Post-pairing B swaps reduce worst-case benches without changing seat A."""

from __future__ import annotations

import unittest

from allocator import (
    StudentExam,
    _count_worst_benches,
    _minimize_worst_benches_by_cross_b_swaps,
    pair_students_for_benches,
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

    def test_large_n_red_fixed_by_red_times_non_red_swap(self) -> None:
        """Regression: n>80 path must try red×non-red, not only red×red."""
        roll_to_meta = {f"24BCS{i:03d}": parse_roll_meta(f"24BCS{i:03d}") for i in range(1, 6)}
        roll_to_meta.update({f"24BEC{i:03d}": parse_roll_meta(f"24BEC{i:03d}") for i in range(1, 6)})
        roll_to_course = {r: "CS" for r in roll_to_meta}
        benches: list[tuple[str | None, str | None]] = [("24BCS001", "24BCS002")]
        for i in range(3, 6):
            benches.append((f"24BCS{i:03d}", f"24BCS{i+1:03d}" if i < 5 else None))
        benches.append(("24BEC001", "24BEC002"))
        for i in range(3, 5):
            benches.append((f"24BEC{i:03d}", f"24BEC{i+1:03d}"))
        self.assertGreater(_count_worst_benches(benches, roll_to_course, roll_to_meta), 0)
        out = _minimize_worst_benches_by_cross_b_swaps(
            benches,
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
        )
        self.assertLess(
            _count_worst_benches(out, roll_to_course, roll_to_meta),
            _count_worst_benches(benches, roll_to_course, roll_to_meta),
        )


class TestPairingHalfBench(unittest.TestCase):
    def test_no_half_bench_when_mate_exists(self) -> None:
        students = (
            [_stu(f"24BCS{i:03d}") for i in range(1, 4)]
            + [_stu(f"24BEC{i:03d}") for i in range(1, 4)]
        )
        benches, unpaired = pair_students_for_benches(
            students,
            allow_same_course_everywhere=True,
            allow_same_course_if_forced=False,
            rng=None,
            history=None,
        )
        self.assertEqual(unpaired, [])
        self.assertTrue(all(a and b for a, b in benches))


def _stu(roll: str, course: str = "CS") -> StudentExam:
    return StudentExam(roll, course, parse_roll_meta(roll))


if __name__ == "__main__":
    unittest.main()
