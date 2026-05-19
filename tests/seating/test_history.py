import unittest

from seating.history import GenerationHistory, count_repeats, extract_seat_assignments
from seating.models import RoomAllocation, SlotAllocation


class TestHistory(unittest.TestCase):
    def _slot(self, grid, room="C202"):
        return SlotAllocation(
            date="15-04-2026",
            slot="FN",
            rooms=[
                RoomAllocation(
                    room_number=room,
                    rows=2,
                    cols=1,
                    capacity=4,
                    grid=grid,
                    course_grid=[[("C1", "C2")]],
                )
            ],
            unseated=[],
            benches_stream=[],
        )

    def test_repeat_seat_counts_within_generation(self):
        history = GenerationHistory()
        first = self._slot([[("A1", "B1")]])
        history.record(extract_seat_assignments(first))

        second = self._slot([[("A1", "B2")]])
        room, seat, mate = count_repeats(second, history)
        self.assertEqual(room, 1)
        self.assertEqual(seat, 1)
        self.assertEqual(mate, 0)

    def test_first_slot_has_zero_repeats(self):
        history = GenerationHistory()
        alloc = self._slot([[("A1", "B1")]])
        self.assertEqual(count_repeats(alloc, history), (0, 0, 0))


if __name__ == "__main__":
    unittest.main()
