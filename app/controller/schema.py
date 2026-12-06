"""The exact JSON shape the AI controller must answer with (structured output).

Every object forbids extra keys, and there are no number/length limits in the schema,
because the API's structured outputs require that. We check limits ourselves in engine.py.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewClearance(Strict):
    type: Literal["taxi", "hold_short", "line_up_and_wait", "takeoff", "crossing",
                  "frequency_change", "landing", "other"]
    runway: str | None
    route: list[str]
    hold_short: list[str]
    requires_readback: bool
    text: str


class StatePatch(Strict):
    phase: str | None
    position_text: str | None
    controlling_facility: Literal["ground", "tower"] | None
    new_clearance: NewClearance | None
    callsign_abbreviated: bool | None


class ReadbackEval(Strict):
    required: bool
    items_expected: list[str]
    items_heard: list[str]
    items_missing: list[str]
    correct: bool


class ScoreDelta(Strict):
    phraseology: int
    readback: int
    situational: int


class Instructor(Strict):
    summary: str
    went_well: list[str]
    fix: list[str]
    example_call: str
    next_hint: str
    score_delta: ScoreDelta


CallType = Literal["ground_taxi_request", "taxi_readback", "crossing_request",
                   "crossing_readback", "tower_departure_request", "takeoff_readback",
                   "downwind_report", "base_report", "landing_readback", "exit_readback",
                   "other"]


class Grading(Strict):
    call_type: CallType
    elements_expected: list[str]
    elements_missing: list[str]
    errors: list[str]


class ControllerResponse(Strict):
    pilot_understood: str     # the pilot's call with speech-to-text errors fixed (see prompt)
    respond: bool
    facility: Literal["ground", "tower"]
    spoken_text: str
    display_text: str
    state_patch: StatePatch
    readback_eval: ReadbackEval
    grading: Grading
    instructor: Instructor
