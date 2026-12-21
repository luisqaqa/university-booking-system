# University Virtual Booking System (Simulation)

Simulated university sports facility booking system, modelled on University facilities. **Not the real University system.**

- 20 facilities: basketball, badminton, pickleball, gym, pool and more
- Ed25519-signed booking receipts with barcode data
- Individual teammate check-in before points are awarded
- MM Points: 0.5/hour, daily cap 2, duplicate receipts blocked

## Related project

Part of the MoveMate ecosystem: this booking system creates the signed
receipt, and [MoveMate / sport-app](https://github.com/luisqaqa/sport-app)
([live demo](https://luisqaqa-sport-app-app-8k8g8m.streamlit.app/)) verifies
check-in and awards MM Points.

## Live demo
https://university-booking-system.streamlit.app/
