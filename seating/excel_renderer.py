from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Literal, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from seating.models import RoomAllocation
from seating.placement import room_fill_positions, room_sort_key
from seating.summary import SlotSummary


Orientation = Literal["board_facing", "window_facing"]


@dataclass(frozen=True)
class SheetContext:
    room_number: str
    date: str
    slot: Literal["FN", "AN"]
    orientation: Orientation


_THIN = Side(style="thin", color="000000")
_BORDER_THIN = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
_BOLD = Font(bold=True)
_FILL_LEFT = PatternFill("solid", fgColor="E6E6E6")
_FILL_RIGHT = PatternFill("solid", fgColor="D0D0D0")
_FILL_CONFLICT = PatternFill("solid", fgColor="E57373")
_FONT_CONFLICT = Font(bold=True, color="7F0000")
_FILL_UNUSED = PatternFill("solid", fgColor="BDBDBD")


def _set_col_widths(ws: Worksheet, start_col: int, seat_cols: int) -> None:
    for ci in range(1, start_col):
        ws.column_dimensions[get_column_letter(ci)].width = 4.0
    for ci in range(start_col, start_col + seat_cols):
        ws.column_dimensions[get_column_letter(ci)].width = 12.0
    for ci in range(start_col + seat_cols, start_col + seat_cols + 4):
        ws.column_dimensions[get_column_letter(ci)].width = 4.0


def _merge_box(ws: Worksheet, r1: int, c1: int, r2: int, c2: int, value: str, bold: bool = True) -> None:
    ws.merge_cells(start_row=r1, start_column=c1, end_row=r2, end_column=c2)
    cell = ws.cell(row=r1, column=c1, value=value)
    cell.alignment = _CENTER
    if bold:
        cell.font = _BOLD
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            ws.cell(row=r, column=c).border = _BORDER_THIN


def _used_rows_per_column(room: RoomAllocation) -> List[int]:
    rows, cols = room.rows, room.cols
    bench_limit = (min(room.capacity, rows * cols * 2) + 1) // 2
    positions = room_fill_positions(rows, cols, bench_limit)
    used = [0] * cols
    for r, c in positions:
        a, b = room.grid[r][c]
        if a or b:
            used[c] = max(used[c], r + 1)
    return used


def _border_range(ws: Worksheet, r1: int, c1: int, r2: int, c2: int) -> None:
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            cell = ws.cell(row=r, column=c)
            cell.border = _BORDER_THIN
            cell.alignment = _CENTER


def _render_board_facing(ws: Worksheet, room: RoomAllocation, ctx: SheetContext) -> None:
    rows, cols = room.rows, room.cols
    seat_cols = cols * 2
    grid_top = 5
    grid_left = 3
    data_top = grid_top + 1
    data_bottom = data_top + rows - 1
    grid_right = grid_left + seat_cols - 1

    _set_col_widths(ws, grid_left, seat_cols)

    ws.cell(row=2, column=grid_left - 1, value="Room").alignment = Alignment(horizontal="right", vertical="center")
    _merge_box(ws, 2, grid_left, 2, grid_left + 1, ctx.room_number, bold=True)

    board_left = grid_left + max(0, (seat_cols // 2) - 2)
    board_right = min(grid_right, board_left + 3)
    _merge_box(ws, 1, board_left, 2, board_right, "BOARD", bold=True)

    ws.cell(row=1, column=grid_right + 2, value="Date").alignment = Alignment(horizontal="left", vertical="center")
    ws.cell(row=1, column=grid_right + 4, value=ctx.date).alignment = Alignment(horizontal="left", vertical="center")
    ws.cell(row=2, column=grid_right + 2, value="session").alignment = Alignment(horizontal="left", vertical="center")
    _merge_box(ws, 2, grid_right + 4, 2, grid_right + 5, ctx.slot, bold=True)

    _merge_box(ws, data_top, grid_left - 2, data_bottom, grid_left - 2, "WINDOW", bold=True)
    _merge_box(ws, data_top, grid_right + 2, data_bottom, grid_right + 2, "DOOR", bold=True)

    for ci in range(cols):
        c_start = grid_left + ci * 2
        c_end = c_start + 1
        _merge_box(ws, grid_top, c_start, grid_top, c_end, f"COL{ci+1}", bold=True)

    _border_range(ws, data_top, grid_left, data_bottom, grid_right)

    conflict_found = False
    used_rows = _used_rows_per_column(room)
    for c in range(cols):
        for r in range(rows):
            if r >= used_rows[c]:
                for col_off in (0, 1):
                    cell = ws.cell(row=data_top + r, column=grid_left + c * 2 + col_off, value="")
                    cell.alignment = _CENTER
                    cell.fill = _FILL_UNUSED
                continue
            seat_a, seat_b = room.grid[r][c]
            cell_a = ws.cell(row=data_top + r, column=grid_left + c * 2, value=seat_a or "")
            cell_b = ws.cell(row=data_top + r, column=grid_left + c * 2 + 1, value=seat_b or "")
            cell_a.alignment = _CENTER
            cell_b.alignment = _CENTER
            cell_a.fill = _FILL_LEFT
            cell_b.fill = _FILL_RIGHT

            ca, cb = room.course_grid[r][c]
            if ca and cb and ca == cb:
                conflict_found = True
                cell_a.fill = _FILL_CONFLICT
                cell_b.fill = _FILL_CONFLICT
                cell_a.font = _FONT_CONFLICT
                cell_b.font = _FONT_CONFLICT

    if conflict_found:
        _merge_box(
            ws,
            3,
            grid_left,
            3,
            grid_right,
            "NOTE: Red = same course on both seats (conflict bench).",
            bold=True,
        )
        ws.cell(row=3, column=grid_left).fill = _FILL_CONFLICT
        ws.cell(row=3, column=grid_left).font = _FONT_CONFLICT


def _render_window_facing(ws: Worksheet, room: RoomAllocation, ctx: SheetContext) -> None:
    rows, cols = room.rows, room.cols
    seat_cols = cols * 2
    grid_top = 5
    grid_left = 3
    data_top = grid_top + 1
    data_bottom = data_top + rows - 1
    grid_right = grid_left + seat_cols - 1

    _set_col_widths(ws, grid_left, seat_cols)

    ws.cell(row=2, column=grid_left - 1, value="Room").alignment = Alignment(horizontal="right", vertical="center")
    _merge_box(ws, 2, grid_left, 2, grid_left + 1, ctx.room_number, bold=True)

    ws.cell(row=1, column=grid_right + 2, value="Date").alignment = Alignment(horizontal="left", vertical="center")
    ws.cell(row=1, column=grid_right + 4, value=ctx.date).alignment = Alignment(horizontal="left", vertical="center")
    ws.cell(row=2, column=grid_right + 2, value="session").alignment = Alignment(horizontal="left", vertical="center")
    _merge_box(ws, 2, grid_right + 4, 2, grid_right + 5, ctx.slot, bold=True)

    _merge_box(ws, grid_top - 2, grid_left, grid_top - 2, grid_right, "WINDOW", bold=True)
    _merge_box(ws, data_bottom + 2, grid_left, data_bottom + 2, grid_right, "DOOR", bold=True)
    _merge_box(ws, data_top, grid_right + 2, data_bottom, grid_right + 2, "BOARD", bold=True)

    for ci in range(cols):
        c_start = grid_left + ci * 2
        c_end = c_start + 1
        _merge_box(ws, grid_top, c_start, grid_top, c_end, f"COL{ci+1}", bold=True)

    _border_range(ws, data_top, grid_left, data_bottom, grid_right)

    conflict_found = False
    used_rows = _used_rows_per_column(room)
    for c in range(cols):
        for r in range(rows):
            if r >= used_rows[c]:
                for col_off in (0, 1):
                    cell = ws.cell(row=data_top + r, column=grid_left + c * 2 + col_off, value="")
                    cell.alignment = _CENTER
                    cell.fill = _FILL_UNUSED
                continue
            seat_a, seat_b = room.grid[r][c]
            cell_a = ws.cell(row=data_top + r, column=grid_left + c * 2, value=seat_a or "")
            cell_b = ws.cell(row=data_top + r, column=grid_left + c * 2 + 1, value=seat_b or "")
            cell_a.alignment = _CENTER
            cell_b.alignment = _CENTER
            cell_a.fill = _FILL_LEFT
            cell_b.fill = _FILL_RIGHT

            ca, cb = room.course_grid[r][c]
            if ca and cb and ca == cb:
                conflict_found = True
                cell_a.fill = _FILL_CONFLICT
                cell_b.fill = _FILL_CONFLICT
                cell_a.font = _FONT_CONFLICT
                cell_b.font = _FONT_CONFLICT

    if conflict_found:
        _merge_box(
            ws,
            3,
            grid_left,
            3,
            grid_right,
            "NOTE: Red = same course on both seats (conflict bench).",
            bold=True,
        )
        ws.cell(row=3, column=grid_left).fill = _FILL_CONFLICT
        ws.cell(row=3, column=grid_left).font = _FONT_CONFLICT


def render_room_sheet(ws: Worksheet, room: RoomAllocation, *, date: str, slot: Literal["FN", "AN"]) -> None:
    if room.cols == 3 and room.rows == 8:
        orientation: Orientation = "window_facing"
    else:
        orientation = "board_facing"

    ctx = SheetContext(
        room_number=room.room_number,
        date=date,
        slot=slot,
        orientation=orientation,
    )
    ws.title = room.room_number
    ws.sheet_view.showGridLines = False

    if orientation == "board_facing":
        _render_board_facing(ws, room, ctx)
    else:
        _render_window_facing(ws, room, ctx)


def _room_has_assigned_seat(room: RoomAllocation) -> bool:
    for row in room.grid:
        for a, b in row:
            if a or b:
                return True
    return False


def _render_summary_sheet(ws: Worksheet, summary: SlotSummary) -> None:
    ws.title = "Summary"
    ws.sheet_view.showGridLines = False
    headers = [
        "Date",
        "Slot",
        "Total students",
        "Benches used",
        "Conflict benches",
        "Half benches",
        "Repeat room",
        "Repeat seat",
        "Repeat mate",
        "Empty seat slots",
        "Room utilization %",
        "Rooms used",
    ]
    values = [
        summary.date,
        summary.slot,
        summary.total_students,
        summary.benches_used,
        summary.conflict_benches,
        summary.half_benches,
        summary.repeat_room,
        summary.repeat_seat,
        summary.repeat_mate,
        summary.empty_seat_slots,
        round(summary.utilization_pct, 2),
        ", ".join(summary.rooms_used),
    ]
    for col, (h, v) in enumerate(zip(headers, values), start=1):
        hc = ws.cell(row=1, column=col, value=h)
        hc.font = _BOLD
        hc.alignment = _CENTER
        vc = ws.cell(row=2, column=col, value=v)
        vc.alignment = _CENTER
    for col in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 18


def build_workbook(
    *,
    date: str,
    slot: Literal["FN", "AN"],
    rooms: Iterable[RoomAllocation],
    summary: Optional[SlotSummary] = None,
) -> Workbook:
    wb = Workbook()
    default = wb.active
    wb.remove(default)

    if summary is not None:
        ws_sum = wb.create_sheet(title="Summary", index=0)
        _render_summary_sheet(ws_sum, summary)

    room_list = sorted(
        [r for r in rooms if _room_has_assigned_seat(r)],
        key=lambda r: room_sort_key(r.room_number),
    )
    for room in room_list:
        ws = wb.create_sheet(title=room.room_number)
        render_room_sheet(ws, room, date=date, slot=slot)

    return wb
