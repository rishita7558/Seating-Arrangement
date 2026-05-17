from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Literal, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from allocator import RoomAllocation, RollMeta, _room_fill_positions, parse_roll_meta


class ExcelRenderError(Exception):
    """Raised when Excel rendering fails."""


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
# Same course on both seats, but not full worst-case (year/branch differ).
_FILL_SAME_COURSE = PatternFill("solid", fgColor="FFEBEE")  # light red / pink
_FONT_SAME_COURSE = Font(bold=True, color="B71C1C")
# Worst-case: same course + same joining year + same branch.
_FILL_WORST_CASE = PatternFill("solid", fgColor="E57373")  # darker red
_FONT_WORST_CASE = Font(bold=True, color="7F0000")
_FILL_UNUSED = PatternFill("solid", fgColor="BDBDBD")


def _classify_bench_highlight(
    ca: Optional[str],
    cb: Optional[str],
    ma: Optional[RollMeta],
    mb: Optional[RollMeta],
) -> Literal["none", "same_course", "worst"]:
    """Uses actual bench pairing (course_grid/meta_grid), not display order."""
    if not (ca and cb and ca == cb):
        return "none"
    if (
        ma is not None
        and mb is not None
        and ma.joining_year == mb.joining_year
        and ma.branch_code == mb.branch_code
    ):
        return "worst"
    return "same_course"


def _roll_branch(roll: Optional[str]) -> Optional[str]:
    if not roll:
        return None
    try:
        return parse_roll_meta(roll).branch_code
    except Exception:
        return None


def _display_serial_ok(
    roll: Optional[str],
    prev_roll: Optional[str],
) -> bool:
    """True if roll's serial is >= previous roll in the same cohort on this column side."""
    if not roll or not prev_roll:
        return True
    try:
        cur = parse_roll_meta(roll)
        prev = parse_roll_meta(prev_roll)
    except Exception:
        return True
    if (cur.joining_year, cur.branch_code.lower()) != (
        prev.joining_year,
        prev.branch_code.lower(),
    ):
        return True
    return cur.serial >= prev.serial


def _choose_display_order(
    *,
    prev_left_branch: Optional[str],
    prev_right_branch: Optional[str],
    prev_left_roll: Optional[str],
    prev_right_roll: Optional[str],
    a: Optional[str],
    b: Optional[str],
) -> tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """
    Choose whether to swap (a,b) for display to keep branch flow continuous
    within a *single COLx* down the rows, without breaking per-cohort serial
    order on either displayed column vs the previous row.
    """
    if not a or not b:
        left = a
        right = b
        return left, right, _roll_branch(left), _roll_branch(right)

    a_branch = _roll_branch(a)
    b_branch = _roll_branch(b)

    def score(left_branch: Optional[str], right_branch: Optional[str]) -> int:
        s = 0
        if prev_left_branch is not None and left_branch == prev_left_branch:
            s += 2
        if prev_right_branch is not None and right_branch == prev_right_branch:
            s += 2
        if left_branch is not None and left_branch == right_branch:
            s += 1
        return s

    score_keep = score(a_branch, b_branch)
    score_swap = score(b_branch, a_branch)

    swap_ok = _display_serial_ok(b, prev_left_roll) and _display_serial_ok(a, prev_right_roll)
    if score_swap > score_keep and swap_ok:
        return b, a, b_branch, a_branch
    return a, b, a_branch, b_branch


def _set_col_widths(ws: Worksheet, start_col: int, seat_cols: int) -> None:
    # Provide enough width for roll numbers, and narrow marker columns.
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
    # Apply border to all cells in the merged range
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            ws.cell(row=r, column=c).border = _BORDER_THIN


def _used_rows_per_column(room: RoomAllocation) -> List[int]:
    """Rows per column that receive students in column-major fill (rest are unused capacity)."""
    rows, cols = room.rows, room.cols
    bench_limit = (min(room.capacity, rows * cols * 2) + 1) // 2
    positions = _room_fill_positions(rows, cols, bench_limit)
    used = [0] * cols
    for r, c in positions:
        used[c] = max(used[c], r + 1)
    return used


def _border_range(ws: Worksheet, r1: int, c1: int, r2: int, c2: int, fill_grey: bool = False) -> None:
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            cell = ws.cell(row=r, column=c)
            cell.border = _BORDER_THIN
            cell.alignment = _CENTER
            if fill_grey:
                cell.fill = _FILL_LEFT


def _render_board_facing(ws: Worksheet, room: RoomAllocation, ctx: SheetContext) -> None:
    rows, cols = room.rows, room.cols
    seat_cols = cols * 2

    # Layout anchors (chosen to resemble the screenshot)
    grid_top = 5
    grid_left = 3  # column C
    data_top = grid_top + 1
    data_bottom = data_top + rows - 1
    grid_right = grid_left + seat_cols - 1

    _set_col_widths(ws, grid_left, seat_cols)

    # Header: Room box (left)
    ws.cell(row=2, column=grid_left - 1, value="Room").alignment = Alignment(horizontal="right", vertical="center")
    _merge_box(ws, 2, grid_left, 2, grid_left + 1, ctx.room_number, bold=True)

    # Header: BOARD (center)
    board_left = grid_left + max(0, (seat_cols // 2) - 2)
    board_right = min(grid_right, board_left + 3)
    _merge_box(ws, 1, board_left, 2, board_right, "BOARD", bold=True)

    # Header: Date + session (right)
    ws.cell(row=1, column=grid_right + 2, value="Date").alignment = Alignment(horizontal="left", vertical="center")
    ws.cell(row=1, column=grid_right + 4, value=ctx.date).alignment = Alignment(horizontal="left", vertical="center")
    ws.cell(row=2, column=grid_right + 2, value="session").alignment = Alignment(horizontal="left", vertical="center")
    _merge_box(ws, 2, grid_right + 4, 2, grid_right + 5, ctx.slot, bold=True)

    # Side markers: WINDOW (left) and DOOR (right)
    _merge_box(ws, data_top, grid_left - 2, data_bottom, grid_left - 2, "WINDOW", bold=True)
    _merge_box(ws, data_top, grid_right + 2, data_bottom, grid_right + 2, "DOOR", bold=True)

    # Grid header COL1..COLn (merged across 2 seat columns each)
    for ci in range(cols):
        c_start = grid_left + ci * 2
        c_end = c_start + 1
        _merge_box(ws, grid_top, c_start, grid_top, c_end, f"COL{ci+1}", bold=True)

    # Apply base borders + default grey fill first (so later highlights can override).
    _border_range(ws, data_top, grid_left, data_bottom, grid_right, fill_grey=False)

    # Grid values: each bench has two adjacent seats
    worst_case_found = False
    same_course_bench_found = False
    used_rows = _used_rows_per_column(room)
    for c in range(cols):
        prev_left_branch: Optional[str] = None
        prev_right_branch: Optional[str] = None
        prev_left_roll: Optional[str] = None
        prev_right_roll: Optional[str] = None
        for r in range(rows):
            if r >= used_rows[c]:
                for col_off in (0, 1):
                    cell = ws.cell(row=data_top + r, column=grid_left + c * 2 + col_off, value="")
                    cell.alignment = _CENTER
                    cell.fill = _FILL_UNUSED
                continue
            seat_a, seat_b = room.grid[r][c]
            disp_a, disp_b, prev_left_branch, prev_right_branch = _choose_display_order(
                prev_left_branch=prev_left_branch,
                prev_right_branch=prev_right_branch,
                prev_left_roll=prev_left_roll,
                prev_right_roll=prev_right_roll,
                a=seat_a,
                b=seat_b,
            )
            prev_left_roll = disp_a
            prev_right_roll = disp_b
            cell_a = ws.cell(row=data_top + r, column=grid_left + c * 2, value=disp_a or "")
            cell_b = ws.cell(row=data_top + r, column=grid_left + c * 2 + 1, value=disp_b or "")
            cell_a.alignment = _CENTER
            cell_b.alignment = _CENTER
            cell_a.fill = _FILL_LEFT
            cell_b.fill = _FILL_RIGHT

            if room.course_grid is not None and room.meta_grid is not None:
                ca, cb = room.course_grid[r][c]
                ma, mb = room.meta_grid[r][c]
                kind = _classify_bench_highlight(ca, cb, ma, mb)
                if kind == "worst":
                    worst_case_found = True
                    cell_a.fill = _FILL_WORST_CASE
                    cell_b.fill = _FILL_WORST_CASE
                    cell_a.font = _FONT_WORST_CASE
                    cell_b.font = _FONT_WORST_CASE
                elif kind == "same_course":
                    same_course_bench_found = True
                    cell_a.fill = _FILL_SAME_COURSE
                    cell_b.fill = _FILL_SAME_COURSE
                    cell_a.font = _FONT_SAME_COURSE
                    cell_b.font = _FONT_SAME_COURSE

    if worst_case_found:
        _merge_box(
            ws,
            3,
            grid_left,
            3,
            grid_right,
            "WARNING: Dark red = worst-case (same year + same branch + same course). "
            "Light red = same course only.",
            bold=True,
        )
        ws.cell(row=3, column=grid_left).fill = _FILL_WORST_CASE
        ws.cell(row=3, column=grid_left).font = _FONT_WORST_CASE
    elif same_course_bench_found:
        _merge_box(
            ws,
            3,
            grid_left,
            3,
            grid_right,
            "NOTE: Light red = same course code on both seats (not worst-case).",
            bold=True,
        )
        ws.cell(row=3, column=grid_left).fill = _FILL_SAME_COURSE
        ws.cell(row=3, column=grid_left).font = _FONT_SAME_COURSE


def _render_window_facing(ws: Worksheet, room: RoomAllocation, ctx: SheetContext) -> None:
    """
    Window-facing layout: rotate markers 90° with BOARD on the right.

    Assumption (derived from rotation):
      - WINDOW moves to top
      - DOOR moves to bottom
      - BOARD moves to right side
    """
    rows, cols = room.rows, room.cols
    seat_cols = cols * 2

    grid_top = 5
    grid_left = 3
    data_top = grid_top + 1
    data_bottom = data_top + rows - 1
    grid_right = grid_left + seat_cols - 1

    _set_col_widths(ws, grid_left, seat_cols)

    # Header: Room box (left)
    ws.cell(row=2, column=grid_left - 1, value="Room").alignment = Alignment(horizontal="right", vertical="center")
    _merge_box(ws, 2, grid_left, 2, grid_left + 1, ctx.room_number, bold=True)

    # Header: Date + session (right)
    ws.cell(row=1, column=grid_right + 2, value="Date").alignment = Alignment(horizontal="left", vertical="center")
    ws.cell(row=1, column=grid_right + 4, value=ctx.date).alignment = Alignment(horizontal="left", vertical="center")
    ws.cell(row=2, column=grid_right + 2, value="session").alignment = Alignment(horizontal="left", vertical="center")
    _merge_box(ws, 2, grid_right + 4, 2, grid_right + 5, ctx.slot, bold=True)

    # Markers per rotation: WINDOW top, DOOR bottom, BOARD right
    _merge_box(ws, grid_top - 2, grid_left, grid_top - 2, grid_right, "WINDOW", bold=True)
    _merge_box(ws, data_bottom + 2, grid_left, data_bottom + 2, grid_right, "DOOR", bold=True)
    _merge_box(ws, data_top, grid_right + 2, data_bottom, grid_right + 2, "BOARD", bold=True)

    # Grid header COL1..COLn
    for ci in range(cols):
        c_start = grid_left + ci * 2
        c_end = c_start + 1
        _merge_box(ws, grid_top, c_start, grid_top, c_end, f"COL{ci+1}", bold=True)

    # Apply base borders + default grey fill first (so later highlights can override).
    _border_range(ws, data_top, grid_left, data_bottom, grid_right, fill_grey=False)

    worst_case_found = False
    same_course_bench_found = False
    used_rows = _used_rows_per_column(room)
    for c in range(cols):
        prev_left_branch: Optional[str] = None
        prev_right_branch: Optional[str] = None
        prev_left_roll: Optional[str] = None
        prev_right_roll: Optional[str] = None
        for r in range(rows):
            if r >= used_rows[c]:
                for col_off in (0, 1):
                    cell = ws.cell(row=data_top + r, column=grid_left + c * 2 + col_off, value="")
                    cell.alignment = _CENTER
                    cell.fill = _FILL_UNUSED
                continue
            seat_a, seat_b = room.grid[r][c]
            disp_a, disp_b, prev_left_branch, prev_right_branch = _choose_display_order(
                prev_left_branch=prev_left_branch,
                prev_right_branch=prev_right_branch,
                prev_left_roll=prev_left_roll,
                prev_right_roll=prev_right_roll,
                a=seat_a,
                b=seat_b,
            )
            prev_left_roll = disp_a
            prev_right_roll = disp_b
            cell_a = ws.cell(row=data_top + r, column=grid_left + c * 2, value=disp_a or "")
            cell_b = ws.cell(row=data_top + r, column=grid_left + c * 2 + 1, value=disp_b or "")
            cell_a.alignment = _CENTER
            cell_b.alignment = _CENTER
            cell_a.fill = _FILL_LEFT
            cell_b.fill = _FILL_RIGHT

            if room.course_grid is not None and room.meta_grid is not None:
                ca, cb = room.course_grid[r][c]
                ma, mb = room.meta_grid[r][c]
                kind = _classify_bench_highlight(ca, cb, ma, mb)
                if kind == "worst":
                    worst_case_found = True
                    cell_a.fill = _FILL_WORST_CASE
                    cell_b.fill = _FILL_WORST_CASE
                    cell_a.font = _FONT_WORST_CASE
                    cell_b.font = _FONT_WORST_CASE
                elif kind == "same_course":
                    same_course_bench_found = True
                    cell_a.fill = _FILL_SAME_COURSE
                    cell_b.fill = _FILL_SAME_COURSE
                    cell_a.font = _FONT_SAME_COURSE
                    cell_b.font = _FONT_SAME_COURSE

    if worst_case_found:
        _merge_box(
            ws,
            3,
            grid_left,
            3,
            grid_right,
            "WARNING: Dark red = worst-case (same year + same branch + same course). "
            "Light red = same course only.",
            bold=True,
        )
        ws.cell(row=3, column=grid_left).fill = _FILL_WORST_CASE
        ws.cell(row=3, column=grid_left).font = _FONT_WORST_CASE
    elif same_course_bench_found:
        _merge_box(
            ws,
            3,
            grid_left,
            3,
            grid_right,
            "NOTE: Light red = same course code on both seats (not worst-case).",
            bold=True,
        )
        ws.cell(row=3, column=grid_left).fill = _FILL_SAME_COURSE
        ws.cell(row=3, column=grid_left).font = _FONT_SAME_COURSE


def render_room_sheet(ws: Worksheet, room: RoomAllocation, *, date: str, slot: Literal["FN", "AN"]) -> None:
    # Orientation rule from your SRS: 4x6 => board-facing; 3x8 => window-facing.
    # Otherwise, infer board-facing by default.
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


def _excel_room_sort_key(room_number: str) -> int:
    digits = "".join(ch for ch in str(room_number) if ch.isdigit())
    return int(digits) if digits else 0


def _room_has_assigned_seat(room: RoomAllocation) -> bool:
    for row in room.grid:
        for a, b in row:
            if a or b:
                return True
    return False


def build_workbook_for_date_slot(
    *,
    date: str,
    slot: Literal["FN", "AN"],
    rooms: Iterable[RoomAllocation],
) -> Workbook:
    wb = Workbook()
    # remove default sheet
    default = wb.active
    wb.remove(default)

    # Physical fill order (first room opened → last). Matches rotated campus allocation
    # so the first tab is not always the lowest room number (e.g. C303/C304).
    room_list: List[RoomAllocation] = [r for r in rooms if _room_has_assigned_seat(r)]

    for room in room_list:
        ws = wb.create_sheet(title=room.room_number)
        render_room_sheet(ws, room, date=date, slot=slot)

    return wb

