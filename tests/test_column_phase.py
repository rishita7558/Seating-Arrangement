"""Column-phase placement: at most one seat-A and one seat-B phase change per logical column."""

from __future__ import annotations

import random
import unittest

from allocator import (
    _bench_phase_id,
    allocate_to_rooms,
    parse_roll_meta,
)


def _phase_at_cell_a(
    grid: list[list[tuple[str | None, str | None]]],
    roll_to_meta: dict[str, RollMeta],
    r: int,
    c: int,
) -> tuple[int, str] | None:
    a, _b = grid[r][c]
    if not a:
        return None
    return _bench_phase_id((a, None), roll_to_meta)


def _phase_at_cell_b(
    grid: list[list[tuple[str | None, str | None]]],
    roll_to_meta: dict[str, RollMeta],
    r: int,
    c: int,
) -> tuple[int, str] | None:
    _a, b = grid[r][c]
    if not b:
        return None
    return _bench_phase_id((b, None), roll_to_meta)


def _max_phase_runs(phases: list[tuple[int, str]]) -> int:
    runs: list[tuple[int, str]] = []
    for p in phases:
        if not runs or runs[-1] != p:
            runs.append(p)
    return len(runs)


class TestColumnPhasePlacement(unittest.TestCase):
    def test_at_most_two_a_phase_runs_per_logical_column(self) -> None:
        rolls = [
            "24BCS001",
            "24BCS002",
            "24BDS001",
            "24BDS002",
            "24BEC001",
            "24BEC002",
        ]
        roll_to_meta = {r: parse_roll_meta(r) for r in rolls}
        roll_to_course = {r: "CS" for r in rolls}
        benches = [(r, None) for r in rolls]
        rooms_in_order = [("R1", {"rows": 2, "cols": 3, "capacity": 12})]

        allocs, rem = allocate_to_rooms(
            benches,
            rooms_in_order=rooms_in_order,
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
            rng=random.Random(0),
        )
        self.assertEqual(rem, [])
        self.assertEqual(len(allocs), 1)
        grid = allocs[0].grid
        rows, cols = allocs[0].rows, allocs[0].cols
        r0, c0 = 0, 0

        bench_limit = 6
        positions: list[tuple[int, int]] = []
        for k in range(bench_limit):
            c = (c0 + k // rows) % cols
            r = (r0 + k % rows) % rows
            positions.append((r, c))

        for start in range(0, len(positions), rows):
            block = positions[start : start + rows]
            phases = [
                _phase_at_cell_a(grid, roll_to_meta, r, c)
                for r, c in block
                if _phase_at_cell_a(grid, roll_to_meta, r, c) is not None
            ]
            if len(phases) <= 1:
                continue
            self.assertLessEqual(
                _max_phase_runs(phases),
                2,
                msg=f"column block {block} seat A should have at most two phase runs, got {phases}",
            )

    def test_at_most_two_b_phase_runs_per_logical_column(self) -> None:
        """Right seat: two 23BCS then one 23BEC (one B-phase transition in a single column)."""
        rolls_a = ["24BCS001", "24BCS002", "24BCS003"]
        rolls_b = ["23BCS001", "23BCS002", "23BEC001"]
        rolls = rolls_a + rolls_b
        roll_to_meta = {r: parse_roll_meta(r) for r in rolls}
        roll_to_course = {r: "CS" for r in rolls}
        benches = list(zip(rolls_a, rolls_b))
        rooms_in_order = [("R1", {"rows": 3, "cols": 1, "capacity": 6})]

        allocs, rem = allocate_to_rooms(
            benches,
            rooms_in_order=rooms_in_order,
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
            rng=None,
        )
        self.assertEqual(rem, [])
        grid = allocs[0].grid
        rows, cols = 3, 1
        positions = [(r, 0) for r in range(rows)]
        phases_b = [
            _phase_at_cell_b(grid, roll_to_meta, r, c)
            for r, c in positions
            if _phase_at_cell_b(grid, roll_to_meta, r, c) is not None
        ]
        self.assertEqual(len(phases_b), 3)
        self.assertLessEqual(
            _max_phase_runs(phases_b),
            2,
            msg=f"seat B should have at most two phase runs, got {phases_b}",
        )

    def test_partial_capacity_empties_only_trailing_last_column(self) -> None:
        """56 / 64 seats: pack from COL1; only the last grid column has empty bench rows."""
        rolls = [f"24BCS{i:03d}" for i in range(1, 29)]
        roll_to_meta = {r: parse_roll_meta(r) for r in rolls}
        roll_to_course = {r: "CS" for r in rolls}
        benches = [(r, None) for r in rolls]
        rows, cols = 8, 4
        rooms_in_order = [("R1", {"rows": rows, "cols": cols, "capacity": 56})]

        allocs, rem = allocate_to_rooms(
            benches,
            rooms_in_order=rooms_in_order,
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
            rng=random.Random(99),
        )
        self.assertEqual(rem, [])
        grid = allocs[0].grid
        last_c = cols - 1
        for c in range(last_c):
            for r in range(rows):
                self.assertIsNotNone(grid[r][c][0], msg=f"expected fill at r={r} c={c}")
        for r in range(rows // 2):
            self.assertIsNotNone(grid[r][last_c][0], msg=f"expected fill top half last col r={r}")
        for r in range(rows // 2, rows):
            self.assertIsNone(grid[r][last_c][0], msg=f"expected empty bottom last col r={r}")


    def test_no_internal_empty_benches_when_benches_remain(self) -> None:
        """No empty bench row between two filled rows in column-major walk order."""
        rolls = [
            "24BCS001",
            "24BCS002",
            "24BDS001",
            "24BDS002",
            "24BEC001",
            "24BEC002",
            "23BCS001",
            "23BCS002",
        ]
        roll_to_meta = {r: parse_roll_meta(r) for r in rolls}
        roll_to_course = {r: "CS" for r in rolls}
        benches = [(rolls[i], rolls[i + 1] if i + 1 < len(rolls) else None) for i in range(0, len(rolls), 2)]
        rooms_in_order = [("R1", {"rows": 4, "cols": 2, "capacity": 16})]

        from allocator import DateSlotAllocation, _count_internal_empty_benches

        allocs, rem = allocate_to_rooms(
            benches,
            rooms_in_order=rooms_in_order,
            roll_to_course=roll_to_course,
            roll_to_meta=roll_to_meta,
            rng=None,
        )
        self.assertEqual(rem, [])
        alloc = DateSlotAllocation(date="d", slot="FN", rooms=allocs, unseated=[])
        self.assertEqual(_count_internal_empty_benches(alloc), 0)


if __name__ == "__main__":
    unittest.main()
