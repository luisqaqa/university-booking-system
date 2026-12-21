from booking import VirtualBookingSystem, verify_receipt, rc_points, check_in, FACILITIES, code128c_values, barcode_svg
def test_facilities(): assert len(FACILITIES)==20
def test_book_verify():
    s=VirtualBookingSystem(); r=s.book("s123","Test","Badminton Court 1",2)
    assert verify_receipt(r,s.public_key)
def test_tamper():
    s=VirtualBookingSystem(); r=s.book("s123","Test","Fitness Centre (Gym)",1); r["hours"]=9
    assert not verify_receipt(r,s.public_key)
def test_points_cap(): assert rc_points({"booking_id":"1","hours":10},set())==2.0
def test_duplicate(): assert rc_points({"booking_id":"1","hours":1},{"1"})==0.0
def test_checkin_once():
    s=VirtualBookingSystem(); r=s.book("s1","A","Indoor Swimming Pool",1); c=set()
    assert check_in(r,"s1",c)[0]==0.5; assert check_in(r,"s1",c)[0]==0.0

def test_unique_ids():
    s=VirtualBookingSystem(); ids={s.book("s1","A","Indoor Swimming Pool",1)["booking_id"] for _ in range(200)}
    assert len(ids)==200 and all(len(i)==8 and i.isdigit() for i in ids)
def test_code128c_checksum():
    # 105 + 1*48 + 2*29 + 3*10 + 4*37 = 389; 389 % 103 = 80
    assert code128c_values("48291037")==[105,48,29,10,37,80,106]
    assert "<svg" in barcode_svg("48291037")
def test_only_booker_checks_in():
    s=VirtualBookingSystem(); r=s.book("s1","A","Indoor Swimming Pool",1)
    assert check_in(r,"someone-else",set())[0]==0.0

def test_barcode_and_qr_same_id():
    from booking import receipt_codes
    s=VirtualBookingSystem(); r=s.book("s1","A","Indoor Swimming Pool",1)
    codes=receipt_codes(r)
    assert codes["booking_id"]==r["booking_id"]
    assert f'aria-label="Barcode {r["booking_id"]}"' in codes["barcode_svg"]
    assert "<svg" in codes["qr_svg"] and codes["qr_svg"]!=codes["barcode_svg"]
