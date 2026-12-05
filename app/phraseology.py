"""How numbers, call signs and weather are SPOKEN on the radio (FAA style).

Everything the controller says goes through these helpers or follows the same rules,
so "121.9" always becomes "one two one point niner".
"""
import re

DIGIT_WORDS = {
    "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
    "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "niner",
}

PHONETIC = {
    "A": "Alpha", "B": "Bravo", "C": "Charlie", "D": "Delta", "E": "Echo",
    "F": "Foxtrot", "G": "Golf", "H": "Hotel", "I": "India", "J": "Juliett",
    "K": "Kilo", "L": "Lima", "M": "Mike", "N": "November", "O": "Oscar",
    "P": "Papa", "Q": "Quebec", "R": "Romeo", "S": "Sierra", "T": "Tango",
    "U": "Uniform", "V": "Victor", "W": "Whiskey", "X": "X-ray", "Y": "Yankee",
    "Z": "Zulu",
}


def digits(text: str) -> str:
    """'27' -> 'two seven'. Every digit is said on its own."""
    return " ".join(DIGIT_WORDS[d] for d in str(text) if d.isdigit())


def frequency(freq: str | float) -> str:
    """'121.9' -> 'one two one point niner'."""
    whole, _, decimal = f"{freq}".partition(".")
    spoken = digits(whole)
    if decimal:
        spoken += " point " + digits(decimal)
    return spoken


def altimeter(setting: float) -> str:
    """29.92 -> 'two niner niner two'."""
    return digits(f"{setting:.2f}".replace(".", ""))


def heading(degrees: int) -> str:
    """90 -> 'zero niner zero'."""
    return digits(f"{degrees:03d}")


def speed(knots: int) -> str:
    """8 -> 'eight', 12 -> 'one two'."""
    return digits(str(knots))


def wind(direction: int, knots: int, gusts: int | None = None) -> str:
    """'wind two six zero at eight' (or 'wind calm' under 3 knots)."""
    if knots < 3:
        return "wind calm"
    spoken = f"wind {heading(direction)} at {speed(knots)}"
    if gusts:
        spoken += f" gusts {speed(gusts)}"
    return spoken


def altitude(feet: int) -> str:
    """2500 -> 'two thousand five hundred', 1700 -> 'one thousand seven hundred'."""
    thousands, hundreds = divmod(int(feet), 1000)
    parts = []
    if thousands:
        parts.append(f"{digits(str(thousands))} thousand")
    if hundreds:
        parts.append(f"{DIGIT_WORDS[str(hundreds // 100)]} hundred")
    return " ".join(parts) or "zero"


def temperature(celsius: int) -> str:
    """15 -> 'one five', -5 -> 'minus five'."""
    sign = "minus " if celsius < 0 else ""
    return sign + digits(str(abs(celsius)))


def zulu_time(hhmm: str) -> str:
    """'1953' -> 'one niner five three Zulu'."""
    return f"{digits(hhmm)} Zulu"


def runway(number: str) -> str:
    """'27' -> 'runway two seven', '9' -> 'runway niner'."""
    return f"runway {digits(number)}"


# ---------- Call signs ----------

N_NUMBER = re.compile(
    r"^N(?:[1-9]\d{0,4}|[1-9]\d{0,3}[A-HJ-NP-Z]|[1-9]\d{0,2}[A-HJ-NP-Z]{2})$"
)


def valid_n_number(tail: str) -> bool:
    """FAA N-numbers: N + 1–5 characters, starts with 1–9, up to 2 trailing letters, no I or O."""
    return bool(N_NUMBER.match(tail.upper()))


def _spell(chars: str) -> str:
    words = []
    for c in chars.upper():
        if c.isdigit():
            # Call signs use 'Niner' too, written in Title Case.
            words.append(DIGIT_WORDS[c].capitalize())
        else:
            words.append(PHONETIC[c])
    return " ".join(words)


def callsign_full(aircraft_type: str, tail: str) -> str:
    """('Cessna', 'N12345') -> 'Cessna One Two Three Four Five'."""
    return f"{aircraft_type} {_spell(tail.upper().removeprefix('N'))}"


def callsign_abbrev(aircraft_type: str, tail: str) -> str:
    """('Cessna', 'N12345') -> 'Cessna Three Four Five' (type + last three characters)."""
    return f"{aircraft_type} {_spell(tail.upper().removeprefix('N')[-3:])}"


def callsign_display(aircraft_type: str, tail: str, abbreviated: bool = False) -> str:
    """For the written log: 'Cessna 12345' or 'Cessna 345'."""
    body = tail.upper().removeprefix("N")
    return f"{aircraft_type} {body[-3:] if abbreviated else body}"


# ---------- Safety net for model output ----------

def sanitize_spoken(text: str) -> str:
    """Spell out any digits the model accidentally left in spoken text.

    '121.9' -> 'one two one point niner', '27' -> 'two seven'. Text-to-speech would
    otherwise say "twenty-seven", which no controller says.
    """
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)  # 2,500 -> 2500
    text = re.sub(r"\d+\.\d+", lambda m: frequency(m.group()), text)
    text = re.sub(r"\d+", lambda m: digits(m.group()), text)
    return re.sub(r"\s{2,}", " ", text).strip()
