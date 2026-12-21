"""University Virtual Booking System - Streamlit frontend (simulation)."""
import streamlit as st
from booking import VirtualBookingSystem, FACILITIES, verify_receipt, check_in, receipt_codes

st.set_page_config(page_title="University Booking", page_icon="🏟️")
st.markdown("""<style>
.stApp{background:#FFF6E9}
h1{font-family:monospace}
div[data-testid="stVerticalBlock"]{gap:.6rem}
.receipt{background:#fff;border:3px solid #111;box-shadow:6px 6px 0 #111;padding:16px;font-family:monospace}
</style>""", unsafe_allow_html=True)

if "sys" not in st.session_state:
    st.session_state.sys = VirtualBookingSystem()
    st.session_state.checked = set()
    st.session_state.receipt = None

st.title("🏟️ University 訂場系統")
st.caption("模擬系統 Simulation — not the real University booking system")
st.caption("MoveMate / sport-app: https://github.com/luisqaqa/sport-app")

with st.form("book"):
    user_id = st.text_input("User ID")
    user_name = st.text_input("User Name")
    facility = st.selectbox("Facility Name", FACILITIES)
    hours = st.slider("Hours", 1, 4, 1)
    go = st.form_submit_button("訂場 Book →")

if go:
    if not user_id.strip() or not user_name.strip():
        st.error("請填 User ID 同姓名")
    else:
        r = st.session_state.sys.book(user_id.strip(), user_name.strip(), facility, hours)
        st.session_state.receipt = r
        st.success("訂場成功！")

r = st.session_state.receipt
if r:
    st.markdown(f"""<div class="receipt">
    <b>Booking ID:</b> {r['booking_id']}<br>
    <b>User:</b> {r['user_name']} ({r['user_id']})<br>
    <b>Title:</b> {r['title']}<br>
    <b>Facility:</b> {r['facility']}<br>
    <b>Time:</b> {r['start'][:16]} → {r['end'][11:16]}<br>
    <b>Fee:</b> ${r['fee']} Paid by {r['paid_by']}<br>
    <b>Signature:</b> {r['signature'][:32]}…
    </div>""", unsafe_allow_html=True)
    codes = receipt_codes(r)  # barcode + QR, same booking ID
    col1, col2 = st.columns(2)
    with col1:
        st.markdown(codes["barcode_svg"], unsafe_allow_html=True)
        st.caption(f"Barcode: {codes['booking_id']}")
    with col2:
        st.markdown(codes["qr_svg"], unsafe_allow_html=True)
        st.caption(f"QR: {codes['booking_id']}")
    ok = verify_receipt(r, st.session_state.sys.public_key)
    st.write("✅ 簽名驗證通過" if ok else "❌ 簽名無效")
    st.subheader("Check-in 打卡攞分")
    st.caption(f"Booker only: {r['user_name']} ({r['user_id']})")
    if st.button("Booker check-in"):
        pts, msg = check_in(r, r["user_id"], st.session_state.checked)
        st.write(f"{msg} — MM Points: {pts}")
