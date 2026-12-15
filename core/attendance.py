"""وحدة بناء كشف حضور/انصراف العاملين بصيغة Excel."""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


TEMPLATE_START_DAY = 26  # ??? ???? ?? ?????? (????? ????)

HEADER_FILL = PatternFill("solid", fgColor="00E2E8F0")
EVENING_FILL = PatternFill("solid", fgColor="00CBD5E1")
THIN = Side(style="thin", color="000000")
MEDIUM = Side(style="medium", color="000000")
DOUBLE = Side(style="double", color="000000")

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
RIGHT = Alignment(horizontal="right", vertical="center")
LEFT = Alignment(horizontal="left", vertical="center")
NAME_ALIGN = Alignment(horizontal="right", vertical="center")

TITLE_FONT = Font(name="Arial", size=18, bold=True)
LABEL_FONT = Font(name="Arial", size=11, bold=True)
HEADER_FONT = Font(name="Arial", size=10, bold=True)
CELL_FONT = Font(name="Arial", size=10, bold=False)
CELL_BOLD = Font(name="Arial", size=10, bold=True)
SMALL_BOLD = Font(name="Arial", size=9, bold=True)
NOTE_FONT = Font(name="Arial", size=10, bold=True)

DAY_COLS = list(range(4, 34))  # D..AG = 30 ????
LAST_COL = 33  # AG


def _border(left=THIN, right=THIN, top=THIN, bottom=THIN):
    return Border(left=left, right=right, top=top, bottom=bottom)


def _set(ws, row, col, value=None, font=None, fill=None, alignment=None, border=None):
    cell = ws.cell(row=row, column=col, value=value)
    if font:
        cell.font = font
    if fill:
        cell.fill = fill
    if alignment:
        cell.alignment = alignment
    if border:
        cell.border = border
    return cell


def _day_headers(start_day: int = TEMPLATE_START_DAY, count: int = 30) -> list[int]:
    days = []
    d = int(start_day)
    for _ in range(count):
        days.append(d)
        d = d + 1
        if d > 30:
            d = 1
    return days


@dataclass
class Worker:
    name: str = ""
    fingerprint: str = ""
    shift: str = "صباحية"  # صباحية / مسائية


@dataclass
class AttendanceData:
    hotel_name: str = ""
    department: str = ""
    month_label: str = ""
    hijri_year: str = "14"
    start_day: int = TEMPLATE_START_DAY
    workers: list[Worker] = field(default_factory=list)


def default_workers() -> list[Worker]:
    # ???????? ????????? ?? ??????
    return [
        Worker("حارس سوسانتو", "889", "صباحية"),
        Worker("وليد ابراهيم", "1778", "صباحية"),
        Worker("عبد الباسط أبو الهاشم", "1746", "صباحية"),
        Worker("محمد عبد الرزاق", "4334", "صباحية"),
        Worker("سوباندي نواي", "3455", "صباحية"),
        Worker("محمد عبد العزيز", "3312", "صباحية"),
        Worker("احمد فهمي احمد", "1704", "صباحية"),
        Worker("عادل الجايفي", "60", "صباحية"),
        Worker("محمد سوهيل", "5229", "صباحية"),
        Worker("عز الدين", "7049", "صباحية"),
        Worker("فتح الراسي", "6733", "صباحية"),
        Worker("محمد اوجيل", "6710", "صباحية"),
        Worker("روكو نور زمان", "3157", "صباحية"),
        Worker("محمد منان", "6653", "صباحية"),
        Worker("هيثم عصام", "958", "صباحية"),
        Worker("توسين اساري", "6426", "مسائية"),
        Worker("حافظ فاويد", "6664", "مسائية"),
        Worker("ايكي كوساندي", "6730", "مسائية"),
        Worker("هوليك اشتامين", "6875", "مسائية"),
        Worker("ريان احمد", "6876", "مسائية"),
        Worker("يوديستيرا اغوس", "6877", "مسائية"),
        Worker("جاجانغ وحي الدين", "6878", "مسائية"),
        Worker("حسام الدين عادل", "7050", "مسائية"),
    ]


def build_attendance_workbook(data: AttendanceData) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "كشف الحضور والانصراف"
    ws.sheet_view.rightToLeft = True
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 1
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_margins.left = 0.3
    ws.page_margins.right = 0.3
    ws.page_margins.top = 0.5
    ws.page_margins.bottom = 0.3
    ws.page_margins.header = 0.2
    ws.page_margins.footer = 0.2

    # ????? ???????
    ws.column_dimensions["A"].width = 4.5
    ws.column_dimensions["B"].width = 28.0
    ws.column_dimensions["C"].width = 10.0
    for col in DAY_COLS:
        ws.column_dimensions[get_column_letter(col)].width = 3.6

    # ??? 1: ???????
    ws.row_dimensions[1].height = 30
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=11)   # A1:K1
    ws.merge_cells(start_row=1, start_column=12, end_row=1, end_column=16)  # L1:P1
    ws.merge_cells(start_row=1, start_column=18, end_row=1, end_column=23)  # R1:W1
    ws.merge_cells(start_row=1, start_column=24, end_row=1, end_column=33)  # X1:AG1
    _set(ws, 1, 1, "مجموعة فنادق الضيافة", font=TITLE_FONT, alignment=RIGHT)
    _set(ws, 1, 12, "كشف حضور / غياب", font=TITLE_FONT, alignment=CENTER)
    _set(ws, 1, 24, "", font=TITLE_FONT, alignment=LEFT)

    # ??? 2: ?????? / ?????? / ?????
    ws.row_dimensions[2].height = 24
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=10)   # A2:J2
    ws.merge_cells(start_row=2, start_column=11, end_row=2, end_column=23)  # K2:W2
    ws.merge_cells(start_row=2, start_column=24, end_row=2, end_column=33)  # X2:AG2
    hotel = f"اسم الفندق / {data.hotel_name}" if data.hotel_name else "اسم الفندق / ............................................ .HOTEL"
    dept = f"الإدارة / القسم / {data.department}" if data.department else "الإدارة / القسم / ............................................ .Department"
    month = data.month_label or "......................"
    year = data.hijri_year or "14"
    month_text = f"شهر / {month}  {year}هـ        Month {month}"
    _set(ws, 2, 1, hotel, font=LABEL_FONT, alignment=RIGHT)
    _set(ws, 2, 11, dept, font=LABEL_FONT, alignment=CENTER)
    _set(ws, 2, 24, month_text, font=LABEL_FONT, alignment=LEFT)

    # ??? 3: ????? ???????
    ws.row_dimensions[3].height = 26
    headers = ["م", "اسم الموظف / العامل", "ر. البصمة"] + _day_headers(data.start_day, 30)
    for idx, value in enumerate(headers, start=1):
        cell = _set(ws, 3, idx, value, font=HEADER_FONT, fill=HEADER_FILL, alignment=CENTER,
                    border=_border(left=THIN, right=THIN, top=MEDIUM, bottom=DOUBLE))
        if idx in (1, 2, 3):
            cell.alignment = CENTER

    # ?????? ????????
    morning = [w for w in data.workers if (w.shift or "صباحية").strip() != "مسائية"]
    evening = [w for w in data.workers if (w.shift or "").strip() == "مسائية"]
    # ??? ?? ???? ?????? ?????? ????
    if not morning and not evening:
        morning = [w for w in data.workers]

    current_row = 4
    serial = 1

    def write_worker_row(row_num, serial_no, worker, gray=False):
        fill = EVENING_FILL if gray else PatternFill()
        # ??? ?????? ?????? ???? ???? ?????? ?? ????? ???????
        base_border = _border(left=THIN, right=THIN, top=THIN, bottom=THIN)
        _set(ws, row_num, 1, serial_no, font=CELL_BOLD, fill=fill, alignment=CENTER,
             border=_border(left=THIN, right=MEDIUM, top=THIN, bottom=THIN))
        _set(ws, row_num, 2, worker.name, font=CELL_FONT, fill=fill, alignment=NAME_ALIGN, border=base_border)
        _set(ws, row_num, 3, worker.fingerprint, font=CELL_FONT, fill=fill, alignment=CENTER, border=base_border)
        for col in DAY_COLS:
            _set(ws, row_num, col, None, font=CELL_FONT, fill=fill, alignment=CENTER, border=base_border)
        ws.row_dimensions[row_num].height = 20

    # ??????? ????????
    for w in morning:
        write_worker_row(current_row, serial, w, gray=False)
        current_row += 1
        serial += 1

    # ??? ????? ???????? ????????
    section_row = current_row
    ws.row_dimensions[section_row].height = 20
    # ????? ??? ?????
    for col in range(1, LAST_COL + 1):
        left = THIN if col != 1 else THIN
        right = MEDIUM if col == 1 else THIN
        _set(ws, section_row, col, None, font=HEADER_FONT, fill=EVENING_FILL, alignment=CENTER,
             border=_border(left=left, right=right, top=THIN, bottom=THIN))
    # ???? ?????? ?? ????? ????? ??? ??? B (??? ??????)
    ws.cell(section_row, 2, "الوردية المسائية")
    ws.cell(section_row, 2).alignment = CENTER
    # ???? ??? ????? ??? ?????? ???? ??? ???????
    ws.merge_cells(start_row=section_row, start_column=2, end_row=section_row, end_column=LAST_COL)
    # ??? ?????? ?????? ??? ????? (????? ????? ?????)
    ws.cell(section_row, 1).border = _border(left=THIN, right=MEDIUM, top=THIN, bottom=THIN)
    current_row += 1

    # ??????? ????????
    for w in evening:
        write_worker_row(current_row, serial, w, gray=False)
        current_row += 1
        serial += 1

    # ??? ???? ???? ???? ???? (??? ???????) ????? ?????? 24 ?? ??????
    min_total_row = 4 + 24  # 28 ??? ????? ???? ?????
    while current_row < min_total_row:
        write_worker_row(current_row, serial if current_row != section_row else "", Worker("", "", "صباحية"), gray=False)
        # ???? ?????
        ws.cell(current_row, 1, serial)
        current_row += 1
        serial += 1

    # ??? ???????
    note_row = current_row
    ws.row_dimensions[note_row].height = 20
    ws.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=LAST_COL)
    _set(ws, note_row, 1, "*الكشف للاستخدام بالتقويم الهجري - في حالة الاستخدام بالتقويم الميلادي يتم تغيير الأيام فقط", font=SMALL_BOLD, alignment=RIGHT)
    current_row += 1

    # ???????
    notes_row = current_row
    ws.row_dimensions[notes_row].height = 20
    ws.merge_cells(start_row=notes_row, start_column=1, end_row=notes_row, end_column=2)
    ws.merge_cells(start_row=notes_row, start_column=3, end_row=notes_row, end_column=LAST_COL)
    _set(ws, notes_row, 1, "ملاحظات :-", font=NOTE_FONT, alignment=RIGHT)
    _set(ws, notes_row, 3, "", font=NOTE_FONT, alignment=RIGHT)
    current_row += 1

    # ??? ????
    spacer_row = current_row
    ws.row_dimensions[spacer_row].height = 10
    ws.merge_cells(start_row=spacer_row, start_column=1, end_row=spacer_row, end_column=LAST_COL)
    current_row += 1

    # ????????
    sig_row = current_row
    ws.row_dimensions[sig_row].height = 24
    ws.merge_cells(start_row=sig_row, start_column=1, end_row=sig_row, end_column=9)    # A:I
    ws.merge_cells(start_row=sig_row, start_column=12, end_row=sig_row, end_column=22)  # L:V
    ws.merge_cells(start_row=sig_row, start_column=25, end_row=sig_row, end_column=33)  # Y:AG
    _set(ws, sig_row, 1, "مدير الإدارة", font=LABEL_FONT, alignment=CENTER)
    _set(ws, sig_row, 12, "المدير الليلي", font=LABEL_FONT, alignment=CENTER)
    current_row += 1

    date_row = current_row
    ws.row_dimensions[date_row].height = 24
    ws.merge_cells(start_row=date_row, start_column=1, end_row=date_row, end_column=9)
    ws.merge_cells(start_row=date_row, start_column=12, end_row=date_row, end_column=22)
    ws.merge_cells(start_row=date_row, start_column=25, end_row=date_row, end_column=33)
    date_text = f"التاريخ        /        /      {year}هـ"
    _set(ws, date_row, 1, date_text, font=LABEL_FONT, alignment=CENTER)
    _set(ws, date_row, 12, date_text, font=LABEL_FONT, alignment=CENTER)

    # ????? ??????
    ws.print_area = f"A1:{get_column_letter(LAST_COL)}{date_row}"
    ws.page_setup.printTitleRows = "1:3"

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
