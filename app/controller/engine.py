"""One radio exchange: pilot text in -> controller reply + instructor feedback + new state.

The AI proposes, the server decides: anything illegal is rejected and the AI gets one
retry. If it fails twice, the controller just says "say again" (which is also what a real
controller does when something doesn't make sense).
"""
import json
import logging
import re
import time

import anthropic

from app import phraseology as say
from app.airport import normalize_freq
from app.call_checks import fix_grading
from app.stt.fixups import _numbers
from app.config import get_settings
from app.controller import radio_check
from app.controller.prompt import system_prompt, turn_context
from app.controller.schema import ControllerResponse
from app.levels import Level
from app.state import (PATTERN_LEGS, WORLD_ONLY, CallScore, Clearance, Deduction, Phase, SessionState,
                       can_transition)

log = logging.getLogger("atc.engine")

_client: anthropic.Anthropic | None = None


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        key = get_settings().anthropic_api_key or None  # None -> SDK reads the environment
        _client = anthropic.Anthropic(api_key=key)
    return _client


class PatchRejected(Exception):
    pass


def _no_reply(state: SessionState, text: str, freq: str, note: str, hint: str) -> dict:
    return {
        "pilot_transcript": text,
        "respond": False,
        "facility": None,
        "spoken_text": "",
        "display_text": "",
        "instructor": {"summary": note, "went_well": [], "fix": [], "example_call": "",
                       "next_hint": hint, "score_delta": None},
        "readback_eval": None,
    }


def _say_again(state: SessionState, level: Level, facility: str, known_caller: bool) -> dict:
    name = level.airport.ground_name if facility == "ground" else level.airport.tower_name
    if known_caller:
        cs_spoken = state.callsign_abbrev if state.callsign_abbreviated else state.callsign_full
        cs_display = say.callsign_display(state.aircraft_type, state.tail_number,
                                          state.callsign_abbreviated)
        spoken, display = f"{cs_spoken}, say again.", f"{cs_display}, say again."
    else:
        spoken = display = f"Station calling {name}, say again."
    return {"respond": True, "facility": facility, "spoken_text": spoken,
            "display_text": display, "instructor": {
                "summary": "The controller couldn't understand that transmission.",
                "went_well": [], "fix": ["Speak clearly: who you're calling, who you are, "
                                         "where you are, what you want."],
                "example_call": "", "next_hint": "Try the call again.", "score_delta": None},
            "readback_eval": None}


_WORD_DIGIT = {w: d for d, w in say.DIGIT_WORDS.items()} | {"nine": "9"}
_RWY_SPOKEN = re.compile(r"\brunways?\s+((?:(?:zero|one|two|three|four|five|six|seven|eight|"
                         r"niner|nine)\b\s*){1,2})", re.I)
_RWY_DISPLAY = re.compile(r"\brunways?\s+(\d{1,2})\b", re.I)


def runways_named(text: str) -> set[str]:
    """Runway numbers in a transmission: 'runway two seven' / 'Runway 27' -> {'27'}."""
    found = {m.group(1).lstrip("0") for m in _RWY_DISPLAY.finditer(text)}
    for m in _RWY_SPOKEN.finditer(text):
        found.add("".join(_WORD_DIGIT[w.lower()] for w in m.group(1).split()).lstrip("0"))
    return found


def _has_phrase(text: str, phrase: str) -> bool:
    from app.call_checks import _has
    return _has(text, phrase)


def usable_runways(state: SessionState, level: Level) -> set[str]:
    """The only runways the controller may name: the active one, and any the route crosses."""
    active = state.atis.active_runway
    crossed = [end for r in level.route_crossings.get(active, []) for end in r.split("/")]
    return {active, *crossed}


def validate(resp: ControllerResponse, state: SessionState, facility: str,
             level: Level | None = None) -> None:
    """Raise PatchRejected with a reason the model can fix."""
    patch = resp.state_patch
    if level is not None:
        # The radio, the map and NEXT must all agree on the runway: the ATIS one.
        active = state.atis.active_runway
        allowed = usable_runways(state, level)
        named = runways_named(resp.spoken_text) | runways_named(resp.display_text)
        c = patch.new_clearance
        if c and c.runway and c.type in ("taxi", "takeoff", "line_up_and_wait") \
                and c.runway.lstrip("0") != active:
            named.add(c.runway.lstrip("0"))
        # Pilot didn't say the current ATIS letter: the taxi clearance must give the wind and
        # altimeter (AIM 4-3-14), or they'd take off on a wrong altimeter setting.
        pilot_text = state.history[-1].text if state.history else ""
        c = patch.new_clearance
        if (facility == "ground" and c and c.type == "taxi"
                and not _has_phrase(pilot_text, f"information {state.atis.letter}")):
            low = resp.spoken_text.lower()
            if "wind" not in low or "altimeter" not in low:
                raise PatchRejected(
                    "The pilot did not report the current ATIS letter, so the taxi clearance "
                    "must include the wind and altimeter: \"..., runway "
                    f"{say.digits(active)}, {say.wind(state.atis.wind_dir, state.atis.wind_kt, state.atis.gust_kt)}, "
                    f"altimeter {say.altimeter(state.atis.altimeter)}, taxi via Alpha.\"")
        bad = sorted(named - allowed)
        if bad:
            raise PatchRejected(
                f"You named runway {', '.join(bad)}, but the active runway is {active} "
                f"(ATIS). Use only runway {active}"
                + (f" (and the crossing runway {', '.join(sorted(allowed - {active}))})"
                   if allowed - {active} else "")
                + ". If the pilot asked for another runway, don't name it: say \"unable\" "
                f"and assign runway {active}.")
    if patch.phase is not None:
        try:
            new = Phase(patch.phase)
        except ValueError:
            raise PatchRejected(f"'{patch.phase}' is not a valid phase.")
        if not can_transition(state.phase, new):
            raise PatchRejected(
                f"Illegal phase change {state.phase.value} -> {new.value}. "
                f"Allowed from {state.phase.value}: stay, or one of the allowed_next_phases.")
        if new == Phase.CLEARED_FOR_TAKEOFF and facility != "tower":
            raise PatchRejected("Only tower can clear an aircraft for takeoff.")
        if new == Phase.CLEARED_TO_LAND and facility != "tower":
            raise PatchRejected("Only tower can clear an aircraft to land.")
    if resp.respond and not resp.spoken_text.strip():
        raise PatchRejected("respond is true but spoken_text is empty.")
    rb = resp.readback_eval
    if rb.required and not rb.correct and not resp.respond:
        raise PatchRejected("The readback was required and incorrect/incomplete, "
                            "so the controller must respond (correct it or ask for readback).")


def apply(resp: ControllerResponse, state: SessionState, facility: str, level: Level) -> None:
    first_call = not state.contacted        # the flight's first call to any controller
    patch = resp.state_patch
    c = patch.new_clearance
    if patch.phase == Phase.CLEARED_TO_LAND.value or (
            c and c.type == "landing" and state.phase in PATTERN_LEGS):
        state.cleared_to_land = True          # a clearance; the airplane stays on its leg
    elif patch.phase and Phase(patch.phase) not in WORLD_ONLY \
            and state.phase != Phase.HOLDING_SHORT_CROSSING:   # only a crossing readback frees it
        state.phase = Phase(patch.phase)
    if patch.position_text:
        state.position_text = patch.position_text
    if patch.controlling_facility:
        state.controlling_facility = patch.controlling_facility
    if patch.callsign_abbreviated or _used_abbreviation(resp, state):
        state.callsign_abbreviated = True

    rb = resp.readback_eval
    if state.pending_readback and rb.required and rb.correct:
        confirmed = state.pending_readback
        confirmed.readback_ok = True
        state.pending_readback = None
        if is_crossing(confirmed):
            _crossed(state, level, confirmed)

    if patch.new_clearance:
        c = patch.new_clearance
        clearance = Clearance(type=c.type, runway=c.runway, route=c.route,
                              hold_short=c.hold_short, text=c.text,
                              requires_readback=c.requires_readback, issued_by=facility)
        if is_crossing(clearance):
            clearance.requires_readback = True    # runway crossings are always read back
        state.clearances.append(clearance)
        if clearance.requires_readback:
            state.pending_readback = clearance

    if facility not in state.contacted:
        state.contacted.append(facility)
    state.callsign_confirmed = True

    g = resp.grading
    if g.call_type != "other" and g.call_type not in state.call_scores:
        # Only the FIRST try counts toward the grade (like a checkride).
        pilot_text = state.history[-1].text if state.history else ""
        missing, errors = fix_grading(g.elements_expected, g.elements_missing, g.errors,
                                      pilot_text, g.call_type, state, level, initial=first_call)
        state.call_scores[g.call_type] = CallScore(
            call_type=g.call_type, expected=g.elements_expected, missing=missing,
            errors=errors, pilot_text=pilot_text)

    d = resp.instructor.score_delta
    clamp = lambda v: max(-2, min(2, v))  # noqa: E731
    state.score.phraseology += clamp(d.phraseology)
    state.score.readback += clamp(d.readback)
    state.score.situational += clamp(d.situational)


def _used_abbreviation(resp: ControllerResponse, state: SessionState) -> bool:
    """The controller said the short call sign ("Cessna 345") even if it didn't flag it."""
    tail = state.tail_number.removeprefix("N")
    if len(tail) <= 3 or not resp.respond:
        return False
    short = f"{state.aircraft_type} {tail[-3:]}".lower()
    full = f"{state.aircraft_type} {tail}".lower()
    text = resp.display_text.lower()
    return short in text.replace(full, "")


def _understood(heard: str, understood: str) -> str:
    """Use the AI's cleaned-up version of a spoken call, unless it looks like it changed
    what the pilot actually said (a different runway, or a lot more words)."""
    u = understood.strip()
    if not u or len(u) > len(heard) * 1.5 + 30:
        return heard
    if runways_named(heard) and runways_named(u) != runways_named(heard):
        return heard
    if len(_numbers(u)) < len(_numbers(heard)):       # it dropped a number: keep what was heard
        return heard
    return u


def is_crossing(c: Clearance) -> bool:
    return c.type == "crossing" or " cross runway" in f" {c.text.lower()}"


def _crossed(state: SessionState, level: Level, c: Clearance) -> None:
    """A crossing clearance was read back correctly: the airplane may cross."""
    rwy = state.atis.active_runway
    todo = [r for r in level.route_crossings.get(rwy, []) if r not in state.crossings_done]
    target = state.crossing_runway or next(
        (r for r in todo if c.runway and c.runway in r.split("/")), todo[0] if todo else None)
    if target and target not in state.crossings_done:
        state.crossings_done.append(target)
    if state.phase == Phase.HOLDING_SHORT_CROSSING:
        state.phase = Phase.TAXIING
        state.position_text = (f"Crossed Runway {target.split('/')[0]}, taxiing on Alpha to "
                               f"Runway {rwy}" if target else state.position_text)
    state.crossing_runway = None


def ask_model(state: SessionState, level: Level, facility: str, freq: str, text: str,
              retry_error: str | None = None,
              spoken: bool = False) -> tuple[ControllerResponse | None, dict]:
    s = get_settings()
    t0 = time.perf_counter()
    response = client().messages.parse(
        model=s.anthropic_model,
        max_tokens=8000,
        system=[{"type": "text", "text": system_prompt(level.id),
                 "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user",
                   "content": turn_context(state, level, facility, freq, text, retry_error,
                                          spoken)}],
        output_config={"effort": s.anthropic_effort},
        output_format=ControllerResponse,
        thinking={"type": s.anthropic_thinking},
    )
    u = response.usage
    usage = {
        "llm_ms": round((time.perf_counter() - t0) * 1000),
        "input_tokens": u.input_tokens,
        "cache_read": u.cache_read_input_tokens,
        "cache_write": u.cache_creation_input_tokens,
        "output_tokens": u.output_tokens,
        "stop_reason": response.stop_reason,
    }
    log.info("llm session=%s %s", state.session_id[:8], json.dumps(usage))
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        return None, usage
    return response.parsed_output, usage


def handle_transmission(state: SessionState, level: Level, freq: str, text: str,
                        spoken: bool = False) -> dict:
    """spoken=True: the text came from speech-to-text, so the AI may repair misheard words."""
    t_start = time.perf_counter()
    freq = normalize_freq(freq)
    text = (text or "").strip()
    facility = level.airport.facility_for(freq)
    state.score.transmissions += 1
    state.log("pilot", text, facility=facility, freq=freq)

    check = radio_check.is_radio_check(text)
    if facility in ("atis", None) and not check:   # a radio check costs nothing anywhere
        state.deductions.append(Deduction(
            reason=f"Transmitted on {freq}, where no controller is listening", points=-3))
    if facility == "atis":
        result = _no_reply(state, text, freq,
                           "You transmitted on the ATIS frequency. ATIS is a recording — "
                           "it can't hear you, so nobody answers.",
                           f"Switch to Ground ({level.airport.frequencies.ground}) "
                           "or Tower to talk to a controller.")
    elif facility is None:
        result = _no_reply(state, text, freq,
                           f"Nobody is listening on {freq}. You heard silence — that's a clue "
                           "you're on the wrong frequency.",
                           f"Ground is {level.airport.frequencies.ground}, "
                           f"Tower is {level.airport.frequencies.tower}.")
    elif check:
        result = radio_check.answer(state, level, facility, text)
    elif sum(ch.isalpha() for ch in text) < 3:
        state.deductions.append(Deduction(reason="Unreadable or empty transmission", points=-1))
        result = _say_again(state, level, facility, known_caller=False)
    else:
        result = _run_model(state, level, facility, freq, text, spoken)

    result.setdefault("pilot_transcript", text)
    if result.get("respond") and result.get("display_text"):
        state.log("controller", result["display_text"], facility=result["facility"], freq=freq)
    result["latency_ms"] = {**result.get("latency_ms", {}),
                            "total": round((time.perf_counter() - t_start) * 1000)}
    result["state"] = state.public()
    return result


def _run_model(state: SessionState, level: Level, facility: str, freq: str, text: str,
               spoken: bool = False) -> dict:
    error = None
    usage_all = []
    for attempt in range(2):
        try:
            resp, usage = ask_model(state, level, facility, freq, text, retry_error=error,
                                    spoken=spoken)
        except anthropic.APIError as e:
            log.error("Anthropic API error: %s", e)
            out = _say_again(state, level, facility, known_caller=True)
            out["instructor"]["summary"] = f"(Server problem talking to the AI: {type(e).__name__})"
            return out
        usage_all.append(usage)
        if resp is None:
            error = f"The response did not complete (stop_reason={usage['stop_reason']})."
            continue
        resp.facility = facility  # you can only be answered by whoever owns this frequency
        resp.spoken_text = say.sanitize_spoken(resp.spoken_text)
        try:
            validate(resp, state, facility, level)
        except PatchRejected as e:
            state.rejected_patches += 1
            log.warning("patch rejected (attempt %d): %s", attempt + 1, e)
            error = str(e)
            continue
        understood = _understood(text, resp.pilot_understood) if spoken else text
        if understood != text:
            state.history[-1].text = understood     # the transcript and grading use it too
        apply(resp, state, facility, level)
        out = resp.model_dump()
        out["pilot_transcript"] = understood
        if understood != text:
            out["heard_as"] = text
        out["latency_ms"] = {"llm": sum(u["llm_ms"] for u in usage_all)}
        out["usage"] = usage_all
        return out

    out = _say_again(state, level, facility, known_caller=True)
    out["usage"] = usage_all
    out["latency_ms"] = {"llm": sum(u["llm_ms"] for u in usage_all)}
    return out
