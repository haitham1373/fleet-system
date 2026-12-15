"""صفحة كشف الحضور والانصراف: تجهيز ملف Excel جاهز للطباعة للعاملين."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from core import auth, ui
from core.attendance import AttendanceData, Worker, build_attendance_workbook, default_workers
from core.utils import clean_text

auth.require_login()
ui.page_header(
    "كشف الحضور والانصراف",
    "تجهيز كشف حضور وغياب العاملين بصيغة Excel جاهزة للطباعة",
    "🗓️",
)

st.caption(
    "اختر بيانات الفندق والفترة، ثم عدّل أسماء العاملين والورديات، وبعدها حمّل ملف Excel."
)


# ---------------------------------------------------------------------------
# ???????? ??????????
# ---------------------------------------------------------------------------
def _default_df() -> pd.DataFrame:
    return pd.DataFrame(
        [{"الاسم": w.name, "رقم البصمة": w.fingerprint, "الوردية": w.shift} for w in default_workers()]
    )


if "attendance_workers" not in st.session_state:
    st.session_state["attendance_workers"] = _default_df()


# ---------------------------------------------------------------------------
# ?????? ??????
# ---------------------------------------------------------------------------
with st.container(border=True):
    st.markdown("##### بيانات الكشف")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        hotel_name = st.text_input("اسم الفندق", key="att_hotel", placeholder="مثال: فندق أمجاد الضيافة")
    with c2:
        department = st.text_input("الإدارة / القسم", key="att_dept", placeholder="مثال: التشغيل")
    with c3:
        month_label = st.text_input("الشهر", key="att_month", placeholder="مثال: رمضان / شعبان")
    with c4:
        hijri_year = st.text_input("السنة (هـ)", key="att_year", value="14")

    c5, c6 = st.columns([1, 2])
    with c5:
        start_day = st.number_input("بداية الشهر (اليوم)", min_value=1, max_value=30, value=26, step=1,
                                    help="رقم اليوم الذي يبدأ به الكشف (كما في الخانة الأولى).")
    with c6:
        st.info("يمكنك تعديل العاملين بالجدول أدناه: إضافة صف، حذف صف، أو تغيير الوردية (صباحية/مسائية). الكشف مُجهز لـ 30 يومًا مثل النموذج.")


st.markdown("##### العاملون")
col_a, col_b = st.columns([1, 1])
with col_a:
    if st.button("↩️ استرجاع القائمة الافتراضية", width="stretch"):
        st.session_state["attendance_workers"] = _default_df()
        st.session_state.pop("att_editor", None)
        st.rerun()
with col_b:
    if st.button("🧹 مسح القائمة", width="stretch"):
        st.session_state["attendance_workers"] = pd.DataFrame(
            [{"الاسم": "", "رقم البصمة": "", "الوردية": "صباحية"}]
        )
        st.session_state.pop("att_editor", None)
        st.rerun()

workers_df = st.data_editor(
    st.session_state.get("attendance_workers", _default_df()),
    key="att_editor",
    num_rows="dynamic",
    width="stretch",
    hide_index=True,
    column_config={
        "الاسم": st.column_config.TextColumn("اسم الموظف / العامل", required=True, width="large"),
        "رقم البصمة": st.column_config.TextColumn("رقم البصمة", width="medium"),
        "الوردية": st.column_config.SelectboxColumn(
            "الوردية",
            options=["صباحية", "مسائية"],
            required=True,
            default="صباحية",
            width="small",
        ),
    },
)

# ???? ?????? ?? session_state ???? ?????? ???????
st.session_state["attendance_workers"] = workers_df.copy()


# ---------------------------------------------------------------------------
# ????? ????????
# ---------------------------------------------------------------------------
st.divider()

def _collect_workers(df: pd.DataFrame) -> list[Worker]:
    workers: list[Worker] = []
    if df is None or df.empty:
        return workers
    for _, row in df.iterrows():
        name = clean_text(str(row.get("الاسم") or ""), 120)
        fp = clean_text(str(row.get("رقم البصمة") or ""), 60)
        shift = str(row.get("الوردية") or "صباحية").strip()
        if shift not in ("صباحية", "مسائية"):
            shift = "صباحية"
        # ??? ?????? ???? ??????? (???? ?? ??? ??? ??? ????/????)
        if not name and not fp:
            continue
        workers.append(Worker(name=name, fingerprint=fp, shift=shift))
    return workers


workers = _collect_workers(workers_df)
morning_n = sum(1 for w in workers if w.shift == "صباحية")
evening_n = sum(1 for w in workers if w.shift == "مسائية")

m1, m2, m3 = st.columns(3)
m1.metric("إجمالي العاملين", len(workers))
m2.metric("الوردية الصباحية", morning_n)
m3.metric("الوردية المسائية", evening_n)

if not workers:
    st.warning("أضف عاملًا واحدًا على الأقل قبل تجهيز الكشف.")
    st.stop()

data = AttendanceData(
    hotel_name=clean_text(hotel_name, 120),
    department=clean_text(department, 120),
    month_label=clean_text(month_label, 60),
    hijri_year=clean_text(hijri_year, 10) or "14",
    start_day=int(start_day),
    workers=workers,
)

try:
    xlsx_bytes = build_attendance_workbook(data)
except Exception as exc:
    st.error(f"تعذر تجهيز ملف Excel: {exc}")
    st.stop()

safe_hotel = "".join(ch for ch in (data.hotel_name or "attendance") if ch.isalnum() or ch in (" ", "_", "-")).strip() or "attendance"
file_name = f"attendance_{safe_hotel}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"

st.download_button(
    "⬇️ تحميل كشف الحضور والانصراف (Excel)",
    data=xlsx_bytes,
    file_name=file_name,
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    type="primary",
    width="stretch",
)

st.caption("الملف جاهز للطباعة (A4 أفقي) وبنفس تنسيق الكشف.")
