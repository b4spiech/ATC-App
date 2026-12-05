"""Levels (scenarios). Each level picks an airport layout, a starting spot and goals.

`next_steps` is what the NEXT button does in each phase: it moves the airplane in the
"real world" (there's no flight simulator). It never talks on the radio for you.
"""
from pydantic import BaseModel

from app.airport import LEVEL_1_AIRPORT, Airport
from app.state import Phase


class NextStep(BaseModel):
    to: Phase
    message: str          # what the student sees, "{rwy}" is replaced with the active runway
    position: str
    completes_level: bool = False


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
        "Switch to Bad Brad Tower on 118.7 and say you're ready for departure",
        "Read back your takeoff clearance and take off",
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
