"""Words to steer speech-to-text toward aviation radio talk (spec section 7)."""
from app import phraseology as say
from app.levels import Level
from app.state import SessionState

PHONETIC = list(say.PHONETIC.values())


def stt_prompt(state: SessionState, level: Level) -> tuple[str, list[str]]:
    a = level.airport
    abbrev = say.callsign_abbrev(state.aircraft_type, state.tail_number)
    tail = state.tail_number.removeprefix("N")
    runways = [f"runway {say.digits(e)}" for e in a.runway_ends()]
    keywords = [
        state.callsign_full, abbrev, f"November {say.callsign_full('', state.tail_number).strip()}",
        a.ground_name, a.tower_name, a.name, f"information {state.atis.letter}",
        *runways, "Alpha", "Bravo", "Charlie", "niner", "wilco", "roger", "affirmative",
        "negative", "unable", "radio check", "loud and clear", "hold short", "hold short of runway", "cross runway",
        "holding short", "request to cross", "now current", "closed traffic",
        "left closed traffic", "remain in the pattern", "midfield left downwind", "left base",
        "full stop", "cleared to land", "turn right at the end", "ground point niner", "line up and wait", "cleared for takeoff",
        "ready for departure", "touch-and-go", "the option", "downwind", "base", "final",
        "midfield", "VFR departure", "squawk", "altimeter",
        *[p.name for p in a.reporting_points],
    ]
    prompt = (
        f"Student pilot radio call to {a.ground_name} or {a.tower_name}. "
        f"Call sign {state.callsign_full} ({state.aircraft_type} {tail}). "
        f"ATIS information {state.atis.letter}. Runways {', '.join(a.runway_ends())}. "
        "Numbers are spoken digit by digit, nine is 'niner'. Phonetic alphabet: "
        + ", ".join(PHONETIC) + "."
    )
    return prompt, keywords
