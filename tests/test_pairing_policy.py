"""Pairing: defer same-cohort worst B until other queues empty; optional cohort rotation."""

from __future__ import annotations

import random
import unittest

from allocator import StudentExam, pair_students_for_benches, parse_roll_meta


def _stu(roll: str, course: str = "CS") -> StudentExam:
    return StudentExam(roll, course, parse_roll_meta(roll))


def _is_bcs_bcs_worst(a: str, b: str | None, course: str = "CS") -> bool:
    if not b:
        return False
    if not (a.upper().startswith("24BCS") and b.upper().startswith("24BCS")):
        return False
    return True  # same year same branch same course in this test roster


class TestPairingDeferSameCohortWorst(unittest.TestCase):
    def test_no_bcs_bcs_while_bec_remain(self) -> None:
        """Two 24BCS and two 24BEC same course: never pair BCS|BCS; both BEC used as B."""
        students = [
            _stu("24BCS001"),
            _stu("24BCS002"),
            _stu("24BEC001"),
            _stu("24BEC002"),
        ]
        benches, unpaired = pair_students_for_benches(
            students,
            allow_same_course_everywhere=True,
            allow_same_course_if_forced=False,
            rng=None,
            history=None,
        )
        self.assertEqual(unpaired, [])
        self.assertEqual(len(benches), 2)
        for ra, rb in benches:
            self.assertFalse(
                _is_bcs_bcs_worst(ra, rb),
                msg=f"unexpected worst bench {ra}|{rb}",
            )
        bec_bs = {b for _a, b in benches if b}
        self.assertEqual(bec_bs, {"24BEC001", "24BEC002"})

    def test_bcs_bcs_only_after_other_branches_used(self) -> None:
        """More BCS than cross-branch mates: any BCS|BCS worst only after BEC and BDS gone."""
        students = (
            [_stu(f"24BCS{i:03d}") for i in range(1, 8)]
            + [_stu(f"24BEC{i:03d}") for i in range(1, 3)]
            + [_stu(f"24BDS{i:03d}") for i in range(1, 4)]
        )
        benches, unpaired = pair_students_for_benches(
            students,
            allow_same_course_everywhere=True,
            allow_same_course_if_forced=False,
            rng=None,
            history=None,
        )
        self.assertEqual(unpaired, [])
        bec = {f"24BEC{i:03d}" for i in range(1, 3)}
        bds = {f"24BDS{i:03d}" for i in range(1, 4)}
        seen_worst = False
        used_mates: set[str] = set()
        for ra, rb in benches:
            if not rb:
                continue
            if _is_bcs_bcs_worst(ra, rb):
                self.assertTrue(
                    used_mates >= bec | bds,
                    msg=f"worst BCS|BCS before all BEC/BDS placed: {ra}|{rb} used={used_mates}",
                )
                seen_worst = True
            if rb in bec | bds:
                used_mates.add(rb)
        self.assertTrue(seen_worst, msg="expected at least one BCS|BCS after mates exhausted")


class TestCohortRotation(unittest.TestCase):
    def test_rng_rotates_so_first_bec_on_b_not_always_001(self) -> None:
        """With rng, cyclic rotation can make first BEC pulled as B not be ...001."""
        students = (
            [_stu(f"24BCS{i:03d}") for i in range(1, 15)]
            + [_stu(f"24BEC{i:03d}") for i in range(1, 11)]
        )
        found_non001_first = False
        for seed in range(200):
            benches, _ = pair_students_for_benches(
                students,
                allow_same_course_everywhere=True,
                allow_same_course_if_forced=False,
                rng=random.Random(seed),
                history=None,
            )
            first_bec_b: str | None = None
            for ra, rb in benches:
                if rb and rb.upper().startswith("24BEC"):
                    first_bec_b = rb
                    break
            if first_bec_b and first_bec_b.upper() != "24BEC001":
                found_non001_first = True
                break
        self.assertTrue(
            found_non001_first,
            msg="expected some seed to rotate BEC so first BEC on seat B is not 24BEC001",
        )


if __name__ == "__main__":
    unittest.main()
