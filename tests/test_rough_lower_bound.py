"""Tests for rough_min_same_cohort_worst_benches_lower_bound."""

from __future__ import annotations

import unittest

from allocator import rough_min_same_cohort_worst_benches_lower_bound


class TestRoughLowerBound(unittest.TestCase):
    def test_balanced_two_cohorts(self) -> None:
        self.assertEqual(
            rough_min_same_cohort_worst_benches_lower_bound({(24, "cs"): 2, (24, "ec"): 2}),
            0,
        )

    def test_one_large_cohort(self) -> None:
        # 3 in CS, 1 elsewhere → 2*3-4=2 excess → 2//2=1 bench must be internal to CS
        self.assertEqual(
            rough_min_same_cohort_worst_benches_lower_bound({(24, "cs"): 3, (24, "ec"): 1}),
            1,
        )

    def test_odd_excess_singleton(self) -> None:
        # 4 in CS, 1 elsewhere → excess=3 → one CS can pair out, 3 CS left → 1 full internal bench
        self.assertEqual(
            rough_min_same_cohort_worst_benches_lower_bound({(24, "cs"): 4, (24, "ec"): 1}),
            1,
        )


if __name__ == "__main__":
    unittest.main()
