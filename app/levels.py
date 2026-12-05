"""Levels (scenarios). Each level picks an airport layout, a starting spot and goals.

`next_steps` is what the NEXT button does in each phase: it moves the airplane in the
"real world" (there's no flight simulator). It never talks on the radio for you.
"""
from typing import Literal

from pydantic import BaseModel

from app.airport import LEVEL_1_AIRPORT, Airport
from app.state import Phase


class NextStep(BaseModel):
    to: Phase
    message: str          # what the student sees, "{rwy}" is replaced with the active runway
    position: str
    completes_level: bool = False


class RubricItem(BaseModel):
    """One graded item. 'call' items are scored from the pilot's FIRST try of that call."""
    id: str                # for 'call' items: the call type (see controller/schema.py)
    label: str
    points: int
    kind: Literal["call", "atis", "checklist"]


# Checklist items NEXT can check before moving the airplane.
CHECKLIST_LABELS = {
    "altimeter": "Altimeter set to the current ATIS setting",
    "transponder": "Transponder set to 1200 and ALT",
}


class Level(BaseModel):
    id: str
    number: int
    title: str
    summary: str
    airport: Airport
    start_phase: Phase
    start_position: str
    start_active_freq: str
    start_standby_freq: str
    goals: list[str]
    next_steps: dict[Phase, NextStep]
    blocked_next: dict[Phase, str]   # why NEXT does nothing in this phase
    checklists: dict[Phase, list[str]] = {}   # NEXT from this phase requires these items
    rubric: list[RubricItem]
    pass_percent: int = 95
    requires: str | None = None      # level that must be passed first


LEVEL_1 = Level(
    id="level-1",
    number=1,
    title="First Taxi and Takeoff",
    summary=(
        "You're parked at Bad Brad Aviation. Get the ATIS, call Ground for taxi, read back "
        "your clearance, taxi to the runway, then call Tower and take off. "
        "This airport has one runway (9/27) and one taxiway (Alpha)."
    ),
    airport=LEVEL_1_AIRPORT,
    start_phase=Phase.PARKED,
    start_position="Parked at Bad Brad Aviation (the FBO ramp), engine running",
    start_active_freq="127.65",
    start_standby_freq="121.9",
    goals=[
        "Listen to the ATIS on 127.65 and note the letter",
        "Call Bad Brad Ground on 121.9 and request taxi for a VFR departure",
        "Read back the runway and taxi route",
        "Taxi to the run-up area and the hold-short line",
        "Set the altimeter to the ATIS setting during the run-up",
        "Set the transponder to 1200 and ALT before takeoff",
        "Switch to Bad Brad Tower on 118.7 and say you're ready for departure",
        "Read back your takeoff clearance and take off",
    ],
    checklists={
        Phase.RUNUP: ["altimeter"],
        Phase.CLEARED_FOR_TAKEOFF: ["altimeter", "transponder"],
    },
    rubric=[
        RubricItem(id="atis", label="Listened to the ATIS before calling", points=5, kind="atis"),
        RubricItem(id="ground_taxi_request", label="Initial call to Ground", points=25, kind="call"),
        RubricItem(id="taxi_readback", label="Taxi clearance readback", points=20, kind="call"),
        RubricItem(id="altimeter", label=CHECKLIST_LABELS["altimeter"], points=10, kind="checklist"),
        RubricItem(id="transponder", label=CHECKLIST_LABELS["transponder"], points=10, kind="checklist"),
        RubricItem(id="tower_departure_request", label="Ready-for-departure call to Tower",
                   points=20, kind="call"),
        RubricItem(id="takeoff_readback", label="Takeoff clearance readback", points=10, kind="call"),
    ],
    next_steps={
        Phase.TAXIING: NextStep(
            to=Phase.RUNUP,
            message="You taxi along Alpha and pull into the run-up area next to Runway {rwy}. "
                    "Do your engine run-up and before-takeoff checklist.",
            position="Run-up area, Runway {rwy}",
        ),
        Phase.RUNUP: NextStep(
            to=Phase.HOLDING_SHORT,
            message="Run-up complete. You roll up to the hold-short line for Runway {rwy} on "
                    "Alpha and stop. Think about who you need to talk to now.",
            position="Holding short Runway {rwy} at Alpha",
        ),
        Phase.CLEARED_FOR_TAKEOFF: NextStep(
            to=Phase.DEPARTING,
            message="Full power... airspeed alive... rotate! You're airborne off Runway {rwy}. "
                    "Level 1 complete!",
            position="Airborne, climbing out from Runway {rwy}",
            completes_level=True,
        ),
    },
    blocked_next={
        Phase.PARKED: "You can't move yet — you need a taxi clearance from Ground first.",
        Phase.TAXI_REQUESTED: "Ground gave you a clearance. Read it back before you taxi.",
        Phase.HOLDING_SHORT: "You're at the hold-short line. You need Tower's clearance to go further.",
        Phase.LINE_UP_AND_WAIT: "You're lined up on the runway. Wait for your takeoff clearance.",
    },
)

LEVELS: dict[str, Level] = {LEVEL_1.id: LEVEL_1}
