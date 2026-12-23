from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor

import pytest

from booking import (
    FACILITIES,
    VirtualBookingSystem,
    barcode_svg,
    booking_error_message,
    check_in,
    check_in_message,
    code128c_values,
    format_receipt_html,
    intervals_overlap,
    mm_points,
    receipt_codes,
    verify_receipt,
)


def _book(system, facility="Badminton Court 1", hours=1, start=None, user_id="s123",
          user_name="Test User"):
    return system.book(user_id, user_name, facility, hours, start=start)


def test_facilities_are_unique_and_complete():
    assert len(FACILITIES) == 20
    assert len(set(FACILITIES)) == 20
    assert "Badminton Court 1" in FACILITIES
    assert "Indoor Swimming Pool" in FACILITIES
    assert "Music Room" in FACILITIES


def test_book_returns_signed_receipt_with_expected_fields():
    system = VirtualBookingSystem()
    start = datetime(2026, 6, 1, 10, 0, 0)
    receipt = _book(system, hours=2, start=start)
    assert receipt["user_id"] == "s123"
    assert receipt["user_name"] == "Test User"
    assert receipt["facility"] == "Badminton Court 1"
    assert receipt["hours"] == 2
    assert receipt["fee"] == 20
    assert receipt["paid_by"] == "PE Coupon"
    assert receipt["title"] == "Sport & Exercise"
    assert receipt["barcode"] == receipt["booking_id"]
    assert receipt["start"] == start.isoformat()
    assert receipt["end"] == (start + timedelta(hours=2)).isoformat()
    assert len(receipt["booking_id"]) == 8 and receipt["booking_id"].isdigit()
    assert verify_receipt(receipt, system.public_key)
    stored = system.get_receipt(receipt["booking_id"])
    assert stored == receipt


def test_returned_receipt_is_a_copy():
    system = VirtualBookingSystem()
    receipt = _book(system)
    receipt["hours"] = 9
    stored = system.get_receipt(receipt["booking_id"])
    assert stored["hours"] == 1
    assert verify_receipt(stored, system.public_key)
    assert not verify_receipt(receipt, system.public_key)


def test_tampered_receipt_fails_verification():
    system = VirtualBookingSystem()
    receipt = _book(system, facility="Fitness Centre (Gym)")
    receipt["hours"] = 9
    assert not verify_receipt(receipt, system.public_key)


def test_verify_receipt_rejects_bad_inputs():
    system = VirtualBookingSystem()
    receipt = _book(system)
    other = VirtualBookingSystem()
    assert not verify_receipt(receipt, other.public_key)
    assert not verify_receipt(None, system.public_key)
    assert not verify_receipt("receipt", system.public_key)
    assert not verify_receipt({}, system.public_key)
    broken = dict(receipt)
    broken["signature"] = "not-hex"
    assert not verify_receipt(broken, system.public_key)
    broken["signature"] = ""
    assert not verify_receipt(broken, system.public_key)
    assert not verify_receipt(receipt, None)


@pytest.mark.parametrize("user_id", ["", " ", "s 1", "bad id", "x" * 33, "<script>", 123, None])
def test_book_rejects_invalid_user_id(user_id):
    system = VirtualBookingSystem()
    with pytest.raises(ValueError, match="invalid user_id"):
        system.book(user_id, "Test User", "Badminton Court 1", 1)


@pytest.mark.parametrize("user_name", [
    "", " ", "Test123", "<b>Ann</b>", "A" * 65, "-Ann", "Ann-", 12, None,
])
def test_book_rejects_invalid_user_name(user_name):
    system = VirtualBookingSystem()
    with pytest.raises(ValueError, match="invalid user_name"):
        system.book("s123", user_name, "Badminton Court 1", 1)


@pytest.mark.parametrize("user_name", ["Ann", "Mary Jane", "O'Neil", "Anne-Marie", "陳大文"])
def test_book_accepts_latin_and_unicode_names(user_name):
    system = VirtualBookingSystem()
    receipt = system.book("s123", user_name, "Dance Studio", 1)
    assert receipt["user_name"] == user_name
    assert verify_receipt(receipt, system.public_key)


def test_book_strips_user_fields():
    system = VirtualBookingSystem()
    receipt = system.book("  s123  ", "  Test   User  ", "Music Room", 1)
    assert receipt["user_id"] == "s123"
    assert receipt["user_name"] == "Test User"


@pytest.mark.parametrize("hours", [0, 5, -1, 1.5, True, False, "2", None])
def test_book_rejects_invalid_hours(hours):
    system = VirtualBookingSystem()
    with pytest.raises(ValueError, match="invalid hours"):
        system.book("s123", "Test User", "Badminton Court 1", hours)


def test_book_rejects_unknown_facility():
    system = VirtualBookingSystem()
    with pytest.raises(ValueError, match="invalid facility"):
        system.book("s123", "Test User", "Not A Facility", 1)


@pytest.mark.parametrize("fee", [-1, True, "20", None, float("nan"), 1001])
def test_book_rejects_invalid_fee(fee):
    system = VirtualBookingSystem()
    with pytest.raises(ValueError, match="invalid fee"):
        system.book("s123", "Test User", "Badminton Court 1", 1, fee=fee)


def test_overlapping_bookings_on_same_facility_are_rejected():
    system = VirtualBookingSystem()
    start = datetime(2026, 6, 1, 10, 0, 0)
    first = _book(system, hours=2, start=start, user_id="s1")
    with pytest.raises(ValueError, match="facility conflict"):
        _book(system, hours=1, start=start + timedelta(hours=1), user_id="s2")
    with pytest.raises(ValueError, match="facility conflict"):
        _book(system, hours=2, start=start, user_id="s3")
    assert system.get_receipt(first["booking_id"])["user_id"] == "s1"
    assert len(system.receipts) == 1


def test_adjacent_and_other_facility_bookings_are_allowed():
    system = VirtualBookingSystem()
    start = datetime(2026, 6, 1, 10, 0, 0)
    first = _book(system, hours=2, start=start, user_id="s1")
    adjacent = _book(system, hours=1, start=start + timedelta(hours=2), user_id="s2")
    other = _book(
        system, facility="Badminton Court 2", hours=2, start=start, user_id="s3"
    )
    assert adjacent["start"] == first["end"]
    assert other["facility"] == "Badminton Court 2"
    assert len(system.receipts) == 3


def test_intervals_overlap_helper():
    start = datetime(2026, 6, 1, 10, 0, 0)
    assert intervals_overlap(start, start + timedelta(hours=2),
                             start + timedelta(hours=1), start + timedelta(hours=3))
    assert not intervals_overlap(start, start + timedelta(hours=2),
                                 start + timedelta(hours=2), start + timedelta(hours=3))
    assert not intervals_overlap(start, start + timedelta(hours=1),
                                 start + timedelta(hours=2), start + timedelta(hours=3))


def test_concurrent_bookings_do_not_double_book_or_duplicate_ids():
    system = VirtualBookingSystem()
    start = datetime(2026, 6, 1, 9, 0, 0)

    def attempt(index):
        try:
            return _book(
                system,
                facility="Volleyball Court",
                hours=1,
                start=start,
                user_id=f"user{index}",
            )
        except ValueError as exc:
            return str(exc)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(20)))

    successes = [item for item in results if isinstance(item, dict)]
    conflicts = [item for item in results if item == "facility conflict"]
    assert len(successes) == 1
    assert len(conflicts) == 19
    assert len({item["booking_id"] for item in successes}) == 1


def test_unique_ids_across_non_overlapping_slots():
    system = VirtualBookingSystem()
    start = datetime(2026, 1, 1, 8, 0, 0)
    ids = {
        _book(system, facility="Indoor Swimming Pool", start=start + timedelta(hours=i))[
            "booking_id"
        ]
        for i in range(200)
    }
    assert len(ids) == 200
    assert all(len(booking_id) == 8 and booking_id.isdigit() for booking_id in ids)


def test_points_per_hour_and_daily_cap():
    assert mm_points({"booking_id": "1", "hours": 1}, set()) == 0.5
    assert mm_points({"booking_id": "1", "hours": 3}, set()) == 1.5
    assert mm_points({"booking_id": "1", "hours": 4}, set()) == 2.0
    assert mm_points({"booking_id": "1", "hours": 4}, set(), daily_total=1.5) == 0.5
    assert mm_points({"booking_id": "1", "hours": 4}, set(), daily_total=2.0) == 0.0
    # Cap still applies if a receipt claims more hours than a booking can issue.
    assert mm_points({"booking_id": "1", "hours": 10}, set()) == 2.0


def test_duplicate_receipt_awards_no_points():
    assert mm_points({"booking_id": "1", "hours": 1}, {"1"}) == 0.0


@pytest.mark.parametrize("receipt,claimed,daily", [
    (None, set(), 0.0),
    ({"booking_id": "1", "hours": -3}, set(), 0.0),
    ({"booking_id": "1", "hours": True}, set(), 0.0),
    ({"booking_id": "1", "hours": "2"}, set(), 0.0),
    ({"booking_id": "1", "hours": 2}, set(), "nope"),
    ({"booking_id": "1"}, "1", 0.0),
])
def test_mm_points_rejects_invalid_inputs(receipt, claimed, daily):
    assert mm_points(receipt, claimed, daily_total=daily) == 0.0


def test_mm_points_missing_hours_defaults_to_one_hour():
    assert mm_points({"booking_id": "9"}, set()) == 0.5


def test_checkin_once_and_only_booker():
    system = VirtualBookingSystem()
    receipt = _book(system, facility="Indoor Swimming Pool", user_id="s1", user_name="Ann")
    checked = set()
    claimed = set()
    first_pts, first_msg = check_in(receipt, "s1", checked, claimed_ids=claimed)
    second_pts, second_msg = check_in(receipt, "s1", checked, claimed_ids=claimed)
    other_pts, other_msg = check_in(receipt, "someone-else", set())
    assert first_pts == 0.5 and first_msg == "checked in"
    assert second_pts == 0.0 and second_msg == "already checked in"
    assert other_pts == 0.0 and other_msg == "only the booker can check in"
    assert receipt["booking_id"] in claimed


def test_checkin_enforces_daily_cap_across_bookings():
    system = VirtualBookingSystem()
    start = datetime(2026, 6, 1, 8, 0, 0)
    first = _book(system, facility="Music Room", hours=4, start=start, user_id="s5",
                  user_name="Eve")
    second = _book(
        system, facility="Dance Studio", hours=4, start=start, user_id="s5",
        user_name="Eve",
    )
    checked = set()
    claimed = set()
    pts1, msg1 = check_in(first, "s5", checked, claimed_ids=claimed, daily_total=0.0)
    pts2, msg2 = check_in(second, "s5", checked, claimed_ids=claimed, daily_total=pts1)
    assert pts1 == 2.0 and msg1 == "checked in"
    assert pts2 == 0.0 and msg2 == "checked in (daily cap reached)"


def test_checkin_rejects_invalid_receipt_or_student():
    assert check_in(None, "s1", set()) == (0.0, "invalid receipt")
    assert check_in({"booking_id": "1"}, "s1", set()) == (0.0, "invalid receipt")
    receipt = {"booking_id": "12345678", "user_id": "s1", "hours": 1}
    assert check_in(receipt, "", set()) == (0.0, "invalid student id")
    assert check_in(receipt, None, set()) == (0.0, "invalid student id")
    assert check_in(receipt, "s1", None) == (0.0, "invalid check-in state")


def test_code128c_checksum_and_svg_markup():
    # 105 + 1*48 + 2*29 + 3*10 + 4*37 = 389; 389 % 103 = 80
    assert code128c_values("48291037") == [105, 48, 29, 10, 37, 80, 106]
    svg = barcode_svg("48291037")
    assert svg.startswith("<svg ")
    assert 'aria-label="Barcode 48291037"' in svg
    assert svg.count("<rect ") >= 2
    with pytest.raises(ValueError, match="even number of digits"):
        code128c_values("123")
    with pytest.raises(ValueError, match="even number of digits"):
        barcode_svg('12"><script>alert(1)</script>')


def test_barcode_and_qr_same_id():
    system = VirtualBookingSystem()
    receipt = _book(system, facility="Indoor Swimming Pool", user_id="s1", user_name="Ann")
    codes = receipt_codes(receipt)
    assert codes["booking_id"] == receipt["booking_id"]
    assert f'aria-label="Barcode {receipt["booking_id"]}"' in codes["barcode_svg"]
    assert codes["qr_svg"].startswith("<svg") or "<svg" in codes["qr_svg"]
    assert codes["qr_svg"] != codes["barcode_svg"]
    with pytest.raises(ValueError, match="invalid booking_id"):
        receipt_codes({"booking_id": "abc"})
    with pytest.raises(ValueError, match="invalid receipt"):
        receipt_codes(None)


def test_format_receipt_html_escapes_untrusted_fields():
    receipt = {
        "booking_id": "12345678",
        "user_id": "s1",
        "user_name": '<img src=x onerror=alert(1)>',
        "title": "Sport & Exercise",
        "facility": "Badminton Court 1",
        "start": "2026-06-01T10:00:00",
        "end": "2026-06-01T11:00:00",
        "fee": 20,
        "paid_by": "PE Coupon",
        "signature": "abc<script>",
    }
    html = format_receipt_html(receipt)
    assert 'class="receipt"' in html
    assert "<img" not in html
    assert "&lt;img src=x onerror=alert(1)&gt;" in html
    assert "Sport &amp; Exercise" in html
    assert "<script>" not in html
    assert "abc&lt;script&gt;" in html


def test_booking_error_message_maps_known_failures():
    assert booking_error_message(ValueError("facility conflict")) == "呢個時段個場已經俾人訂咗，請揀其他場地或時間"
    assert booking_error_message(ValueError("something else")) == "訂場唔成功，請檢查返輸入資料"


def test_check_in_message_maps_statuses_to_cantonese():
    assert check_in_message("checked in") == "打卡成功 🎉"
    assert "已經到上限" in check_in_message("checked in (daily cap reached)")
    assert check_in_message("already checked in") == "呢張收據已經打過卡，唔可以重複"
    assert check_in_message("only the booker can check in") == "只有訂場本人先可以打卡"
    assert check_in_message("receipt already claimed") == "呢張收據已經計過分，唔可以重複"
    assert check_in_message("something else") == "未能打卡，請再試一次"
    assert check_in_message(None) == "未能打卡，請再試一次"


def test_check_in_return_values_stay_english_for_compatibility():
    system = VirtualBookingSystem()
    receipt = _book(system, user_id="s9", user_name="Ann")
    assert check_in(receipt, "s9", set())[1] == "checked in"
