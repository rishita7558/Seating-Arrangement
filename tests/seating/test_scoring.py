import unittest

from seating.models import Bench, RoomAllocation, SlotAllocation
from seating.scoring import score_allocation


class TestScoring(unittest.TestCase):
    def test_scoring_formula(self):
        grid = [[("A", "B"), (None, None)]]
        course_grid = [[("CS", "CS"), (None, None)]]
        room = RoomAllocation(
            room_number="C202",
            rows=1,
            cols=2,
            capacity=4,
            grid=grid,
            course_grid=course_grid,
        )
        alloc = SlotAllocation(
            date="01-01-2026",
            slot="FN",
            rooms=[room],
            unseated=[],
            benches_stream=[],
        )
        score = score_allocation(alloc)
        # 1 conflict bench, 2 empty seats (capacity 4 - 2 filled), no fragmentation
        self.assertEqual(score.same_course_benches, 1)
        self.assertEqual(score.empty_seat_slots, 2)
        self.assertEqual(score.stream_fragmentation, 0)
        score_strict = score_allocation(alloc, mode="strict")
        expected = 1 * 1000 + 2 * 50 + 0 * 120 + 0 * 25 - 50.0
        self.assertEqual(score_strict.total, int(expected))


if __name__ == "__main__":
    unittest.main()
