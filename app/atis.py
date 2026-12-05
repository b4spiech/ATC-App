"""ATIS: random-but-plausible VFR weather for Michigan, and the broadcast text.

Format follows FAA JO 7110.65 2-9-3.
"""
import math
import random
from datetime import datetime, timezone

from pydantic import BaseModel

from app import phraseology as say
from app.airport import Airport

LETTERS = [say.PHONETIC[c] for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]

# (low temp, high temp) in Celsius by month, roughly southern Michigan.
MONTH_TEMPS = {
    1: (-8, 0), 2: (-7, 2), 3: (-3, 8), 4: (3, 15), 5: (9, 21), 6: (14, 27),
    7: (17, 29), 8: (16, 28), 9: (12, 24), 10: (5, 17), 11: (0, 9), 12: (-5, 3),
}

# NOTAMs that don't block anything at the Level 1 airport.
LEVEL_1_NOTAMS = [
    "Crane, one mile east of the airport, two hundred feet above ground level",
    "Bird activity in the vicinity of the airport",
    "Taxiway Alpha edge lights out of service",
]
LEVEL_1_NOTAMS_DISPLAY = [
    "Crane, 1 mile east of the airport, 200 ft AGL",
    "Bird activity in the vicinity of the airport",
    "Taxiway Alpha edge lights out of service",
]


class Cloud(BaseModel):
    coverage: str   # "few", "scattered", "broken"
    height_ft: int  # above ground


class Atis(BaseModel):
    letter: str                 # "Alpha"
    time_z: str                 # "1953"
    wind_dir: int
    wind_kt: int
    gust_kt: int | None = None
    visibility_sm: int
    clouds: list[Cloud]
    temp_c: int
    dewpoint_c: int
    altimeter: float
    active_runway: str
    notams: list[str]           # spoken form
    notams_display: list[str]
    spoken: str = ""
    display: str = ""


MAX_CROSSWIND_KT = 12   # above this on the main runway, use the crosswind runway


def _angle(wind_dir: int, end: str) -> int:
    return abs((wind_dir - int(end) * 10 + 180) % 360 - 180)


def choose_runway(airport: Airport, wind_dir: int, wind_kt: int) -> str:
    """The end of the MAIN runway (the first one listed) most into the wind. If its crosswind
    is over 12 knots and another runway is better aligned, use that one. Calm wind -> 27."""
    if wind_kt < 3:
        return "27"
    best_end = lambda ends: min(ends, key=lambda e: _angle(wind_dir, e))  # noqa: E731
    xwind = lambda e: wind_kt * abs(math.sin(math.radians(_angle(wind_dir, e))))  # noqa: E731
    main = best_end(airport.runways[0].ends)
    if xwind(main) <= MAX_CROSSWIND_KT:
        return main
    return min((best_end(r.ends) for r in airport.runways), key=xwind)


def generate_atis(airport: Airport, letter_index: int | None = None, seed: int | None = None,
                  now: datetime | None = None, wind_dirs: list[int] | None = None) -> Atis:
    """New ATIS. letter_index=None picks a random letter (real ATIS can be on any letter)."""
    rng = random.Random(seed)
    if letter_index is None:
        letter_index = rng.randrange(26)
    now = now or datetime.now(timezone.utc)
    low, high = MONTH_TEMPS[now.month]

    # Prevailing westerlies: most of the time the wind favors runway 27.
    wind_dir = rng.choice(wind_dirs or [220, 230, 240, 250, 260, 270, 280, 290, 300, 310, 60, 90, 110])
    wind_kt = rng.choice([0, 4, 5, 6, 7, 8, 9, 10, 11, 12])
    gust = wind_kt + rng.choice([6, 8, 10]) if wind_kt >= 10 and rng.random() < 0.3 else None
    temp = rng.randint(low, high)
    dew = temp - rng.randint(2, 10)
    clouds = []
    if rng.random() < 0.7:
        clouds.append(Cloud(coverage=rng.choice(["few", "scattered"]),
                            height_ft=rng.choice([3500, 4000, 4500, 5000, 6000])))
    if rng.random() < 0.3:
        clouds.append(Cloud(coverage="broken", height_ft=rng.choice([8000, 9000, 12000])))
    notam_i = rng.randrange(len(LEVEL_1_NOTAMS))

    atis = Atis(
        letter=LETTERS[letter_index % 26],
        time_z=f"{now.hour:02d}53",
        wind_dir=wind_dir,
        wind_kt=wind_kt,
        gust_kt=gust,
        visibility_sm=10,
        clouds=clouds,
        temp_c=temp,
        dewpoint_c=dew,
        altimeter=round(rng.uniform(29.80, 30.25), 2),
        active_runway=choose_runway(airport, wind_dir, wind_kt),
        notams=[LEVEL_1_NOTAMS[notam_i]],
        notams_display=[LEVEL_1_NOTAMS_DISPLAY[notam_i]],
    )
    atis.spoken = build_spoken(airport, atis)
    atis.display = build_display(airport, atis)
    return atis


def updated_atis(airport: Airport, old: Atis, seed: int | None = None,
                 now: datetime | None = None) -> Atis:
    """The next ATIS (letter + 1): the pressure has moved 0.03-0.08 inches, the wind has
    shifted a little, and the active runway stays the same."""
    rng = random.Random(seed)
    now = now or datetime.now(timezone.utc)
    new = old.model_copy(deep=True)
    new.letter = LETTERS[(LETTERS.index(old.letter) + 1) % 26]
    new.time_z = f"{now.hour:02d}{now.minute:02d}"
    change = rng.choice([-1, 1]) * rng.randint(3, 8) / 100
    if not 29.70 <= old.altimeter + change <= 30.40:
        change = -change
    new.altimeter = round(old.altimeter + change, 2)
    shifted = old.wind_dir + rng.choice([-10, 0, 10])
    if old.wind_kt >= 3 and choose_runway(airport, shifted, old.wind_kt) == old.active_runway:
        new.wind_dir = shifted % 360 or 360
    new.temp_c = old.temp_c + rng.choice([-1, 0, 1])
    new.dewpoint_c = min(new.dewpoint_c, new.temp_c)
    new.spoken = build_spoken(airport, new)
    new.display = build_display(airport, new)
    return new


def _sky_spoken(atis: Atis) -> str:
    if not atis.clouds:
        return "Sky clear."
    parts = []
    for c in atis.clouds:
        word = {"few": "Few clouds", "scattered": "Scattered", "broken": "Ceiling, broken"}[c.coverage]
        parts.append(f"{word} at {say.altitude(c.height_ft)}.")
    return " ".join(parts)


def build_spoken(airport: Airport, atis: Atis) -> str:
    wind = say.wind(atis.wind_dir, atis.wind_kt, atis.gust_kt)
    notams = " ".join(f"{n}." for n in atis.notams)
    return (
        f"{airport.name} information {atis.letter}. "
        f"{say.zulu_time(atis.time_z)}. "
        f"{wind.capitalize()}. "
        f"Visibility {say.digits(str(atis.visibility_sm))}. "
        f"{_sky_spoken(atis)} "
        f"Temperature {say.temperature(atis.temp_c)}, dew point {say.temperature(atis.dewpoint_c)}. "
        f"Altimeter {say.altimeter(atis.altimeter)}. "
        f"Landing and departing {say.runway(atis.active_runway)}. "
        f"Notice to air missions: {notams} "
        f"Read back all hold short instructions. "
        f"Advise on initial contact you have information {atis.letter}."
    )


def build_display(airport: Airport, atis: Atis) -> str:
    if atis.wind_kt < 3:
        wind = "Wind calm"
    else:
        wind = f"Wind {atis.wind_dir:03d} at {atis.wind_kt}"
        if atis.gust_kt:
            wind += f" gusts {atis.gust_kt}"
    sky = ", ".join(f"{c.coverage} {c.height_ft:,}" for c in atis.clouds) or "sky clear"
    return (
        f"{airport.name} information {atis.letter}. {atis.time_z}Z. {wind}. "
        f"Visibility {atis.visibility_sm}. Sky: {sky}. "
        f"Temperature {atis.temp_c}, dew point {atis.dewpoint_c}. "
        f"Altimeter {atis.altimeter:.2f}. Landing and departing Runway {atis.active_runway}. "
        f"NOTAMs: {'; '.join(atis.notams_display)}. Read back all hold short instructions. "
        f"Advise on initial contact you have information {atis.letter}."
    )
