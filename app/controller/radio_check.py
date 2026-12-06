"""Radio checks: "Bad Brad Ground, Cessna 12345, radio check." -> "..., loud and clear."

Answered by the server, not the AI: instant (it's a mic test), always correct, and not
graded. US controllers answer in plain words; the FAA has no numbered readability scale, so
"loud and clear" is by far the most common. "Read you five" (the ICAO 1-5 readability
scale) is heard too, so it's in the mix now and then.
"""
import random
import re

from app import phraseology as say
from app.call_checks import check_element
from app.levels import Level
from app.state import SessionState

RADIO_CHECK = re.compile(
    r"\bradio\s*(?:check|chek|checks|checked|chuck|czech|tech)\b"
    r"|\bmic(?:rophone)?\s+check\b"
    r"|\bhow\s+(?:do\s+you\s+)?(?:hear|read)\s+(?:me|you)\b", re.I)

# (spoken, display). {cs}/{cs_d} = call sign, {fac} = facility. Weighted toward US usage.
REPLIES = [
    ("{cs}, {fac}, loud and clear.", "{cs_d}, {fac}, loud and clear."),
    ("{cs}, {fac}, loud and clear.", "{cs_d}, {fac}, loud and clear."),
    ("{cs}, loud and clear.", "{cs_d}, loud and clear."),
    ("{cs}, {fac}, read you loud and clear.", "{cs_d}, {fac}, read you loud and clear."),
    ("{cs}, reading you loud and clear.", "{cs_d}, reading you loud and clear."),
    ("{cs}, {fac}, read you five.", "{cs_d}, {fac}, read you five."),
]
NO_CALLSIGN = ("Station calling {fac}, read you loud and clear. Say call sign.",
               "Station calling {fac}, read you loud and clear. Say call sign.")


def is_radio_check(text: str) -> bool:
    return bool(RADIO_CHECK.search(text or ""))


def answer(state: SessionState, level: Level, facility: str, text: str,
           rng: random.Random | None = None) -> dict:
    rng = rng or random
    fac = level.airport.ground_name if facility == "ground" else level.airport.tower_name
    if check_element("call sign", text, "other", state, level):
        abbrev = state.callsign_abbreviated
        cs = state.callsign_abbrev if abbrev else state.callsign_full
        cs_d = say.callsign_display(state.aircraft_type, state.tail_number, abbrev)
        spoken, display = rng.choice(REPLIES)
        fix = []
    else:
        spoken, display = NO_CALLSIGN
        cs = cs_d = ""
        fix = ["Say who you are: \"Bad Brad Ground, " + state.callsign_full + ", radio check.\""]
    fmt = {"cs": cs, "cs_d": cs_d, "fac": fac}
    return {
        "respond": True, "facility": facility,
        "spoken_text": spoken.format(**fmt), "display_text": display.format(**fmt),
        "readback_eval": None,
        "instructor": {
            "summary": f"Radio check: {fac} hears you. Your mic and radio are working.",
            "went_well": ["Checking your radio before you need it is a good habit."] if not fix else [],
            "fix": fix,
            "example_call": (f"{fac}, {say.callsign_display(state.aircraft_type, state.tail_number, False)}, "
                             f"radio check — say: {fac}, {state.callsign_full}, radio check"),
            "next_hint": "Carry on with your next call. (Radio checks don't count toward your grade.)",
            "score_delta": None,
        },
    }
