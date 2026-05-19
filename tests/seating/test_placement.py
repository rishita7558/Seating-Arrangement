import unittest

from seating.models import Bench
from seating.placement import allocate_benches_to_rooms, room_fill_positions


class TestPlacement(unittest.TestCase):
    def test_column_major_fill(self):
        rows, cols, bench_limit = 4, 2, 6
        positions = room_fill_positions(rows, cols, bench_limit)
        self.assertEqual(
            positions,
            [(0, 0), (1, 0), (2, 0), (3, 0), (0, 1), (1, 1)],
        )

    def test_no_internal_gaps_in_walk(self):
        benches = [
            Bench("A1", "B1", "C1", "C2", False),
            Bench("A2", "B2", "C1", "C2", False),
            Bench("A3", None, "C1", None, False),
        ]
        rooms = {
            "C202": {"rows": 4, "cols": 2, "capacity": 16},
        }
        room_allocs, _ = allocate_benches_to_rooms(benches, rooms=rooms)
        room = room_allocs[0]
        bench_limit = (min(room.capacity, room.rows * room.cols * 2) + 1) // 2
        positions = room_fill_positions(room.rows, room.cols, bench_limit)

        seen_empty = False
        for r, c in positions:
            a, b = room.grid[r][c]
            filled = bool(a or b)
            if not filled:
                seen_empty = True
            elif seen_empty:
                self.fail("Empty bench between filled cells in column-major walk")


if __name__ == "__main__":
    unittest.main()
