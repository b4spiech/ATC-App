from app import phraseology as say


def test_frequencies():
    assert say.frequency("121.9") == "one two one point niner"
    assert say.frequency("118.7") == "one one eight point seven"
    assert say.frequency("127.65") == "one two seven point six five"


def test_altimeter_and_wind():
    assert say.altimeter(29.92) == "two niner niner two"
    assert say.altimeter(30.1) == "three zero one zero"
    assert say.wind(260, 8) == "wind two six zero at eight"
    assert say.wind(90, 12, 20) == "wind zero niner zero at one two gusts two zero"
    assert say.wind(0, 2) == "wind calm"


def test_runway_altitude_time():
    assert say.runway("27") == "runway two seven"
    assert say.runway("9") == "runway niner"
    assert say.altitude(2500) == "two thousand five hundred"
    assert say.altitude(1700) == "one thousand seven hundred"
    assert say.altitude(4000) == "four thousand"
    assert say.zulu_time("1953") == "one niner five three Zulu"
    assert say.temperature(-5) == "minus five"


def test_callsigns():
    assert say.callsign_full("Cessna", "N12345") == "Cessna One Two Three Four Five"
    assert say.callsign_abbrev("Cessna", "N12345") == "Cessna Three Four Five"
    assert say.callsign_full("Piper", "N734BK") == "Piper Seven Three Four Bravo Kilo"
    assert say.callsign_abbrev("Piper", "N734BK") == "Piper Four Bravo Kilo"
    assert say.callsign_display("Cessna", "N12345", abbreviated=True) == "Cessna 345"


def test_n_number_validation():
    for good in ["N12345", "N1", "N734BK", "N1234Z", "n52a"]:
        assert say.valid_n_number(good), good
    for bad in ["N012", "N123456", "N12I4", "N1O", "N12ABC", "12345", "N"]:
        assert not say.valid_n_number(bad), bad


def test_sanitize_spoken():
    assert say.sanitize_spoken("contact tower 118.7") == "contact tower one one eight point seven"
    assert say.sanitize_spoken("runway 27, taxi via Alpha") == "runway two seven, taxi via Alpha"
    assert say.sanitize_spoken("runway two seven") == "runway two seven"
