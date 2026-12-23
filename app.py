"""University Virtual Booking System - Streamlit frontend (simulation)."""
from datetime import date

import streamlit as st

from booking import (
    FACILITIES,
    VirtualBookingSystem,
    booking_error_message,
    check_in,
    check_in_message,
    format_receipt_html,
    receipt_codes,
    verify_receipt,
)

st.set_page_config(page_title="University Booking", page_icon="🏟️")
st.markdown("""<style>
.stApp{background:#FFF6E9}
h1{font-family:monospace}
div[data-testid="stVerticalBlock"]{gap:.6rem}
.receipt{background:#fff;border:3px solid #111;box-shadow:6px 6px 0 #111;padding:16px;font-family:monospace}
</style>""", unsafe_allow_html=True)

if "sys" not in st.session_state:
    st.session_state.sys = VirtualBookingSystem()
    st.session_state.receipt = None
if "checked" not in st.session_state:
    st.session_state.checked = set()
if "claimed" not in st.session_state:
    st.session_state.claimed = set()
if "daily_points" not in st.session_state:
    st.session_state.daily_points = {}

st.title("🏟️ University 訂場系統")
st.caption("模擬系統 · 唔係真正嘅大學訂場系統")
st.caption("MoveMate / sport-app：https://github.com/luisqaqa/sport-app")

with st.form("book"):
    user_id = st.text_input("User ID")
    user_name = st.text_input("User Name")
    facility = st.selectbox("Facility Name", FACILITIES)
    hours = st.slider("Hours", 1, 4, 1)
    go = st.form_submit_button("訂場 Book →")

if go:
    if not user_id.strip() or not user_name.strip():
        st.error("請入 User ID 同姓名")
    else:
        try:
            r = st.session_state.sys.book(
                user_id.strip(), user_name.strip(), facility, hours
            )
        except ValueError as exc:
            st.error(booking_error_message(exc))
        else:
            st.session_state.receipt = r
            st.success(f"訂場成功！已預約 {facility}（{hours} 小時）🎉")

r = st.session_state.receipt
if r:
    st.markdown(format_receipt_html(r), unsafe_allow_html=True)
    try:
        codes = receipt_codes(r)  # barcode + QR, same booking ID
    except ValueError:
        st.error("收據條碼有問題，暫時顯示唔到。")
        codes = None
    if codes:
        col1, col2 = st.columns(2)
        with col1:
            st.markdown(codes["barcode_svg"], unsafe_allow_html=True)
            st.caption(f"Barcode: {codes['booking_id']}")
        with col2:
            st.markdown(codes["qr_svg"], unsafe_allow_html=True)
            st.caption(f"QR: {codes['booking_id']}")
    ok = verify_receipt(r, st.session_state.sys.public_key)
    st.write("✅ 簽名核實通過" if ok else "❌ 簽名未能核實")
    st.subheader("Check-in 打卡攞分")
    st.caption(f"只限訂場本人打卡：{r['user_name']}（{r['user_id']}）")
    if st.button("Booker check-in"):
        if not ok:
            st.write("簽名未能核實，未能打卡 · MM Points: 0.0")
        else:
            uid = str(r.get("user_id", "")).strip().lower()
            daily_key = (uid, date.today().isoformat())
            daily_total = st.session_state.daily_points.get(daily_key, 0.0)
            pts, msg = check_in(
                r,
                r["user_id"],
                st.session_state.checked,
                claimed_ids=st.session_state.claimed,
                daily_total=daily_total,
            )
            if msg.startswith("checked in"):
                st.session_state.daily_points[daily_key] = daily_total + pts
            st.write(f"{check_in_message(msg)} · MM Points: {pts}")
