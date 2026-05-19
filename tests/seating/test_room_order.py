import unittest

from seating.allocate import allocate_slot
from seating.placement import room_sort_key, sequential_room_order
from seating.packing import select_rooms_for_packing


class TestSequentialRoomOrder(unittest.TestCase):
    def test_sequential_room_order_sorted(self):
        rooms = {
            "C305": {"rows": 4, "cols": 2, "capacity": 16},
            "C202": {"rows": 4, "cols": 2, "capacity": 16},
            "C203": {"rows": 4, "cols": 2, "capacity": 16},
        }
        self.assertEqual(sequential_room_order(rooms), ["C202", "C203", "C305"])

    def test_packing_prefix_starts_at_lowest_room(self):
        rooms = {
            "C402": {"rows": 4, "cols": 2, "capacity": 48},
            "C202": {"rows": 4, "cols": 2, "capacity": 48},
            "C203": {"rows": 4, "cols": 2, "capacity": 48},
        }
        picked = select_rooms_for_packing(rooms, 60)
        self.assertEqual(picked[0], "C202")
        self.assertNotEqual(picked[0], "C402")

    def test_allocation_rooms_are_sequential_prefix(self):
        rooms = {
            "C305": {"rows": 2, "cols": 2, "capacity": 8},
            "C202": {"rows": 2, "cols": 2, "capacity": 8},
            "C203": {"rows": 2, "cols": 2, "capacity": 8},
        }
        students = [(f"24BCS{i:03d}", "CS") for i in range(1, 13)]
        alloc = allocate_slot(
            date="15-04-2026",
            slot="FN",
            students=students,
            rooms=rooms,
            rng=None,
        )
        used = [r.room_number for r in alloc.rooms]
        self.assertEqual(used, sorted(used, key=room_sort_key))
        self.assertEqual(used[0], "C202")


if __name__ == "__main__":
    unittest.main()
