"""Exam seating allocation V2 — practical, course-centric bench pairing."""

from v2.allocate import allocate_slot, allocate_slot_best_of_k
from v2.models import AllocationScore, SlotAllocation

__all__ = [
    "allocate_slot",
    "allocate_slot_best_of_k",
    "AllocationScore",
    "SlotAllocation",
]
