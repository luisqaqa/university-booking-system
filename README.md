# University Virtual Booking System (Simulation)

Simulated university sports facility booking system, modelled on university
facilities. **Not the real university booking system.**

## Features

- 20 facilities, including basketball, badminton, pickleball, gym, and pool
- Booking length of 1–4 hours, starting on the hour
- Overlapping bookings of the same facility are rejected; adjacent slots and
  different facilities can be booked
- Ed25519-signed receipts; tampering with a receipt fails signature checks
- Each receipt includes a Code 128-C barcode and a QR code for the same
  8-digit booking ID
- Only the booker can check in, and each booking can be checked in once
- MM Points in this simulation: 0.5 per booked hour, daily cap 2, duplicate
  receipts blocked

## Related project

This repository is the standalone booking simulation. The companion
[MoveMate / sport-app](https://github.com/luisqaqa/sport-app)
([live demo](https://luisqaqa-sport-app-app-8k8g8m.streamlit.app/)) is a
separate sports-participation app. MM Points shown here are demo points for
this simulation, not official university points.

## Live demo

https://university-booking-system.streamlit.app/

## Setup

Python 3.10 or newer is recommended.

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

The app keeps bookings in the current Streamlit session only. Restarting the
app clears receipts, check-ins, and MM Points.

### Input rules

- **User ID:** 1–32 characters; letters, digits, `_`, or `-`
- **User name:** 1–64 characters; letters (including Chinese), spaces, `.`,
  `'`, or `-`
- **Hours:** integer from 1 to 4
- **Facility:** one of the 20 names in `FACILITIES`

Invalid input is rejected with an error message. Receipt fields are HTML-escaped
before they are rendered. Streamlit status and error messages are shown in
Cantonese; `check_in()` still returns English status strings for compatibility.

## Tests

```bash
python -m pip install -r requirements-dev.txt
pytest -q
```

The suite currently contains 66 tests covering booking validation, conflict
detection, receipt signatures, barcode/QR generation, MM Points, check-in
rules, Cantonese UI message mapping, HTML escaping, and concurrent booking
attempts.

## Project structure

```text
university-booking-system/
├── app.py                 # Streamlit UI
├── booking.py             # booking rules, signatures, barcode/QR, MM Points
├── test_booking.py        # pytest suite
├── requirements.txt       # runtime dependencies
├── requirements-dev.txt   # runtime dependencies plus pytest
└── .github/workflows/     # CI: run tests on push and pull request
```
