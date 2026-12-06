"""Airport data — the single source of truth. The controller may only use what is here.

Each level can use a different (simpler or more complex) version of Bad Brad Municipal.
Level 1: one runway (9/27) and one taxiway (Alpha).

Diagram of the Level 1 airport (north is up):

          [Bad Brad Aviation ramp / FBO]
                       |
   (run-up)            |              (run-up)
  ==A=================A=================A==   <- Taxiway Alpha (north side, full length)
   |hold short                  hold short|
  [9]=========== RUNWAY 9/27 ===========[27]
  west end                          east end
"""
from pydantic import BaseModel


class Runway(BaseModel):
    ends: tuple[str, str]          # ("9", "27")
    length_ft: int
    width_ft: int
    traffic: dict[str, str]        # runway end -> "left" or "right" pattern


class Taxiway(BaseModel):
    name: str                      # "Alpha"
    description: str


class HoldShortPoint(BaseModel):
    id: str                        # "A-27"
    taxiway: str                   # "Alpha"
    runway_end: str                # "27"
    description: str


class Frequencies(BaseModel):
    atis: str
    ground: str
    tower: str


class ReportingPoint(BaseModel):
    name: str
    bearing: str
    distance_nm: int


class Airport(BaseModel):
    name: str
    identifier: str
    ground_name: str
    tower_name: str
    airspace: str
    field_elevation_ft: int
    pattern_altitude_ft: int
    class_d_ceiling_msl_ft: int
    frequencies: Frequencies
    runways: list[Runway]
    taxiways: list[Taxiway]
    hold_short_points: list[HoldShortPoint]
    locations: dict[str, str]      # place name -> how it connects to taxiways
    reporting_points: list[ReportingPoint]
    notes: list[str]
    # Drawing coordinates for the airport map (SVG units, north is up, x grows east).
    diagram: dict = {}

    def facility_for(self, freq: str) -> str | None:
        """Which facility listens on this frequency: 'ground', 'tower', 'atis' or None."""
        f = self.frequencies
        return {f.atis: "atis", f.ground: "ground", f.tower: "tower"}.get(normalize_freq(freq))

    def runway_ends(self) -> list[str]:
        return [end for rwy in self.runways for end in rwy.ends]


def normalize_freq(freq: str) -> str:
    """'121.90' -> '121.9', '127.650' -> '127.65'."""
    try:
        return f"{float(freq):.3f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return str(freq).strip()


LEVEL_1_AIRPORT = Airport(
    name="Bad Brad Municipal Airport",
    identifier="BBM",
    ground_name="Bad Brad Ground",
    tower_name="Bad Brad Tower",
    airspace="Class D, surface to 2,500 ft AGL (3,200 ft MSL), 4 NM radius",
    field_elevation_ft=700,
    pattern_altitude_ft=1700,
    class_d_ceiling_msl_ft=3200,
    frequencies=Frequencies(atis="127.65", ground="121.9", tower="118.7"),
    runways=[
        Runway(ends=("9", "27"), length_ft=5000, width_ft=100,
               traffic={"9": "left", "27": "left"}),
    ],
    taxiways=[
        Taxiway(
            name="Alpha",
            description=(
                "Full-length parallel taxiway on the north side of Runway 9/27. "
                "It joins the runway only at the two ends (Runway 9 end in the west, "
                "Runway 27 end in the east). Hold-short lines at both ends. "
                "The Bad Brad Aviation ramp joins Alpha at midfield."
            ),
        ),
    ],
    hold_short_points=[
        HoldShortPoint(id="A-27", taxiway="Alpha", runway_end="27",
                       description="Holding short Runway 27 at Alpha (east end)"),
        HoldShortPoint(id="A-9", taxiway="Alpha", runway_end="9",
                       description="Holding short Runway 9 at Alpha (west end)"),
    ],
    locations={
        "Bad Brad Aviation": "The FBO ramp, north of Alpha at midfield. Ramp is uncontrolled; "
                             "aircraft enter Alpha at midfield.",
        "run-up area Runway 27": "Beside Alpha at the east end, just before the Runway 27 hold-short line.",
        "run-up area Runway 9": "Beside Alpha at the west end, just before the Runway 9 hold-short line.",
    },
    reporting_points=[
        ReportingPoint(name="the water tower", bearing="northeast", distance_nm=6),
        ReportingPoint(name="the quarry", bearing="southwest", distance_nm=5),
        ReportingPoint(name="the Meijer", bearing="north", distance_nm=4),
        ReportingPoint(name="the highway interchange", bearing="west", distance_nm=7),
        ReportingPoint(name="the stadium", bearing="southeast", distance_nm=6),
    ],
    notes=[
        "VFR only. No clearance delivery.",
        "Taxi from Bad Brad Aviation to either runway is simply 'taxi via Alpha' — "
        "there are no runway crossings on this airport.",
        "Tower is always open in the simulator.",
    ],
    diagram={
        "viewBox": [0, 0, 600, 360],
        "runways": [
            {"id": "9/27", "x1": 60, "y1": 270, "x2": 540, "y2": 270, "width": 22,
             "caption": "RUNWAY 9 – 27 · 5,000 ft"},
        ],
        "runway_labels": [{"end": "9", "x": 40, "y": 275}, {"end": "27", "x": 562, "y": 275}],
        "taxiways": [
            {"points": [[80, 270], [80, 200], [520, 200], [520, 270]]},
            {"points": [[300, 155], [300, 200]]},
        ],
        "taxiway_signs": [{"x": 210, "y": 180, "text": "A"}, {"x": 390, "y": 180, "text": "A"}],
        "hold_shorts": [{"x": 80, "y": 240, "toward": "s"}, {"x": 520, "y": 240, "toward": "s"}],
        "runups": [[100, 178], [500, 178]],
        "ramp": {"x": 235, "y": 95, "w": 130, "h": 60, "label": "Bad Brad Aviation"},
        "fbo_building": {"x": 255, "y": 62, "w": 90, "h": 30},
        # Airplane positions for each phase when Runway 27 is active: [x, y, heading].
        # A "path" animates through its points. Runway 9 mirrors everything (mirror_x).
        "mirror_x_for": ["9"],
        "route": [[300, 125], [300, 200], [520, 200], [520, 232]],
        "poses": {
            "PARKED": {"to": [300, 125, 180]},
            "TAXI_REQUESTED": {"to": [300, 125, 180]},
            "TAXIING": {"path": [[300, 125, 180], [300, 200, 90], [470, 200, 90]], "secs": 5},
            "RUNUP": {"path": [[470, 200, 90], [500, 178, 45]], "secs": 1.5},
            "HOLDING_SHORT": {"path": [[500, 178, 90], [520, 200, 135], [520, 232, 180]], "secs": 2},
            "LINE_UP_AND_WAIT": {"path": [[520, 232, 180], [520, 270, 225], [522, 270, 270]], "secs": 2},
            "CLEARED_FOR_TAKEOFF": {"to": [522, 270, 270]},
            "DEPARTING": {"path": [[522, 270, 270], [200, 270, 270], [50, 200, 270]],
                          "secs": 4, "climb": True},
        },
    },
)


LEVEL_2_AIRPORT = Airport(
    name="Bad Brad Municipal Airport",
    identifier="BBM",
    ground_name="Bad Brad Ground",
    tower_name="Bad Brad Tower",
    airspace="Class D, surface to 2,500 ft AGL (3,200 ft MSL), 4 NM radius",
    field_elevation_ft=700,
    pattern_altitude_ft=1700,
    class_d_ceiling_msl_ft=3200,
    frequencies=Frequencies(atis="127.65", ground="121.9", tower="118.7"),
    runways=[
        Runway(ends=("9", "27"), length_ft=5000, width_ft=100,
               traffic={"9": "left", "27": "left"}),
        Runway(ends=("18", "36"), length_ft=3200, width_ft=75,
               traffic={"18": "right", "36": "left"}),
    ],
    taxiways=[
        Taxiway(
            name="Alpha",
            description=(
                "Full-length parallel taxiway on the north side of Runway 9/27, joining it only "
                "at the two ends. The Bad Brad Aviation ramp joins Alpha west of midfield. "
                "East of the ramp, Alpha CROSSES Runway 18/36 (hold-short lines on Alpha on "
                "both sides of 18/36). So taxiing from Bad Brad Aviation to Runway 27 crosses "
                "Runway 18/36; taxiing to Runway 9 does not."
            ),
        ),
    ],
    hold_short_points=[
        HoldShortPoint(id="A-27", taxiway="Alpha", runway_end="27",
                       description="Holding short Runway 27 at Alpha (east end)"),
        HoldShortPoint(id="A-9", taxiway="Alpha", runway_end="9",
                       description="Holding short Runway 9 at Alpha (west end)"),
        HoldShortPoint(id="A-18W", taxiway="Alpha", runway_end="18",
                       description="Holding short Runway 18 on Alpha, west side (eastbound)"),
        HoldShortPoint(id="A-18E", taxiway="Alpha", runway_end="18",
                       description="Holding short Runway 18 on Alpha, east side (westbound)"),
    ],
    locations={
        "Bad Brad Aviation": "The FBO ramp, north of Alpha, west of Runway 18/36. Ramp is "
                             "uncontrolled; aircraft enter Alpha from the ramp.",
        "run-up area Runway 27": "Beside Alpha at the east end, past Runway 18/36, just before "
                                 "the Runway 27 hold-short line.",
        "run-up area Runway 9": "Beside Alpha at the west end, just before the Runway 9 "
                                "hold-short line.",
    },
    reporting_points=LEVEL_1_AIRPORT.reporting_points,
    notes=[
        "VFR only. No clearance delivery.",
        "Runway 18/36 is the crosswind runway, inactive unless the crosswind on 9/27 is over "
        "12 knots. It intersects Runway 9/27 east of midfield and crosses Taxiway Alpha.",
        "Tower is always open in the simulator.",
    ],
    diagram={
        "viewBox": [0, 0, 600, 380],
        "runways": [
            {"id": "9/27", "x1": 60, "y1": 290, "x2": 540, "y2": 290, "width": 22,
             "caption": "RUNWAY 9 – 27 · 5,000 ft"},
            {"id": "18/36", "x1": 430, "y1": 40, "x2": 430, "y2": 345, "width": 16,
             "caption": ""},
        ],
        "runway_labels": [{"end": "9", "x": 40, "y": 295}, {"end": "27", "x": 562, "y": 295},
                          {"end": "18", "x": 430, "y": 28}, {"end": "36", "x": 430, "y": 362}],
        "taxiways": [
            {"points": [[80, 290], [80, 215], [520, 215], [520, 290]]},
            {"points": [[240, 170], [240, 215]]},
        ],
        "taxiway_signs": [{"x": 160, "y": 195, "text": "A"}, {"x": 330, "y": 195, "text": "A"},
                          {"x": 480, "y": 240, "text": "A"}],
        "hold_shorts": [{"x": 80, "y": 258, "toward": "s"}, {"x": 520, "y": 258, "toward": "s"},
                        {"x": 405, "y": 215, "toward": "e"}, {"x": 455, "y": 215, "toward": "w"}],
        "runups": [[100, 193], [500, 190]],
        "ramp": {"x": 175, "y": 110, "w": 130, "h": 60, "label": "Bad Brad Aviation"},
        "fbo_building": {"x": 195, "y": 77, "w": 90, "h": 30},
        "mirror_x_for": [],
        "route": [[240, 140], [240, 215], [520, 215], [520, 250]],
        "crossing_stop": [392, 215, 90],
        "poses": {
            "PARKED": {"to": [240, 140, 180]},
            "TAXI_REQUESTED": {"to": [240, 140, 180]},
            "TAXIING": {"path": [[240, 140, 180], [240, 215, 90], [392, 215, 90]], "secs": 4},
            "HOLDING_SHORT_CROSSING": {"to": [392, 215, 90]},
            "TAXIING_AFTER_CROSSING": {"path": [[392, 215, 90], [470, 215, 90]], "secs": 2.5},
            "RUNUP": {"path": [[470, 215, 90], [500, 190, 45]], "secs": 1.5},
            "HOLDING_SHORT": {"path": [[500, 190, 90], [520, 215, 135], [520, 250, 180]], "secs": 2},
            "LINE_UP_AND_WAIT": {"path": [[520, 250, 180], [520, 290, 225], [522, 290, 270]], "secs": 2},
            "CLEARED_FOR_TAKEOFF": {"to": [522, 290, 270]},
            "DEPARTING": {"path": [[522, 290, 270], [200, 290, 270], [50, 220, 270]],
                          "secs": 4, "climb": True},
        },
    },
)


# Level 3: the Level 1 airport, zoomed out to show the traffic pattern. Runway 27 uses left
# traffic, so the pattern is SOUTH of the runway: takeoff west (upwind), left turn south
# (crosswind), east along the downwind, left turn north (base), left turn west (final).
LEVEL_3_AIRPORT = LEVEL_1_AIRPORT.model_copy(update={"diagram": {
    "viewBox": [0, 0, 600, 380],
    "runways": [
        {"id": "9/27", "x1": 170, "y1": 150, "x2": 430, "y2": 150, "width": 14, "caption": ""},
    ],
    "runway_labels": [{"end": "9", "x": 186, "y": 175}, {"end": "27", "x": 414, "y": 175}],
    "taxiways": [
        {"points": [[180, 150], [180, 115], [420, 115], [420, 150]]},
        {"points": [[300, 95], [300, 115]]},
    ],
    "taxiway_signs": [{"x": 240, "y": 106, "text": "A"}, {"x": 360, "y": 106, "text": "A"}],
    "hold_shorts": [{"x": 180, "y": 134, "toward": "s"}, {"x": 420, "y": 134, "toward": "s"}],
    "runups": [],
    "ramp": {"x": 255, "y": 62, "w": 90, "h": 34, "label": "Bad Brad Aviation"},
    "fbo_building": {"x": 275, "y": 40, "w": 50, "h": 18},
    "mirror_x_for": [],
    "route": [],
    # The pattern drawn as a dashed line, with leg names. Pattern altitude 1,700 ft MSL.
    "pattern": {
        "points": [[430, 150], [100, 150], [70, 180], [70, 295], [100, 325], [500, 325],
                   [530, 295], [530, 180], [500, 150], [430, 150]],
        "labels": [{"x": 120, "y": 140, "text": "upwind"}, {"x": 40, "y": 240, "text": "crosswind"},
                   {"x": 300, "y": 345, "text": "downwind"}, {"x": 562, "y": 240, "text": "base"},
                   {"x": 485, "y": 140, "text": "final"}],
        "marks": [{"x": 300, "y": 325, "text": "midfield"}],
        "note": "Left traffic Runway 27 · pattern altitude 1,700 ft",
    },
    "poses": {
        "HOLDING_SHORT": {"to": [420, 124, 180]},
        "LINE_UP_AND_WAIT": {"path": [[420, 124, 180], [420, 150, 225], [416, 150, 270]], "secs": 2},
        "CLEARED_FOR_TAKEOFF": {"path": [[420, 124, 180], [420, 150, 225], [416, 150, 270]], "secs": 2},
        "DEPARTING": {"path": [[416, 150, 270], [220, 150, 270], [100, 150, 270]], "secs": 4,
                      "climb": True, "scale": 1.4},
        "CLOSED_TRAFFIC": {"path": [[100, 150, 270], [75, 170, 225], [70, 200, 180], [70, 290, 180]],
                           "secs": 2.5, "scale": 1.4},
        "DOWNWIND": {"path": [[70, 290, 180], [90, 320, 135], [110, 325, 90], [300, 325, 90]],
                     "secs": 3, "scale": 1.4},
        "BASE": {"path": [[300, 325, 90], [500, 325, 90], [528, 305, 45], [530, 290, 0],
                          [530, 200, 0]], "secs": 3.5, "scale": 1.35},
        "FINAL": {"path": [[530, 200, 0], [526, 170, 315], [505, 152, 270], [470, 150, 270]],
                  "secs": 2.5, "scale": 1.2},
        "LANDED_ROLLOUT": {"path": [[470, 150, 270], [425, 150, 270], [215, 150, 270]], "secs": 3.5,
                           "ease": "out", "scale": 1},
        "EXITED_RUNWAY": {"path": [[215, 150, 270], [192, 150, 270], [180, 140, 0], [180, 108, 0]],
                          "secs": 2},
    },
}})
