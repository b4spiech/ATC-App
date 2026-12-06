"""Levels (scenarios). Each level picks an airport layout, a starting spot and goals.

`next_steps` is what the NEXT button does in each phase: it moves the airplane in the
"real world" (there's no flight simulator). It never talks on the radio for you.
"""
from typing import Literal

from pydantic import BaseModel

from app.airport import LEVEL_1_AIRPORT, LEVEL_2_AIRPORT, LEVEL_3_AIRPORT, Airport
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
    # Runways the taxi route crosses, by departure runway: {"27": ["18/36"]}.
    route_crossings: dict[str, list[str]] = {}
    # A new ATIS comes out when NEXT moves the airplane into this phase.
    atis_update_on: Phase | None = None
    # Wind directions the ATIS may pick (None = any). Lets a level force the active runway.
    atis_wind_dirs: list[int] | None = None
    # Extra instructions for the controller at this level (added to the system prompt).
    controller_notes: str = ""
    # What tower tells you after landing, by runway: (spoken, display) without the call sign.
    after_landing: dict[str, tuple[str, str]] = {}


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

LEVEL_2 = Level(
    id="level-2",
    number=2,
    title="Crossing a Runway and a New ATIS",
    summary=(
        "Same trip, busier airport. A second runway (18/36) now crosses Taxiway Alpha between "
        "the ramp and Runway 27. Ground will tell you to hold short of it: read that back, "
        "stop at the line, and get a clearance to cross. During your run-up a new ATIS comes "
        "out with a new altimeter setting. Catch it, reset your altimeter, and tell Tower you "
        "have the new information."
    ),
    airport=LEVEL_2_AIRPORT,
    requires="level-1",
    start_phase=Phase.PARKED,
    start_position="Parked at Bad Brad Aviation (the FBO ramp), engine running",
    start_active_freq="127.65",
    start_standby_freq="121.9",
    goals=[
        "Listen to the ATIS and note the letter and altimeter",
        "Call Ground for taxi; read back the runway, route AND the hold short of Runway 18",
        "Taxi to Runway 18 and stop at the hold-short line (NEXT)",
        "Tell Ground you're holding short of Runway 18 and ask to cross",
        "Read back the crossing clearance, then taxi on to the run-up area",
        "Listen for the new ATIS during your run-up; set the NEW altimeter",
        "Set the transponder to 1200 and ALT",
        "Call Tower ready for departure with the NEW ATIS letter, then take off",
    ],
    route_crossings={"27": ["18/36"]},
    atis_update_on=Phase.RUNUP,
    atis_wind_dirs=[240, 250, 260, 270, 280, 290, 300],
    controller_notes=(
        "LEVEL 2 RULES (important):\n"
        "- Taxiing from Bad Brad Aviation to Runway 27 crosses Runway 18/36. Ground's taxi "
        "clearance MUST end with the hold short: \"Cessna One Two Three Four Five, runway two "
        "seven, taxi via Alpha, hold short of runway one eight.\" Put \"18\" in "
        "new_clearance.hold_short. A readback that leaves out the hold short is NOT correct: "
        "reply \"[call sign], read back hold short instructions.\" and keep the readback "
        "pending.\n"
        "- When the aircraft (phase HOLDING_SHORT_CROSSING) reports holding short of Runway 18 "
        "and asks to cross, clear it: \"[call sign], cross runway one eight, continue taxi via "
        "Alpha.\" with new_clearance type \"crossing\", runway \"18\", requires_readback "
        "true. If the pilot just reports holding short without asking, give the same "
        "clearance.\n"
        "- A crossing readback must include \"cross runway one eight\" and the call sign. "
        "If it doesn't, reply \"[call sign], read back crossing clearance.\"\n"
        "- Don't set the phase when a crossing is read back; the server moves the airplane.\n"
        "- The ATIS changes during the lesson. old_atis_letters in the context lists earlier "
        "letters. If the pilot reports an old letter to Tower, say \"Information [current "
        "letter] now current, altimeter [setting].\" before the clearance.\n"
    ),
    checklists={
        Phase.RUNUP: ["altimeter"],
        Phase.CLEARED_FOR_TAKEOFF: ["altimeter", "transponder"],
    },
    rubric=[
        RubricItem(id="atis", label="Listened to the ATIS before calling", points=5, kind="atis"),
        RubricItem(id="ground_taxi_request", label="Initial call to Ground", points=15, kind="call"),
        RubricItem(id="taxi_readback", label="Taxi clearance readback (with hold short)",
                   points=15, kind="call"),
        RubricItem(id="crossing_request", label="Holding short / request to cross Runway 18",
                   points=10, kind="call"),
        RubricItem(id="crossing_readback", label="Crossing clearance readback", points=10,
                   kind="call"),
        RubricItem(id="altimeter", label="Altimeter set to the NEW ATIS setting", points=10,
                   kind="checklist"),
        RubricItem(id="transponder", label=CHECKLIST_LABELS["transponder"], points=10,
                   kind="checklist"),
        RubricItem(id="tower_departure_request", label="Ready-for-departure call to Tower",
                   points=15, kind="call"),
        RubricItem(id="takeoff_readback", label="Takeoff clearance readback", points=10, kind="call"),
    ],
    next_steps={
        Phase.TAXIING: NextStep(
            to=Phase.RUNUP,
            message="You taxi along Alpha and pull into the run-up area next to Runway {rwy}. "
                    "Do your engine run-up and before-takeoff checklist.",
            position="Run-up area, Runway {rwy}",
        ),
        Phase.RUNUP: LEVEL_1.next_steps[Phase.RUNUP],
        Phase.CLEARED_FOR_TAKEOFF: NextStep(
            to=Phase.DEPARTING,
            message="Full power... airspeed alive... rotate! You're airborne off Runway {rwy}. "
                    "Level 2 complete!",
            position="Airborne, climbing out from Runway {rwy}",
            completes_level=True,
        ),
    },
    blocked_next={
        **LEVEL_1.blocked_next,
        Phase.HOLDING_SHORT_CROSSING: "You're holding short of Runway 18. Never cross a runway "
                                      "without a clearance — tell Ground where you are.",
    },
)

LEVEL_3 = Level(
    id="level-3",
    number=3,
    title="Fly the Pattern and Land",
    summary=(
        "You're holding short of Runway 27, run-up done. Take off, fly one lap of the left "
        "traffic pattern, and land. Tower wants to hear where you are: report midfield "
        "downwind, then base. Never land without a landing clearance. "
        "Pattern altitude is 1,700 ft."
    ),
    airport=LEVEL_3_AIRPORT,
    requires="level-2",
    start_phase=Phase.HOLDING_SHORT,
    start_position="Holding short Runway 27 at Alpha, run-up complete",
    start_active_freq="127.65",
    start_standby_freq="118.7",
    goals=[
        "Listen to the ATIS; set the altimeter and the transponder (1200, ALT)",
        "Call Tower: holding short Runway 27, ready for departure, request closed traffic",
        "Read back the takeoff clearance, including \"left closed traffic\"",
        "Fly upwind and crosswind (NEXT, NEXT)",
        "On downwind, report \"midfield left downwind, full stop\"",
        "Turn base (NEXT) and report \"left base\"",
        "Read back the landing clearance, then turn final and land (NEXT, NEXT)",
        "Read back Tower's exit instruction and clear the runway (NEXT)",
    ],
    atis_wind_dirs=[240, 250, 260, 270, 280, 290, 300],
    controller_notes=(
        "LEVEL 3 RULES (important): no other traffic.\n"
        "- The aircraft starts holding short of Runway 27; Tower is its FIRST contact. If the "
        "pilot doesn't say the ATIS letter, include the wind and altimeter in the takeoff "
        "clearance.\n"
        "- The pilot wants closed traffic and a full-stop landing. Takeoff clearance: "
        "\"Cessna One Two Three Four Five, Bad Brad Tower, runway two seven, cleared for "
        "takeoff, make left closed traffic, report midfield downwind.\"\n"
        "- When the pilot reports (midfield left) downwind: \"Cessna Three Four Five, report "
        "base.\" No landing clearance yet. If they forgot to say full stop or touch-and-go, "
        "the instructor notes it; on the radio you may ask \"say intentions\".\n"
        "- When the pilot reports left base: \"Cessna Three Four Five, runway two seven, "
        "cleared to land.\" and set phase CLEARED_TO_LAND.\n"
        "- If the pilot is on final (phase FINAL) without a landing clearance and calls, "
        "clear them to land.\n"
        "- If the pilot calls during upwind or crosswind, answer normally (e.g. \"roger\" "
        "type acknowledgement with the call sign only if needed), no landing clearance yet.\n"
        "- The exit instruction after landing comes from the server; a correct readback gets "
        "no reply.\n"
    ),
    after_landing={"27": ("turn right at the end, contact ground point niner",
                          "turn right at the end, contact Ground 121.9")},
    checklists={Phase.CLEARED_FOR_TAKEOFF: ["altimeter", "transponder"]},
    rubric=[
        RubricItem(id="atis", label="Listened to the ATIS before calling", points=5, kind="atis"),
        RubricItem(id="tower_departure_request", label="Ready-for-departure call (closed traffic)",
                   points=15, kind="call"),
        RubricItem(id="takeoff_readback", label="Takeoff clearance readback", points=15, kind="call"),
        RubricItem(id="altimeter", label=CHECKLIST_LABELS["altimeter"], points=10, kind="checklist"),
        RubricItem(id="transponder", label=CHECKLIST_LABELS["transponder"], points=10, kind="checklist"),
        RubricItem(id="downwind_report", label="Midfield downwind report", points=15, kind="call"),
        RubricItem(id="base_report", label="Base report", points=10, kind="call"),
        RubricItem(id="landing_readback", label="Landing clearance readback", points=15, kind="call"),
        RubricItem(id="exit_readback", label="Exit instruction readback", points=5, kind="call"),
    ],
    next_steps={
        Phase.CLEARED_FOR_TAKEOFF: NextStep(
            to=Phase.DEPARTING,
            message="Full power... airspeed alive... rotate! You're climbing straight out on "
                    "the upwind leg.",
            position="Upwind leg, climbing out from Runway {rwy}",
        ),
        Phase.DEPARTING: NextStep(
            to=Phase.CLOSED_TRAFFIC,
            message="Passing 1,200 ft you turn left onto the crosswind leg, still climbing to "
                    "pattern altitude (1,700 ft).",
            position="Left crosswind, Runway {rwy}",
        ),
        Phase.CLOSED_TRAFFIC: NextStep(
            to=Phase.DOWNWIND,
            message="Level at 1,700 ft, you turn left onto the downwind leg. You're abeam "
                    "midfield now.",
            position="Midfield left downwind, Runway {rwy}, 1,700 ft",
        ),
        Phase.DOWNWIND: NextStep(
            to=Phase.BASE,
            message="Abeam the numbers: power back, flaps 10, start down. You turn left onto "
                    "the base leg.",
            position="Left base, Runway {rwy}",
        ),
        Phase.BASE: NextStep(
            to=Phase.FINAL,
            message="You turn left onto final, lined up with the Runway {rwy} centerline.",
            position="Final, Runway {rwy}",
        ),
        Phase.FINAL: NextStep(
            to=Phase.LANDED_ROLLOUT,
            message="Over the numbers... power to idle... flare... touchdown! You roll out on "
                    "Runway {rwy}.",
            position="Rolling out on Runway {rwy}",
        ),
        Phase.LANDED_ROLLOUT: NextStep(
            to=Phase.EXITED_RUNWAY,
            message="You turn right at the end onto Alpha and stop past the hold-short line. "
                    "You're clear of the runway. Level 3 complete!",
            position="Clear of Runway {rwy} on Alpha",
            completes_level=True,
        ),
    },
    blocked_next={
        Phase.HOLDING_SHORT: "You're at the hold-short line. You need Tower's takeoff "
                             "clearance to go further.",
        Phase.LINE_UP_AND_WAIT: "You're lined up on the runway. Wait for your takeoff clearance.",
    },
)

LEVELS: dict[str, Level] = {LEVEL_1.id: LEVEL_1, LEVEL_2.id: LEVEL_2, LEVEL_3.id: LEVEL_3}
