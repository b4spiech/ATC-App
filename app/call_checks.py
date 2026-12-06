"""Exact checks for call elements the server can verify itself.

The AI judges most of a call, but simple facts (did they say "Bad Brad Tower"? their call
sign? the ATIS letter?) are checked here so the grade is fair and consistent.
"""
import re

from app import phraseology as say
from app.levels import Level
from app.state import SessionState


# Ways speech-to-text writes "hold short". ("holding short" is a position report: kept.)
HOLD_SHORT_HEARD = re.compile(r"\b(?:holds?|hole|whole|old|hope)\s+(?:short|shorts|shirt|shore|sure)\b")


def normalize(text: str) -> str:
    """'Cessna 12345, Runway 9' -> 'cessna one two three four five runway niner'."""
    t = text.lower()
    t = re.sub(r"\d", lambda m: " " + say.DIGIT_WORDS[m.group()] + " ", t)
    t = re.sub(r"[^a-z ]", " ", t)
    t = re.sub(r"\bnine\b", "niner", t)
    t = re.sub(r"\bnovember\b", "", t)
    t = HOLD_SHORT_HEARD.sub("hold short", t)    # "holds short", "hold shirt"... (speech-to-text)
    t = re.sub(r"\beighteen\b", "one eight", t)
    t = re.sub(r"\btwenty seven\b", "two seven", t)
    t = re.sub(r"\bthirty six\b", "three six", t)
    return re.sub(r"\s+", " ", t).strip()


def _has(text: str, phrase: str) -> bool:
    return f" {normalize(phrase)} " in f" {normalize(text)} "


def check_element(element: str, text: str, call_type: str, state: SessionState,
                  level: Level, initial: bool = True) -> bool | None:
    """True/False if this element can be checked exactly, None if the AI should decide.

    initial = this is the pilot's first call of the flight. Only that call must use the FULL
    call sign; after it, any recognizable form counts ("345", "Cessna 345", "12345",
    "November 12345"), with or without the aircraft type."""
    e = element.lower()
    tail_words = normalize(state.tail_number.removeprefix("N"))
    full = [state.callsign_full, f"{state.aircraft_type} {tail_words}", tail_words]
    abbrev = [state.callsign_abbrev]
    if not initial:
        bare = lambda cs: cs.split(" ", 1)[1] if " " in cs else cs  # noqa: E731  (drop the type)
        abbrev += [bare(state.callsign_full), bare(state.callsign_abbrev),
                   normalize(state.tail_number.removeprefix("N")[-3:])]
        if e == "full call sign":
            e = "call sign"
    if e == "facility name":
        name = level.airport.tower_name if call_type.startswith("tower") else level.airport.ground_name
        return _has(text, name)
    if e == "full call sign":
        return any(_has(text, c) for c in full)
    if e == "call sign":
        return any(_has(text, c) for c in full + abbrev)
    if e in ("atis letter", "current atis letter"):
        return _has(text, f"information {state.atis.letter}") or _has(text, state.atis.letter)
    if e == "runway":
        return _has(text, f"runway {say.digits(state.atis.active_runway)}")
    if e.startswith("position (") and "downwind" in e:
        return _has(text, "downwind")
    if e.startswith("position (") and "base" in e:
        return _has(text, "base")
    if e == "cleared to land":
        return _has(text, "cleared to land")
    crossing = _crossing_ends(state, level)
    if crossing and e.startswith("hold short"):
        return _has(text, "hold short") and any(_has(text, say.digits(x)) for x in crossing)
    if crossing and e.startswith("cross runway"):
        return _has(text, "cross") and any(_has(text, say.digits(x)) for x in crossing)
    return None


def _crossing_ends(state: SessionState, level: Level) -> list[str]:
    """Runway ends ('18', '36') of the runways this taxi route crosses."""
    runways = level.route_crossings.get(state.atis.active_runway, [])
    return [end for r in runways for end in r.split("/")]


OMISSION_WORDS = re.compile(r"\b(missing|omit|omitted|did not say|didn't say|left out|forgot|"
                            r"without|no (facility|call sign|atis|runway))\b", re.I)


def fix_grading(expected: list[str], missing: list[str], errors: list[str], text: str,
                call_type: str, state: SessionState, level: Level,
                initial: bool = True) -> tuple[list[str], list[str]]:
    """Correct the AI's missing list with exact checks; drop 'errors' that are just omissions
    (those already cost points through the missing list). After the first call, call-sign
    style (no aircraft type, no "November", shortened early) is never an error."""
    fixed = []
    for element in expected:
        exact = check_element(element, text, call_type, state, level, initial)
        if exact is None:
            if element in missing:
                fixed.append(element)
        elif not exact:
            fixed.append(element)
    real_errors = [e for e in errors if not OMISSION_WORDS.search(e)]
    if not initial:
        style = re.compile(r"abbreviat|shorten|november|aircraft type|type of aircraft|"
                           + re.escape(state.aircraft_type.lower()), re.I)
        real_errors = [e for e in real_errors if not style.search(e)]
    return fixed, real_errors
