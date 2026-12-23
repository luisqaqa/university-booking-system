"""Virtual University-style booking system simulation (not real University).

Generates booking receipts with barcode data, signed asymmetrically
(Ed25519): booking system signs with private key, MoveMate verifies
with public key via API-style payload.
"""
from __future__ import annotations

import html
import json
import re
import secrets
import threading
from datetime import datetime, timedelta
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

FACILITIES = [
    "Basketball Court (Full)", "Half Basketball Court A", "Half Basketball Court B",
    "Volleyball Court", "Badminton Court 1", "Badminton Court 2",
    "Badminton Court 3", "Badminton Court 4", "Pickleball Court",
    "Padel Tennis Court", "Soft Tennis Court", "Fitness Centre (Gym)",
    "Dance Studio", "Table Tennis Room", "Indoor Swimming Pool",
    "Outdoor Tennis Court", "Outdoor Half Basketball Court",
    "Five-a-side Football Ground", "Multi-Purpose Room", "Music Room",
]
_FACILITY_SET = frozenset(FACILITIES)

MIN_HOURS = 1
MAX_HOURS = 4
STANDARD_FEE = 20
POINTS_PER_HOUR = 0.5
DAILY_POINTS_CAP = 2.0
BOOKING_ID_RE = re.compile(r"^\d{8}$")
USER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_NAME_PUNCT = frozenset(" .'-")

RECEIPT_FIELDS = (
    "booking_id", "user_id", "user_name", "title", "facility", "hours",
    "fee", "paid_by", "start", "end", "barcode",
)


def _as_non_bool_int(value: Any) -> int | None:
    """Return value as int when it is an integer type, rejecting bools."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return int(value)
    # numpy / pandas integer scalars used by some Streamlit widgets
    if hasattr(value, "item") and not isinstance(value, (bytes, str)):
        try:
            as_item = value.item()
        except Exception:
            return None
        if isinstance(as_item, bool) or not isinstance(as_item, int):
            return None
        return int(as_item)
    return None


def normalize_user_id(user_id: Any) -> str:
    if not isinstance(user_id, str):
        raise ValueError("invalid user_id")
    cleaned = user_id.strip()
    if not USER_ID_RE.fullmatch(cleaned):
        raise ValueError("invalid user_id")
    return cleaned


def normalize_user_name(user_name: Any) -> str:
    if not isinstance(user_name, str):
        raise ValueError("invalid user_name")
    cleaned = " ".join(user_name.split())
    if not (1 <= len(cleaned) <= 64):
        raise ValueError("invalid user_name")
    if cleaned[0] in _NAME_PUNCT or cleaned[-1] in _NAME_PUNCT:
        raise ValueError("invalid user_name")
    for char in cleaned:
        if char in _NAME_PUNCT:
            continue
        if not char.isalpha():
            raise ValueError("invalid user_name")
    return cleaned


def normalize_hours(hours: Any) -> int:
    value = _as_non_bool_int(hours)
    if value is None or not (MIN_HOURS <= value <= MAX_HOURS):
        raise ValueError("invalid hours")
    return value


def normalize_fee(fee: Any) -> int | float:
    if isinstance(fee, bool) or fee is None:
        raise ValueError("invalid fee")
    if isinstance(fee, int):
        value: int | float = fee
    elif isinstance(fee, float):
        if fee != fee or fee in (float("inf"), float("-inf")):  # NaN / inf
            raise ValueError("invalid fee")
        value = fee
    else:
        raise ValueError("invalid fee")
    if value < 0 or value > 1000:
        raise ValueError("invalid fee")
    return value


def parse_booking_start(start: Any) -> datetime:
    if start is None:
        return datetime.now().replace(minute=0, second=0, microsecond=0)
    if isinstance(start, datetime):
        parsed = start
    elif isinstance(start, str):
        try:
            parsed = datetime.fromisoformat(start)
        except ValueError as exc:
            raise ValueError("invalid start") from exc
    else:
        raise ValueError("invalid start")
    if parsed.tzinfo is not None:
        raise ValueError("invalid start")
    return parsed.replace(minute=0, second=0, microsecond=0)


def intervals_overlap(start_a: datetime, end_a: datetime,
                      start_b: datetime, end_b: datetime) -> bool:
    """True when [start, end) ranges share any instant. Adjacent slots are free."""
    return start_a < end_b and end_a > start_b


def _receipt_copy(receipt: dict) -> dict:
    return dict(receipt)


class VirtualBookingSystem:
    def __init__(self):
        self._key = Ed25519PrivateKey.generate()
        self.receipts: dict[str, dict] = {}
        self._lock = threading.RLock()

    @property
    def public_key(self):
        return self._key.public_key()

    def get_receipt(self, booking_id: str) -> dict | None:
        with self._lock:
            stored = self.receipts.get(booking_id)
            return _receipt_copy(stored) if stored is not None else None

    def _facility_conflict(self, facility: str, start: datetime, end: datetime) -> bool:
        for existing in self.receipts.values():
            if existing.get("facility") != facility:
                continue
            try:
                other_start = datetime.fromisoformat(existing["start"])
                other_end = datetime.fromisoformat(existing["end"])
            except (KeyError, TypeError, ValueError):
                continue
            if intervals_overlap(start, end, other_start, other_end):
                return True
        return False

    def book(self, user_id, user_name, facility, hours=1, fee=STANDARD_FEE, start=None):
        user_id = normalize_user_id(user_id)
        user_name = normalize_user_name(user_name)
        if facility not in _FACILITY_SET:
            raise ValueError("invalid facility")
        hours = normalize_hours(hours)
        fee = normalize_fee(fee)
        start_dt = parse_booking_start(start)
        end_dt = start_dt + timedelta(hours=hours)

        with self._lock:
            if self._facility_conflict(facility, start_dt, end_dt):
                raise ValueError("facility conflict")
            # secrets uses the OS cryptographic random source. randbelow(90,000,000)
            # is uniform in [0, 89,999,999]; +10,000,000 makes an 8-digit ID.
            # Random does not guarantee uniqueness, so redraw on collision.
            bid = str(secrets.randbelow(90000000) + 10000000)
            while bid in self.receipts:
                bid = str(secrets.randbelow(90000000) + 10000000)
            receipt = {
                "booking_id": bid,
                "user_id": user_id,
                "user_name": user_name,
                "title": "Sport & Exercise",
                "facility": facility,
                "hours": hours,
                "fee": fee,
                "paid_by": "PE Coupon",
                "start": start_dt.isoformat(),
                "end": end_dt.isoformat(),
                "barcode": bid,
            }
            payload = json.dumps(receipt, sort_keys=True).encode()
            receipt["signature"] = self._key.sign(payload).hex()
            self.receipts[bid] = receipt
            return _receipt_copy(receipt)


def verify_receipt(receipt, public_key):
    if public_key is None or not isinstance(receipt, dict):
        return False
    signature = receipt.get("signature")
    if not isinstance(signature, str) or not signature:
        return False
    body = {k: v for k, v in receipt.items() if k != "signature"}
    try:
        public_key.verify(
            bytes.fromhex(signature),
            json.dumps(body, sort_keys=True).encode(),
        )
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def _claimed_id_set(claimed_ids) -> set:
    if claimed_ids is None:
        return set()
    if isinstance(claimed_ids, (str, bytes)):
        return set()
    try:
        return set(claimed_ids)
    except TypeError:
        return set()


def mm_points(receipt, claimed_ids, daily_total=0.0):
    """0.5 point per hour, daily cap 2, once per booking ID."""
    if not isinstance(receipt, dict):
        return 0.0
    if isinstance(claimed_ids, (str, bytes)):
        return 0.0
    booking_id = receipt.get("booking_id")
    if booking_id in _claimed_id_set(claimed_ids):
        return 0.0
    hours = receipt.get("hours", 1)
    if isinstance(hours, bool) or not isinstance(hours, (int, float)):
        return 0.0
    if hours <= 0:
        return 0.0
    try:
        daily_total = float(daily_total)
    except (TypeError, ValueError):
        return 0.0
    if daily_total != daily_total:  # NaN
        return 0.0
    remaining = max(0.0, DAILY_POINTS_CAP - daily_total)
    earned = POINTS_PER_HOUR * float(hours)
    return max(0.0, min(earned, remaining))


def check_in(receipt, student_id, checked_in, claimed_ids=None, daily_total=0.0):
    """Only the one booker checks in; points only after check-in."""
    if not isinstance(receipt, dict):
        return 0.0, "invalid receipt"
    booking_id = receipt.get("booking_id")
    booker_id = receipt.get("user_id")
    if not isinstance(booking_id, str) or not isinstance(booker_id, str):
        return 0.0, "invalid receipt"
    if not isinstance(student_id, str) or not student_id.strip():
        return 0.0, "invalid student id"
    if checked_in is None or not hasattr(checked_in, "add"):
        return 0.0, "invalid check-in state"
    if student_id.strip().lower() != booker_id.strip().lower():
        return 0.0, "only the booker can check in"
    key = (booking_id, student_id.strip().lower())
    claimed = _claimed_id_set(claimed_ids)
    if key in checked_in or booking_id in claimed:
        return 0.0, "already checked in"
    pts = mm_points(receipt, claimed, daily_total=daily_total)
    checked_in.add(key)
    if claimed_ids is not None and hasattr(claimed_ids, "add"):
        claimed_ids.add(booking_id)
    if pts == 0.0 and float(daily_total or 0) >= DAILY_POINTS_CAP:
        return 0.0, "checked in (daily cap reached)"
    return pts, "checked in"


# Code 128 element widths (bar, space, bar, space, bar, space; stop has
# an extra final bar). Values 0-106, per the Code 128 specification.
_CODE128_WIDTHS = (
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
    "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
    "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
    "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
    "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
    "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
    "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
    "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
    "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
    "114311", "411113", "411311", "113141", "114131", "311141", "411131", "211412",
    "211214", "211232", "2331112",
)


def _require_code128c_digits(digits: Any) -> str:
    if not isinstance(digits, str) or not digits.isdigit() or len(digits) % 2:
        raise ValueError("Code 128-C needs an even number of digits")
    return digits


def code128c_values(digits):
    """Code 128-C symbol values for an even-length digit string.

    Digits are encoded in pairs (48, 29, 10, 37 for "48291037"), with
    Start C (105), a modulo-103 checksum, and Stop (106). The bar widths
    are deterministic from the ID -- they are not random.
    """
    digits = _require_code128c_digits(digits)
    pairs = [int(digits[i:i + 2]) for i in range(0, len(digits), 2)]
    checksum = (105 + sum((i + 1) * v for i, v in enumerate(pairs))) % 103
    return [105, *pairs, checksum, 106]


def barcode_svg(digits, module=3, height=80):
    """Render a real, scannable Code 128-C barcode as inline SVG."""
    digits = _require_code128c_digits(digits)
    module_i = _as_non_bool_int(module)
    height_i = _as_non_bool_int(height)
    if module_i is None or module_i < 1 or height_i is None or height_i < 1:
        raise ValueError("invalid barcode size")
    values = code128c_values(digits)
    quiet = 10 * module_i
    total_modules = sum(sum(int(w) for w in _CODE128_WIDTHS[v]) for v in values)
    width = total_modules * module_i + 2 * quiet
    x = quiet
    bars = []
    for v in values:
        for i, w in enumerate(_CODE128_WIDTHS[v]):
            w = int(w) * module_i
            if i % 2 == 0:  # even positions are bars, odd are spaces
                bars.append(
                    f'<rect x="{x}" y="0" width="{w}" height="{height_i}" fill="#111"/>'
                )
            x += w
    label = html.escape(digits, quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height_i}" viewBox="0 0 {width} {height_i}" '
        f'role="img" aria-label="Barcode {label}">'
        f'<rect width="{width}" height="{height_i}" fill="#fff"/>'
        + "".join(bars) + "</svg>"
    )


def qr_svg(digits, scale=5, border=2):
    """Render a real QR code (segno) encoding the same booking ID."""
    if not isinstance(digits, str) or not digits:
        raise ValueError("invalid QR payload")
    scale_i = _as_non_bool_int(scale)
    border_i = _as_non_bool_int(border)
    if scale_i is None or scale_i < 1 or border_i is None or border_i < 0:
        raise ValueError("invalid QR size")
    import segno
    # micro=False: normal QR, phone cameras read it reliably (not Micro QR)
    return segno.make(digits, error="m", micro=False).svg_inline(
        scale=scale_i, border=border_i
    )


def receipt_codes(receipt):
    """Barcode + QR generated together from the one booking ID.

    Both encode exactly receipt["booking_id"], so scanning either
    returns the same ID; the signature is then verified server-side.
    """
    if not isinstance(receipt, dict):
        raise ValueError("invalid receipt")
    bid = receipt.get("booking_id")
    if not isinstance(bid, str) or not BOOKING_ID_RE.fullmatch(bid):
        raise ValueError("invalid booking_id")
    return {
        "booking_id": bid,
        "barcode_svg": barcode_svg(bid),
        "qr_svg": qr_svg(bid),
    }


def format_receipt_html(receipt: dict) -> str:
    """HTML for the receipt card. All interpolated values are escaped."""
    if not isinstance(receipt, dict):
        raise ValueError("invalid receipt")

    def field(name: str, default: str = "") -> str:
        value = receipt.get(name, default)
        return html.escape("" if value is None else str(value), quote=True)

    start = str(receipt.get("start") or "")
    end = str(receipt.get("end") or "")
    signature = str(receipt.get("signature") or "")
    start_display = html.escape(start[:16], quote=True)
    end_display = html.escape(end[11:16] if len(end) >= 16 else end, quote=True)
    signature_display = html.escape(signature[:32], quote=True)
    return (
        '<div class="receipt">\n'
        f'    <b>Booking ID:</b> {field("booking_id")}<br>\n'
        f'    <b>User:</b> {field("user_name")} ({field("user_id")})<br>\n'
        f'    <b>Title:</b> {field("title")}<br>\n'
        f'    <b>Facility:</b> {field("facility")}<br>\n'
        f'    <b>Time:</b> {start_display} → {end_display}<br>\n'
        f'    <b>Fee:</b> ${field("fee")} Paid by {field("paid_by")}<br>\n'
        f'    <b>Signature:</b> {signature_display}…\n'
        "    </div>"
    )


BOOKING_ERROR_MESSAGES = {
    "invalid user_id": "User ID 只可以用英文字母、數字、底線或者連字號（1–32 字）",
    "invalid user_name": "姓名只可以包含文字、空格、點、撇號或者連字號",
    "invalid facility": "請揀返有效嘅場地",
    "invalid hours": "時數要揀 1 至 4 個鐘",
    "invalid fee": "費用唔啱，請檢查返",
    "invalid start": "開始時間唔啱，請檢查返",
    "facility conflict": "呢個時段個場已經俾人訂咗，請揀其他場地或時間",
}


def booking_error_message(exc: Exception) -> str:
    text = str(exc)
    return BOOKING_ERROR_MESSAGES.get(text, "訂場唔成功，請檢查返輸入資料")


CHECK_IN_MESSAGES = {
    "checked in": "打卡成功 🎉",
    "checked in (daily cap reached)": "打卡成功 · 今日 MM Points 已經到上限，今次唔加分",
    "already checked in": "呢張收據已經打過卡，唔可以重複",
    "receipt already claimed": "呢張收據已經計過分，唔可以重複",
    "only the booker can check in": "只有訂場本人先可以打卡",
    "invalid receipt": "收據資料有問題，未能打卡",
    "invalid student id": "User ID 唔啱，未能打卡",
    "invalid check-in state": "打卡狀態有問題，請重新整理再試",
}


def check_in_message(msg: Any) -> str:
    """Map check_in()'s English status to a Hong Kong Cantonese UI message."""
    if not isinstance(msg, str):
        return "未能打卡，請再試一次"
    return CHECK_IN_MESSAGES.get(msg, "未能打卡，請再試一次")
