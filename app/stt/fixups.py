"""Fix words speech-to-text commonly gets wrong on aviation radio calls.

Speech recognizers don't know "Cessna" or "Bad Brad", so they hear "Tesla 12345", "Sesna",
"session one two three", "bad bread ground"... We fix a word only where it can only be the
aircraft type (right before the call sign's numbers/letters) or the airport name (right
before "Ground"/"Tower"), and only if it SOUNDS close. So "runway 27" or "taxi via Alpha"
are never touched.
"""
import logging
import re
from difflib import SequenceMatcher

from app import phraseology as say

log = logging.getLogger("atc.stt")

NUMBER_WORDS = {"zero", "oh", "one", "two", "to", "too", "three", "tree", "four", "for", "five",
                "fife", "six", "seven", "eight", "nine", "niner", "november"}
PHONETIC_WORDS = {w.lower() for w in say.PHONETIC.values()} | {"alfa", "juliet"}
# Words that legitimately come right before numbers or phonetic letters on the radio.
KEEP = {"runway", "runways", "information", "via", "altimeter", "squawk", "heading", "point",
        "taxi", "wind", "at", "and", "with", "on", "cross", "of", "short", "frequency",
        "contact", "number", "the", "a", "is", "ground", "tower", "atis", "say", "maintain",
        "climb", "descend", "left", "right", "traffic", "miles", "mile", "feet", "foot",
        "hundred", "thousand", "gusts", "visibility", "temperature", "dew", "time", "zulu",
        "i", "we", "it", "you", "my", "this", "that", "here", "there", "now", "but", "or"}
LIKE = 0.6   # how close it must sound (0..1)
HOLD_SHORT_HEARD = re.compile(r"\b(?:holds?|hole|whole|old|hope)\s+(?:short|shorts|shirt|shore|sure)\b"
                              r"|\bhold\s+(?:shorts|shirt|shore|sure)\b", re.I)
# Mishearings that don't sound close by our rough key but come up a lot.
KNOWN = {"cessna": {"jessner", "jessna", "sensor", "censor", "chester", "texture", "fesna",
                    "tessa", "tesna", "vessna", "sessa", "zesna", "sasna", "cassna", "sezna",
                    "says", "sex", "cess", "cessna's", "cessnas", "seaside", "c"}}


def _key(word: str) -> str:
    """A rough sound key: 'Cessna' and 'Sesna' come out the same."""
    w = re.sub(r"[^a-z]", "", word.lower())
    w = re.sub(r"c(?=[eiy])", "s", w)
    w = w.replace("ck", "k").replace("ph", "f").replace("z", "s").replace("x", "ks")
    w = re.sub(r"(.)\1+", r"\1", w)                  # double letters
    w = re.sub(r"(?<=.)[aeiouy]+(?=.)", lambda m: m.group()[0], w)  # long vowel runs
    return w.removesuffix("s") if len(w) > 4 else w


def _like(a: str, b: str) -> float:
    return SequenceMatcher(None, _key(a), _key(b)).ratio()


def _is_callsign_start(tok: str) -> bool:
    t = tok.lower().strip(",.")
    return bool(re.fullmatch(r"n?\d[\da-z]*", t)) or t in NUMBER_WORDS or t in PHONETIC_WORDS


def fix_transcript(text: str, aircraft_type: str, airport_short: str = "Bad Brad") -> str:
    """Return the text with the aircraft type and airport name repaired."""
    if not text:
        return text
    # "Sessna345" -> "Sessna 345"
    toks = re.sub(r"\b([A-Za-z]{3,})(\d)", r"\1 \2", text).split()
    out: list[str] = []
    i = 0
    while i < len(toks):
        done = False
        # Aircraft type: 1-2 words right before the call sign ("Tesla 12345", "says na 345").
        for n in (2, 1):
            if i + n >= len(toks) or not _is_callsign_start(toks[i + n]):
                continue
            words = [w.strip(",.").lower() for w in toks[i:i + n]]
            if any(w in KEEP or w in NUMBER_WORDS or w in PHONETIC_WORDS
                   or any(ch.isdigit() for ch in w) for w in words):
                continue
            if n > 1 and aircraft_type.lower() in words:   # already right: "18 Cessna 345"
                continue
            if words == [aircraft_type.lower()]:
                break
            known = KNOWN.get(aircraft_type.lower(), set())
            if _like("".join(words), aircraft_type) >= LIKE or (n == 1 and words[0] in known):
                trail = toks[i + n - 1][len(toks[i + n - 1].rstrip(",.")):]
                out.append(aircraft_type + trail)
                i += n
                done = True
                break
        if done:
            continue
        # Airport name: the 2 words before "Ground"/"Tower" ("bad bread ground").
        if i + 2 < len(toks) and toks[i + 2].strip(",.").lower() in ("ground", "tower"):
            pair = " ".join(toks[i:i + 2])
            if pair.lower() != airport_short.lower() and _like(pair, airport_short) >= 0.7:
                out.append(airport_short)
                i += 2
                continue
        out.append(toks[i])
        i += 1
    fixed = " ".join(out)
    fixed = HOLD_SHORT_HEARD.sub("hold short", fixed)
    if fixed != text:
        log.info("transcript fixed: %r -> %r", text, fixed)
    return fixed
