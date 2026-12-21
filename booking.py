"""Virtual University-style booking system simulation (not real University).
Generates booking receipts with barcode data, signed asymmetrically
(Ed25519): booking system signs with private key, MoveMate verifies
with public key via API-style payload."""
import json, re, secrets
from datetime import datetime, timedelta

try:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.exceptions import InvalidSignature
except ImportError:
    Ed25519PrivateKey = None

FACILITIES = [
    "Basketball Court (Full)", "Half Basketball Court A", "Half Basketball Court B",
    "Volleyball Court", "Badminton Court 1", "Badminton Court 2",
    "Badminton Court 3", "Badminton Court 4", "Pickleball Court",
    "Padel Tennis Court", "Soft Tennis Court", "Fitness Centre (Gym)",
    "Dance Studio", "Table Tennis Room", "Indoor Swimming Pool",
    "Outdoor Tennis Court", "Outdoor Half Basketball Court",
    "Five-a-side Football Ground", "Multi-Purpose Room", "Music Room",
]

class VirtualBookingSystem:
    def __init__(self):
        self._key = Ed25519PrivateKey.generate() if Ed25519PrivateKey else None
        self.receipts = {}
    @property
    def public_key(self):
        return self._key.public_key() if self._key else None
    def book(self, user_id, user_name, facility, hours=1, fee=20):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", str(user_id)):
            raise ValueError("invalid user_id")
        if not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{0,63}", str(user_name)):
            raise ValueError("invalid user_name")
        if facility not in FACILITIES:
            raise ValueError("invalid facility")
        if not (1 <= hours <= 4):
            raise ValueError("invalid hours")
        # secrets uses the OS cryptographic random source. randbelow(90,000,000)
        # is uniform in [0, 89,999,999]; +10,000,000 makes an 8-digit ID.
        # Random does not guarantee uniqueness, so redraw on collision.
        bid = str(secrets.randbelow(90000000)+10000000)
        while bid in self.receipts:
            bid = str(secrets.randbelow(90000000)+10000000)
        start = datetime.now().replace(minute=0, second=0, microsecond=0)
        receipt = {"booking_id": bid, "user_id": user_id, "user_name": user_name,
            "title": "Sport & Exercise", "facility": facility, "hours": hours,
            "fee": fee, "paid_by": "PE Coupon",
            "start": start.isoformat(), "end": (start+timedelta(hours=hours)).isoformat(),
            "barcode": bid}
        payload = json.dumps(receipt, sort_keys=True).encode()
        receipt["signature"] = self._key.sign(payload).hex() if self._key else ""
        self.receipts[bid] = receipt
        return receipt

def verify_receipt(receipt, public_key):
    if public_key is None or not receipt.get("signature"):
        return False
    body = {k: v for k, v in receipt.items() if k != "signature"}
    try:
        public_key.verify(bytes.fromhex(receipt["signature"]),
                          json.dumps(body, sort_keys=True).encode())
        return True
    except Exception:
        return False

def rc_points(receipt, claimed_ids, daily_total=0.0):
    """0.5 point per hour, daily cap 2, once per booking ID."""
    if receipt["booking_id"] in claimed_ids:
        return 0.0
    return max(0.0, min(0.5 * receipt.get("hours", 1), 2.0 - daily_total))


def check_in(receipt, student_id, checked_in):
    """Only the one booker checks in; points only after check-in."""
    if student_id.strip().lower() != receipt["user_id"].strip().lower():
        return 0.0, "only the booker can check in"
    key = (receipt["booking_id"], student_id.strip().lower())
    if key in checked_in:
        return 0.0, "already checked in"
    checked_in.add(key)
    return rc_points(receipt, set()), "checked in"


# Code 128 element widths (bar, space, bar, space, bar, space; stop has
# an extra final bar). Values 0-106, per the Code 128 specification.
_CODE128_WIDTHS = (
    "212222","222122","222221","121223","121322","131222","122213","122312",
    "132212","221213","221312","231212","112232","122132","122231","113222",
    "123122","123221","223211","221132","221231","213212","223112","312131",
    "311222","321122","321221","312212","322112","322211","212123","212321",
    "232121","111323","131123","131321","112313","132113","132311","211313",
    "231113","231311","112133","112331","132131","113123","113321","133121",
    "313121","211331","231131","213113","213311","213131","311123","311321",
    "331121","312113","312311","332111","314111","221411","431111","111224",
    "111422","121124","121421","141122","141221","112214","112412","122114",
    "122411","142112","142211","241211","221114","413111","241112","134111",
    "111242","121142","121241","114212","124112","124211","411212","421112",
    "421211","212141","214121","412121","111143","111341","131141","114113",
    "114311","411113","411311","113141","114131","311141","411131","211412",
    "211214","211232","2331112",
)

def code128c_values(digits):
    """Code 128-C symbol values for an even-length digit string.

    Digits are encoded in pairs (48, 29, 10, 37 for "48291037"), with
    Start C (105), a modulo-103 checksum, and Stop (106). The bar widths
    are deterministic from the ID -- they are not random.
    """
    if not digits.isdigit() or len(digits) % 2:
        raise ValueError("Code 128-C needs an even number of digits")
    pairs = [int(digits[i:i+2]) for i in range(0, len(digits), 2)]
    checksum = (105 + sum((i+1)*v for i, v in enumerate(pairs))) % 103
    return [105, *pairs, checksum, 106]

def barcode_svg(digits, module=3, height=80):
    """Render a real, scannable Code 128-C barcode as inline SVG."""
    values = code128c_values(digits)
    quiet = 10 * module
    total_modules = sum(sum(int(w) for w in _CODE128_WIDTHS[v]) for v in values)
    width = total_modules * module + 2 * quiet
    x = quiet
    bars = []
    for v in values:
        for i, w in enumerate(_CODE128_WIDTHS[v]):
            w = int(w) * module
            if i % 2 == 0:  # even positions are bars, odd are spaces
                bars.append(f'<rect x="{x}" y="0" width="{w}" height="{height}" fill="#111"/>')
            x += w
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{height}" viewBox="0 0 {width} {height}" '
            f'role="img" aria-label="Barcode {digits}">'
            f'<rect width="{width}" height="{height}" fill="#fff"/>'
            + "".join(bars) + "</svg>")

def qr_svg(digits, scale=5, border=2):
    """Render a real QR code (segno) encoding the same booking ID."""
    import segno
    # micro=False: normal QR, phone cameras read it reliably (not Micro QR)
    return segno.make(digits, error="m", micro=False).svg_inline(scale=scale, border=border)

def receipt_codes(receipt):
    """Barcode + QR generated together from the one booking ID.

    Both encode exactly receipt["booking_id"], so scanning either
    returns the same ID; the signature is then verified server-side.
    """
    bid = receipt["booking_id"]
    return {"booking_id": bid, "barcode_svg": barcode_svg(bid),
            "qr_svg": qr_svg(bid)}
