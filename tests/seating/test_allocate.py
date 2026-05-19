import unittest

from seating.allocate import allocate_slot


class TestAllocate(unittest.TestCase):
    def test_end_to_end_small(self):
        students = [
            ("24BCS001", "CS101"),
            ("24BCS002", "CS101"),
            ("24MEC001", "ME201"),
            ("24MEC002", "ME201"),
        ]
        rooms = {
            "C202": {"rows": 4, "cols": 2, "capacity": 16},
        }
        alloc = allocate_slot(
            date="15-04-2026",
            slot="FN",
            students=students,
            rooms=rooms,
        )
        self.assertEqual(len(alloc.unseated), 0)
        filled = 0
        for room in alloc.rooms:
            for row in room.grid:
                for a, b in row:
                    if a:
                        filled += 1
                    if b:
                        filled += 1
        self.assertEqual(filled, 4)


if __name__ == "__main__":
    unittest.main()
