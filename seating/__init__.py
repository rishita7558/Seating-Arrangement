"""Exam seating allocation — practical, course-centric bench pairing."""

from seating.allocate import allocate_slot, allocate_slot_best_of_k
from seating.models import AllocationScore, SlotAllocation

__all__ = [
    "allocate_slot",
    "allocate_slot_best_of_k",
    "AllocationScore",
    "SlotAllocation",
]
