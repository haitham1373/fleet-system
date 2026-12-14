"""فواتير المواقف الذكية: إضافة، تعديل، حذف، وعرض فواتير المواقف الذكية ومرفقاتها."""

from __future__ import annotations

from datetime import date, datetime

import pandas as pd
import streamlit as st

from core import auth, db, ui
from core.services import bus_id_from_label, bus_labels
from core.utils import (
    clean_multiline,
    money,
    parse_date,
    save_upload,
    to_float,
)

VAT_RATE = 0.15


def with_vat(value: object) -> float:
    return round(to_float(value) * (1 + VAT_RATE), 2)


def _normalize_bus_ids(bus_ids: list[str] | tuple[str, ...] | None) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for value in bus_ids or []:
        bus_id = str(value or "").strip()
        if not bus_id or bus_id.lower() == "none":
            continue
        if bus_id not in seen:
            seen.add(bus_id)
            normalized.append(bus_id)
    return normalized


def _invoice_bus_ids(invoice_id: int) -> list[str]:
    rows = db.fetch_all(
        "SELECT BusID FROM SmartParkingInvoiceBuses WHERE InvoiceID=? ORDER BY BusID",
        (invoice_id,),
    )
    return _normalize_bus_ids([str(row.get("BusID") or "") for row in rows])


def _set_invoice_buses(invoice_id: int, bus_ids: list[str]) -> None:
    clean_ids = _normalize_bus_ids(bus_ids)
    db.execute("DELETE FROM SmartParkingInvoiceBuses WHERE InvoiceID=?", (invoice_id,))
    for bus_id in clean_ids:
        db.execute(
            "INSERT OR IGNORE INTO SmartParkingInvoiceBuses (InvoiceID, BusID) VALUES (?, ?)",
            (invoice_id, bus_id),
        )
    legacy_bus_id = clean_ids[0] if len(clean_ids) == 1 else ("متعدد" if clean_ids else None)
    db.execute(
        "UPDATE SmartParkingInvoices SET BusID=? WHERE rowid=?",
        (legacy_bus_id, invoice_id),
    )

auth.require_login()
ui.page_header(
    "المواقف الذكية",
    "إدارة وفلترة فواتير المواقف الذكية، المحطات، والمستندات المرفقة",
    "🅿️",
)

buses = db.read_df(
    "SELECT BusID, VehicleType, Model FROM Buses ORDER BY BusID"
)

# جلب فواتير المواقف الذكية مع معرف الصف الفريد rowid باسم ID
invoices = db.read_df(
    """
    SELECT rowid AS ID, HotelName, StationName, BusID, InvoiceDate, Amount,
           AmountExclVAT, AmountInclVAT, VATApplied,
           InvoiceFile, Notes, CreatedAt, ParkingDate, Cost
      FROM SmartParkingInvoices
     ORDER BY rowid DESC
    """
)

bus_map = bus_labels()

today = date.today()

if not invoices.empty:
    invoices.columns = [str(col).strip() for col in invoices.columns]
    invoice_dates = pd.to_datetime(invoices["InvoiceDate"], errors="coerce")
    if "ParkingDate" in invoices.columns:
        invoice_dates = invoice_dates.fillna(
            pd.to_datetime(invoices["ParkingDate"], errors="coerce")
        )
    invoices["_date"] = invoice_dates
    invoices["_year"] = invoices["_date"].dt.year.fillna(0).astype(int)
    invoices["_month"] = invoices["_date"].dt.month.fillna(0).astype(int)

    base_amount = pd.to_numeric(invoices.get("Amount"), errors="coerce")
    if "Cost" in invoices.columns:
        base_amount = base_amount.fillna(pd.to_numeric(invoices["Cost"], errors="coerce"))
    base_amount = base_amount.fillna(0.0)
    invoices["_amount_excl"] = pd.to_numeric(invoices.get("AmountExclVAT"), errors="coerce").fillna(base_amount)
    invoices["_amount_incl"] = pd.to_numeric(invoices.get("AmountInclVAT"), errors="coerce")
    missing_incl = invoices["_amount_incl"].isna()
    invoices.loc[missing_incl, "_amount_incl"] = (invoices.loc[missing_incl, "_amount_excl"] * (1 + VAT_RATE)).round(2)
    invoices["_vat_applied"] = pd.to_numeric(invoices.get("VATApplied", 0), errors="coerce").fillna(0).astype(int)
    # الإجمالي المعتمد: شامل الضريبة إذا طُبقت، وإلا القيمة الأساسية.
    invoices["_amount"] = invoices["_amount_excl"]
    invoices.loc[invoices["_vat_applied"] == 1, "_amount"] = invoices.loc[invoices["_vat_applied"] == 1, "_amount_incl"]
    # توافق قديم (سجلات بلا أعمدة ضريبة): استخدم Amount كما هو.
    legacy_mask = invoices["AmountExclVAT"].isna() if "AmountExclVAT" in invoices.columns else pd.Series(True, index=invoices.index)
    if "AmountInclVAT" in invoices.columns:
        legacy_mask = legacy_mask & invoices["AmountInclVAT"].isna()
    invoices.loc[legacy_mask, "_amount"] = base_amount
    invoices.loc[legacy_mask, "_amount_excl"] = base_amount
    invoices.loc[legacy_mask, "_amount_incl"] = (base_amount * (1 + VAT_RATE)).round(2)

    # تحميل المركبات المرتبطة بكل فاتورة (دعم تعدد المركبات).
    links = db.read_df("SELECT InvoiceID, BusID FROM SmartParkingInvoiceBuses")
    bus_ids_by_invoice: dict[int, list[str]] = {}
    if not links.empty:
        links.columns = [str(col).strip() for col in links.columns]
        for inv_id, group in links.groupby("InvoiceID"):
            bus_ids_by_invoice[int(inv_id)] = _normalize_bus_ids(group["BusID"].astype(str).tolist())
    invoice_bus_lists: list[list[str]] = []
    for _, row in invoices.iterrows():
        inv_id = int(row["ID"])
        bus_ids = bus_ids_by_invoice.get(inv_id) or _normalize_bus_ids([str(row.get("BusID") or "")])
        invoice_bus_lists.append(bus_ids)
    invoices["_bus_ids"] = invoice_bus_lists

# الإحصائيات العلوية
metric_cols = st.columns(3)
total_inv_count = len(invoices)
total_inv_amount = float(invoices["_amount"].sum()) if not invoices.empty else 0.0

metric_cols[0].metric("إجمالي الفواتير", f"{total_inv_count:,}")
metric_cols[1].metric("إجمالي التكاليف", money(total_inv_amount))
metric_cols[2].metric("تاريخ اليوم", str(today))
st.write("")

# ---------------------------------------------------------------------------
# إضافة فاتورة موقف جديدة
# ---------------------------------------------------------------------------
with st.expander("➕ تسجيل فاتورة موقف جديدة"):
    h_list = [str(x) for x in db.fetch_column("SELECT HotelName FROM Hotels ORDER BY HotelName")]
    s_list = [str(x) for x in db.fetch_column("SELECT StationName FROM Stations ORDER BY StationName")]

    if not h_list:
        st.warning("⚠️ تنبيه: يرجى إضافة فنادق أولاً من صفحة الفنادق والعقود.")
    if not s_list:
        st.warning("⚠️ تنبيه: يرجى إضافة محطات أولاً من صفحة الفنادق والعقود.")

    with st.form("add_parking_invoice_form", clear_on_submit=True):
        first, second, third = st.columns(3)

        with first:
            hotel_name = st.selectbox("اسم الفندق *", h_list if h_list else ["— لا توجد فنادق —"])
            station_name = st.selectbox("اسم المحطة *", s_list if s_list else ["— لا توجد محطات —"])

        with second:
            invoice_date = st.date_input("تاريخ الفاتورة", value=today)
            amount_excl = st.number_input(
                "قيمة الفاتورة قبل الضريبة (ريال) *",
                min_value=0.0,
                value=500.0,
                step=50.0,
                format="%.2f",
                key="park_amount_excl",
            )
            apply_vat = st.checkbox(
                "تطبيق ضريبة القيمة المضافة 15%",
                value=False,
                key="park_apply_vat",
            )
            amount_incl = with_vat(amount_excl)
            st.caption(f"شامل الضريبة 15% (تلقائي): {money(amount_incl)}")

        with third:
            labels = bus_labels()
            selected_bus_labels = st.multiselect(
                "المركبات المرتبطة (يمكن اختيار أكثر من مركبة)",
                options=list(labels.values()),
                key="park_bus_ids",
            )
            invoice_file = st.file_uploader(
                "مستند الفاتورة (PDF أو صورة)",
                type=["pdf", "png", "jpg", "jpeg"],
            )

        notes = st.text_area("ملاحظات إضافية")

        submitted = st.form_submit_button(
            "حفظ الفاتورة",
            type="primary",
            width="stretch",
        )

    if submitted:
        if not h_list or not s_list:
            st.error("لا يمكن حفظ الفاتورة لعدم وجود فنادق أو محطات مسجلة.")
        else:
            target_bus_ids = _normalize_bus_ids([bus_id_from_label(label) for label in selected_bus_labels])
            amount_excl_value = round(float(amount_excl), 2)
            amount_incl_value = with_vat(amount_excl_value)
            stored_amount = amount_incl_value if apply_vat else amount_excl_value

            try:
                stored_file = (
                    save_upload("parking_invoices", f"park_{hotel_name}", invoice_file)
                    if invoice_file is not None
                    else ""
                )

                with db.get_conn() as connection:
                    cursor = connection.execute(
                        """
                        INSERT INTO SmartParkingInvoices (
                            HotelName, StationName, BusID, InvoiceDate, Amount,
                            AmountExclVAT, AmountInclVAT, VATApplied,
                            Cost, ParkingDate, InvoiceFile, Notes, CreatedAt
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            hotel_name,
                            station_name,
                            target_bus_ids[0] if len(target_bus_ids) == 1 else ("متعدد" if target_bus_ids else None),
                            str(invoice_date),
                            float(stored_amount),
                            amount_excl_value,
                            amount_incl_value,
                            int(apply_vat),
                            float(stored_amount),
                            str(invoice_date),
                            stored_file,
                            clean_multiline(notes),
                            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        ),
                    )
                    invoice_id = int(cursor.lastrowid)
                    for bus_id in target_bus_ids:
                        connection.execute(
                            "INSERT OR IGNORE INTO SmartParkingInvoiceBuses (InvoiceID, BusID) VALUES (?, ?)",
                            (invoice_id, bus_id),
                        )
                db.log_audit(
                    auth.current_username(),
                    "إضافة",
                    "المواقف الذكية",
                    hotel_name,
                    f"مركبات: {len(target_bus_ids) or 0} • "
                    f"{'شامل الضريبة 15%' if apply_vat else 'بدون ضريبة'} • "
                    f"قبل الضريبة {amount_excl_value:,.2f} • شامل الضريبة {amount_incl_value:,.2f}",
                )
                st.success("تم حفظ فاتورة الموقف بنجاح.")
                st.rerun()
            except Exception as error:
                st.error(f"تعذر حفظ الفاتورة: {error}")

# ---------------------------------------------------------------------------
# تصفية الفواتير
# ---------------------------------------------------------------------------
st.divider()
ui.section_title("تصفية فواتير المواقف المسجلة", "بحث دقيق حسب الفندق، المحطة، السنة، والشهر")

filter_col1, filter_col2, filter_col3 = st.columns(3)

with filter_col1:
    h_vals = invoices["HotelName"].dropna().unique().tolist() if not invoices.empty and "HotelName" in invoices else []
    hotel_options = ["-- الكل --", *sorted(h_vals)]
    selected_hotel_filter = st.selectbox(
        "تصفية حسب الفندق",
        hotel_options,
        key="park_hotel_filter",
    )

with filter_col2:
    s_vals = invoices["StationName"].dropna().unique().tolist() if not invoices.empty and "StationName" in invoices else []
    station_options = ["-- الكل --", *sorted(s_vals)]
    selected_station_filter = st.selectbox(
        "تصفية حسب المحطة",
        station_options,
        key="park_station_filter",
    )

with filter_col3:
    y_vals = sorted([str(y) for y in invoices["_year"].unique() if y > 0]) if not invoices.empty else []
    year_options = ["-- الكل --", *y_vals]
    selected_year_filter = st.selectbox(
        "تصفية حسب السنة",
        year_options,
        key="park_year_filter",
    )

filtered = invoices.copy() if not invoices.empty else invoices
if not filtered.empty:
    if selected_hotel_filter != "-- الكل --" and "HotelName" in filtered:
        filtered = filtered[filtered["HotelName"] == selected_hotel_filter]
    if selected_station_filter != "-- الكل --" and "StationName" in filtered:
        filtered = filtered[filtered["StationName"] == selected_station_filter]
    if selected_year_filter != "-- الكل --":
        filtered = filtered[filtered["_year"] == int(selected_year_filter)]

st.caption(f"عدد النتائج: {len(filtered):,} فاتورة")

# ---------------------------------------------------------------------------
# استعراض وإدارة فواتير المواقف ببطاقات تفاعلية وأزرار مباشرة
# ---------------------------------------------------------------------------
if filtered.empty:
    ui.empty_state("لا توجد فواتير مواقف مطابقة لخيارات التصفية.", "🅿️")
else:
    st.divider()
    ui.section_title("استعراض وإدارة فواتير المواقف", "كل فاتورة تضم أزرار التحكم ومستند الموقف الخاص بها مباشرة")

    for _, row in filtered.iterrows():
        invoice_id = int(row["ID"])
        hotel_n = str(row.get("HotelName", "—"))
        station_n = str(row.get("StationName", "—"))
        bus_ids = row.get("_bus_ids") or []
        if isinstance(bus_ids, list):
            bus_ids = _normalize_bus_ids(bus_ids)
        else:
            bus_ids = _normalize_bus_ids([str(bus_ids)])
        bus_val = "، ".join((bus_map.get(bus_id) or bus_id) for bus_id in bus_ids) if bus_ids else "بدون مركبة"
        inv_date = str(row.get("InvoiceDate", "—"))

        amount_excl_val = to_float(row.get("_amount_excl"), to_float(row.get("Amount"), 0.0))
        amount_incl_val = to_float(row.get("_amount_incl"), with_vat(amount_excl_val))
        vat_applied_val = to_float(row.get("_vat_applied"), 0.0) > 0
        amount_val = amount_incl_val if vat_applied_val else amount_excl_val

        notes_val = str(row.get("Notes", "لا توجد ملاحظات"))
        invoice_file = row.get("InvoiceFile", None)

        with st.container(border=True):
            cols = st.columns([2, 1.8, 1.7, 2, 1.3])
            with cols[0]:
                st.markdown(f"**الفندق:** {hotel_n}")
                st.caption(f"المحطة: {station_n}")
            with cols[1]:
                st.markdown(f"**التاريخ:** {inv_date}")
                st.caption(f"المركبات ({len(bus_ids)}): {bus_val}")
            with cols[2]:
                st.markdown(f"**قبل الضريبة:** {money(amount_excl_val)}")
                st.markdown(f"**شامل 15%:** {money(amount_incl_val)}")
                st.caption("الضريبة مطبقة" if vat_applied_val else "بدون ضريبة")
            with cols[3]:
                st.markdown(f"**ملاحظات:** {notes_val}")
            with cols[4]:
                btn_cols = st.columns(3)
                with btn_cols[0]:
                    if st.button("✏️", key=f"edit_park_{invoice_id}", help="تعديل الفاتورة"):
                        st.session_state[f"editing_park_id"] = invoice_id
                with btn_cols[1]:
                    if st.button("🗑️", key=f"del_park_{invoice_id}", help="حذف الفاتورة"):
                        st.session_state[f"deleting_park_id"] = invoice_id
                with btn_cols[2]:
                    if invoice_file:
                        ui.download_file_button(
                            invoice_file,
                            "📄",
                            key=f"dl_park_file_{invoice_id}",
                        )
                    else:
                        st.markdown("—")

        # واجهة التعديل السريع للفاتورة
        if st.session_state.get(f"editing_park_id") == invoice_id:
            with st.form(f"edit_park_form_{invoice_id}"):
                st.markdown(f"##### تعديل الفاتورة رقم #{invoice_id}")
                f1, f2, f3 = st.columns(3)
                with f1:
                    e_hotel = st.selectbox("اسم الفندق", h_list if h_list else [hotel_n], index=h_list.index(hotel_n) if hotel_n in h_list else 0, key=f"e_park_hotel_{invoice_id}")
                    e_station = st.selectbox("اسم المحطة", s_list if s_list else [station_n], index=s_list.index(station_n) if station_n in s_list else 0, key=f"e_park_station_{invoice_id}")
                    label_options = list(bus_labels().values())
                    label_by_id = bus_labels()
                    # ضمان ظهور المركبات القديمة حتى لو لم تعد موجودة بالقائمة.
                    for bid in bus_ids:
                        if bid not in label_by_id:
                            label_options.append(bid)
                            label_by_id[bid] = bid
                    default_bus_labels = [label_by_id.get(bid, bid) for bid in bus_ids]
                    e_bus_labels = st.multiselect(
                        "المركبات المرتبطة",
                        options=label_options,
                        default=[v for v in default_bus_labels if v in label_options],
                        key=f"e_park_buses_{invoice_id}",
                    )
                with f2:
                    e_date = st.date_input("تاريخ الفاتورة", value=parse_date(inv_date) or today, key=f"e_park_date_{invoice_id}")
                    e_amount_excl = st.number_input("قيمة الفاتورة قبل الضريبة (ريال)", min_value=0.0, value=float(amount_excl_val), step=50.0, format="%.2f", key=f"e_park_amt_{invoice_id}")
                    e_apply_vat = st.checkbox("تطبيق ضريبة القيمة المضافة 15%", value=vat_applied_val, key=f"e_park_vat_{invoice_id}")
                    e_amount_incl = with_vat(e_amount_excl)
                    st.caption(f"شامل الضريبة 15% (تلقائي): {money(e_amount_incl)}")
                with f3:
                    e_file = st.file_uploader("استبدال مستند الفاتورة", type=["pdf", "png", "jpg", "jpeg"], key=f"e_park_file_{invoice_id}")
                    e_notes = st.text_area("ملاحظات", value=notes_val, key=f"e_park_notes_{invoice_id}")

                sub1, sub2 = st.columns(2)
                with sub1:
                    if st.form_submit_button("حفظ التعديلات", type="primary", width="stretch"):
                        try:
                            final_file = invoice_file
                            if e_file is not None:
                                final_file = save_upload("parking_invoices", f"park_{e_hotel}", e_file)

                            e_bus_ids = _normalize_bus_ids([bus_id_from_label(label) for label in e_bus_labels])
                            e_amount_excl_value = round(float(e_amount_excl), 2)
                            e_amount_incl_value = with_vat(e_amount_excl_value)
                            e_stored_amount = e_amount_incl_value if e_apply_vat else e_amount_excl_value
                            legacy_bus = e_bus_ids[0] if len(e_bus_ids) == 1 else ("متعدد" if e_bus_ids else None)

                            with db.get_conn() as connection:
                                connection.execute(
                                    """
                                    UPDATE SmartParkingInvoices
                                       SET HotelName = ?, 
                                           StationName = ?, 
                                           BusID = ?,
                                           InvoiceDate = ?, 
                                           ParkingDate = ?,
                                           Amount = ?,
                                           AmountExclVAT = ?,
                                           AmountInclVAT = ?,
                                           VATApplied = ?,
                                           Cost = ?,
                                           InvoiceFile = ?, 
                                           Notes = ?
                                     WHERE rowid = ?
                                    """,
                                    (
                                        e_hotel.strip(),
                                        e_station.strip(),
                                        legacy_bus,
                                        str(e_date),
                                        str(e_date),
                                        float(e_stored_amount),
                                        e_amount_excl_value,
                                        e_amount_incl_value,
                                        int(e_apply_vat),
                                        float(e_stored_amount),
                                        str(final_file or ""),
                                        clean_multiline(e_notes),
                                        invoice_id,
                                    ),
                                )
                                connection.execute("DELETE FROM SmartParkingInvoiceBuses WHERE InvoiceID=?", (invoice_id,))
                                for bus_id in e_bus_ids:
                                    connection.execute(
                                        "INSERT OR IGNORE INTO SmartParkingInvoiceBuses (InvoiceID, BusID) VALUES (?, ?)",
                                        (invoice_id, bus_id),
                                    )
                            db.log_audit(
                                auth.current_username(),
                                "تعديل",
                                "المواقف الذكية",
                                invoice_id,
                                f"تحديث فاتورة فندق {e_hotel} • مركبات: {len(e_bus_ids)} • "
                                f"{'شامل الضريبة 15%' if e_apply_vat else 'بدون ضريبة'} • "
                                f"شامل الضريبة {e_amount_incl_value:,.2f}",
                            )
                            st.session_state.pop(f"editing_park_id", None)
                            st.success("تم تحديث الفاتورة بنجاح.")
                            st.rerun()
                        except Exception as err:
                            st.error(f"خطأ: {err}")
                with sub2:
                    if st.form_submit_button("إلغاء", width="stretch"):
                        st.session_state.pop(f"editing_park_id", None)
                        st.rerun()

        # واجهة تأكيد الحذف
        if st.session_state.get(f"deleting_park_id") == invoice_id:
            with st.container(border=True):
                st.warning(f"هل أنت متأكد من رغبتك في حذف فاتورة فندق ({hotel_n}) نهائياً؟")
                d_c1, d_c2 = st.columns(2)
                with d_c1:
                    if st.button("نعم، احذف نهائياً", key=f"conf_del_park_{invoice_id}", type="primary"):
                        with db.get_conn() as connection:
                            connection.execute("DELETE FROM SmartParkingInvoiceBuses WHERE InvoiceID=?", (invoice_id,))
                            connection.execute("DELETE FROM SmartParkingInvoices WHERE rowid = ?", (invoice_id,))
                        db.log_audit(auth.current_username(), "حذف", "المواقف الذكية", invoice_id, f"فاتورة فندق {hotel_n}")
                        st.session_state.pop(f"deleting_park_id", None)
                        st.success("تم حذف الفاتورة بنجاح.")
                        st.rerun()
                with d_c2:
                    if st.button("تراجع", key=f"canc_del_park_{invoice_id}"):
                        st.session_state.pop(f"deleting_park_id", None)
                        st.rerun()