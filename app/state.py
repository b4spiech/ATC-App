"""Session state. The SERVER is the source of truth — the AI only proposes changes.

The phase machine below decides which changes are legal. If the AI proposes an illegal
jump (for example PARKED -> CLEARED_TO_LAND), the patch is rejected.
"""
import time
import uuid
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field

from app import phraseology as say
from app.atis import Atis


class Phase(StrEnum):
    PARKED = "PARKED"
    TAXI_REQUESTED = "TAXI_REQUESTED"        # taxi clearance issued, waiting for readback
    TAXIING = "TAXIING"
    HOLDING_SHORT_CROSSING = "HOLDING_SHORT_CROSSING"   # stopped before a runway the route crosses
    RUNUP = "RUNUP"
    HOLDING_SHORT = "HOLDING_SHORT"
    LINE_UP_AND_WAIT = "LINE_UP_AND_WAIT"
    CLEARED_FOR_TAKEOFF = "CLEARED_FOR_TAKEOFF"
    DEPARTING = "DEPARTING"
    CLOSED_TRAFFIC = "CLOSED_TRAFFIC"
    OUTBOUND_LEAVING = "OUTBOUND_LEAVING"
    INBOUND = "INBOUND"
    PATTERN_ENTRY = "PATTERN_ENTRY"
    DOWNWIND = "DOWNWIND"
    BASE = "BASE"
    FINAL = "FINAL"
    CLEARED_TO_LAND = "CLEARED_TO_LAND"
    LANDED_ROLLOUT = "LANDED_ROLLOUT"
    EXITED_RUNWAY = "EXITED_RUNWAY"
    TAXI_TO_PARKING = "TAXI_TO_PARKING"
    SHUTDOWN = "SHUTDOWN"


P = Phase
# Which phase can follow which. Staying in the same phase is always allowed.
ALLOWED: dict[Phase, set[Phase]] = {
    P.PARKED: {P.TAXI_REQUESTED, P.TAXIING},
    P.TAXI_REQUESTED: {P.TAXIING, P.PARKED},
    P.TAXIING: {P.RUNUP, P.HOLDING_SHORT, P.HOLDING_SHORT_CROSSING},
    P.HOLDING_SHORT_CROSSING: {P.TAXIING},
    P.RUNUP: {P.HOLDING_SHORT, P.TAXIING},
    P.HOLDING_SHORT: {P.LINE_UP_AND_WAIT, P.CLEARED_FOR_TAKEOFF, P.TAXIING},
    P.LINE_UP_AND_WAIT: {P.CLEARED_FOR_TAKEOFF, P.TAXIING},
    P.CLEARED_FOR_TAKEOFF: {P.DEPARTING, P.HOLDING_SHORT},
    P.DEPARTING: {P.CLOSED_TRAFFIC, P.OUTBOUND_LEAVING},
    P.CLOSED_TRAFFIC: {P.DOWNWIND, P.BASE, P.FINAL, P.CLEARED_TO_LAND},
    P.OUTBOUND_LEAVING: set(),
    P.INBOUND: {P.PATTERN_ENTRY, P.DOWNWIND, P.BASE, P.FINAL},
    P.PATTERN_ENTRY: {P.DOWNWIND, P.BASE, P.FINAL},
    P.DOWNWIND: {P.BASE, P.FINAL, P.CLEARED_TO_LAND},
    P.BASE: {P.FINAL, P.CLEARED_TO_LAND},
    P.FINAL: {P.CLEARED_TO_LAND, P.CLOSED_TRAFFIC},
    P.CLEARED_TO_LAND: {P.LANDED_ROLLOUT, P.CLOSED_TRAFFIC, P.DEPARTING},
    P.LANDED_ROLLOUT: {P.EXITED_RUNWAY},
    P.EXITED_RUNWAY: {P.TAXI_TO_PARKING},
    P.TAXI_TO_PARKING: {P.SHUTDOWN},
    P.SHUTDOWN: set(),
}

# Phases where the aircraft is in the air (talks to tower, not ground).
AIRBORNE = {P.DEPARTING, P.CLOSED_TRAFFIC, P.OUTBOUND_LEAVING, P.INBOUND, P.PATTERN_ENTRY,
            P.DOWNWIND, P.BASE, P.FINAL, P.CLEARED_TO_LAND}


# Only the world (the NEXT button) moves the airplane into these; the controller can't.
# (Leaving HOLDING_SHORT_CROSSING is also server-only: it happens when the pilot correctly
# reads back a crossing clearance. See engine.apply.)
WORLD_ONLY = {P.RUNUP, P.DEPARTING, P.HOLDING_SHORT_CROSSING,
              # Flying the pattern and landing: NEXT moves the airplane around it.
              P.CLOSED_TRAFFIC, P.DOWNWIND, P.BASE, P.FINAL, P.LANDED_ROLLOUT, P.EXITED_RUNWAY}

# The controller CAN set this one, but it's a clearance, not a place: the server records it
# as `cleared_to_land` and leaves the airplane on its pattern leg.
PATTERN_LEGS = {P.CLOSED_TRAFFIC, P.DOWNWIND, P.BASE, P.FINAL}


def can_transition(old: Phase, new: Phase) -> bool:
    return old == new or new in ALLOWED[old]


class Clearance(BaseModel):
    type: Literal["taxi", "hold_short", "line_up_and_wait", "takeoff", "crossing",
                  "frequency_change", "landing", "other"]
    runway: str | None = None
    route: list[str] = []
    hold_short: list[str] = []
    text: str = ""
    requires_readback: bool = False
    readback_ok: bool = False
    issued_by: str = ""


class Transmission(BaseModel):
    who: Literal["pilot", "controller", "system"]
    facility: str | None = None      # "ground", "tower", "atis"
    freq: str | None = None
    text: str
    t: float = Field(default_factory=time.time)


class Score(BaseModel):
    phraseology: int = 0
    readback: int = 0
    situational: int = 0
    transmissions: int = 0


class Radio(BaseModel):
    active_freq: str
    standby_freq: str


class Instruments(BaseModel):
    altimeter: float = 29.92          # Kollsman window, inches of mercury
    xpdr_code: str = "1200"           # transponder squawk code
    xpdr_mode: Literal["STBY", "ON", "ALT"] = "STBY"


class CallScore(BaseModel):
    """How the pilot did on the FIRST try of one kind of radio call."""
    call_type: str
    expected: list[str] = []
    missing: list[str] = []
    errors: list[str] = []
    pilot_text: str = ""


class Deduction(BaseModel):
    reason: str
    points: int


class SessionState(BaseModel):
    session_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    level_id: str
    mode: Literal["student", "checkride"] = "student"

    aircraft_type: str = "Cessna"
    tail_number: str = "N12345"
    callsign_abbreviated: bool = False      # has the CONTROLLER abbreviated it yet?
    callsign_confirmed: bool = False        # has the pilot made initial contact?
    contacted: list[str] = []               # facilities the pilot has talked to

    radio: Radio
    instruments: Instruments = Field(default_factory=Instruments)
    atis: Atis
    phase: Phase = Phase.PARKED
    position_text: str = ""
    controlling_facility: Literal["ground", "tower"] | None = None
    clearances: list[Clearance] = []
    pending_readback: Clearance | None = None
    crossing_runway: str | None = None     # runway we're holding short of, e.g. "18/36"
    crossings_done: list[str] = []         # runways crossed (or cleared to cross) so far
    atis_updated: bool = False             # has the mid-lesson ATIS update happened?
    cleared_to_land: bool = False
    old_atis_letters: list[str] = []
    history: list[Transmission] = []       # last 20, sent to the AI each turn
    transcript: list[Transmission] = []    # whole flight, for the debrief
    score: Score = Field(default_factory=Score)
    complete: bool = False
    rejected_patches: int = 0

    # Grading
    atis_listened: bool = False
    call_scores: dict[str, CallScore] = {}  # call type -> first attempt
    deductions: list[Deduction] = []
    checklist_misses: list[str] = []       # checklist items that blocked NEXT at least once
    grade: dict | None = None
    debrief: dict | None = None

    @property
    def callsign_full(self) -> str:
        return say.callsign_full(self.aircraft_type, self.tail_number)

    @property
    def callsign_abbrev(self) -> str:
        return say.callsign_abbrev(self.aircraft_type, self.tail_number)

    def log(self, who: str, text: str, facility: str | None = None, freq: str | None = None):
        t = Transmission(who=who, text=text, facility=facility, freq=freq)
        self.history.append(t)
        self.history = self.history[-20:]
        if len(self.transcript) < 300:
            self.transcript.append(t)

    def public(self) -> dict:
        """What the browser gets to see."""
        data = self.model_dump(mode="json", exclude={"transcript"})
        data["callsign_full"] = self.callsign_full
        data["callsign_abbrev"] = self.callsign_abbrev
        data["callsign_display"] = say.callsign_display(
            self.aircraft_type, self.tail_number, self.callsign_abbreviated)
        return data
