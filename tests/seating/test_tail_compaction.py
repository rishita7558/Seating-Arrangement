import unittest

from seating.models import Bench, SlotAllocation
from seating.placement import allocate_benches_to_rooms, count_internal_placement_holes


class TestTailCompaction(unittest.TestCase):
    def test_no_partial_bench_drops_seat_b(self):
        benches = [
            Bench("A1", "B1", "C1", "C2", False),
            Bench("A2", "B2", "C1", "C2", False),
            Bench("A3", "B3", "C1", "C2", False),
        ]
        rooms = {"C202": {"rows": 2, "cols": 2, "capacity": 4}}
        room_allocs, unseated = allocate_benches_to_rooms(benches, rooms=rooms)
        self.assertEqual(unseated, ["A3", "B3"])
        room = room_allocs[0]
        self.assertEqual(room.grid[0][0], ("A1", "B1"))
        self.assertEqual(room.grid[1][0], ("A2", "B2"))
        self.assertEqual(room.grid[0][1], (None, None))

    def test_internal_holes_zero_when_halves_at_tail(self):
        benches = [
            Bench("A1", "B1", "C1", "C2", False),
            Bench("A2", "B2", "C1", "C2", False),
            Bench("A3", None, "C1", None, False),
        ]
        rooms = {"C202": {"rows": 4, "cols": 2, "capacity": 16}}
        room_allocs, _ = allocate_benches_to_rooms(benches, rooms=rooms)
        alloc = SlotAllocation(
            date="d",
            slot="FN",
            rooms=room_allocs,
            unseated=[],
            benches_stream=benches,
        )
        internal_empty, internal_half = count_internal_placement_holes(alloc)
        self.assertEqual(internal_empty, 0)
        self.assertLessEqual(internal_half, 1)


if __name__ == "__main__":
    unittest.main()
