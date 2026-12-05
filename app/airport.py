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
        "runway": {"x1": 60, "x2": 540, "y": 270, "width": 22,
                   "ends": {"9": "west", "27": "east"}},
        "taxiway": {"name": "A", "y": 200, "x1": 80, "x2": 520,
                    "connectors": {"west": 80, "east": 520}},
        "hold_short_y": 240,
        "runup": {"west": [100, 178], "east": [500, 178]},
        "ramp": {"x": 235, "y": 95, "w": 130, "h": 60, "connector_x": 300,
                 "label": "Bad Brad Aviation"},
        "fbo_building": {"x": 255, "y": 62, "w": 90, "h": 30},
    },
)
