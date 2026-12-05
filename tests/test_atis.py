from datetime import datetime, timezone

from app.airport import LEVEL_1_AIRPORT
from app.atis import choose_runway, generate_atis


def test_runway_selection():
    assert choose_runway(LEVEL_1_AIRPORT, 0, 0) == "27"        # calm
    assert choose_runway(LEVEL_1_AIRPORT, 260, 8) == "27"
    assert choose_runway(LEVEL_1_AIRPORT, 90, 10) == "9"
    assert choose_runway(LEVEL_1_AIRPORT, 170, 10) == "9"      # closer to 090 than 270


def test_atis_text_is_spoken_correctly():
    atis = generate_atis(LEVEL_1_AIRPORT, letter_index=0, seed=7,
                         now=datetime(2026, 12, 5, 19, 10, tzinfo=timezone.utc))
    s = atis.spoken
    assert s.startswith("Bad Brad Municipal Airport information Alpha.")
    assert "one niner five three Zulu" in s
    assert "Read back all hold short instructions." in s
    assert s.endswith("Advise on initial contact you have information Alpha.")
    assert not any(ch.isdigit() for ch in s), s
    assert f"Altimeter {atis.altimeter:.2f}" in atis.display


def test_letters_advance():
    assert generate_atis(LEVEL_1_AIRPORT, letter_index=1, seed=1).letter == "Bravo"
    assert generate_atis(LEVEL_1_AIRPORT, letter_index=25, seed=1).letter == "Zulu"
