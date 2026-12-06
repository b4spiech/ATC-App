# Bad Brad Tower — ATC Radio Trainer

A web app that teaches a student pilot how to talk to Air Traffic Control (ATC).

**You are the pilot. The app is the controller.** You make radio calls to *Bad Brad Ground*
and *Bad Brad Tower* at the fictional **Bad Brad Municipal Airport (BBM)**, and an AI
controller answers the way a real FAA tower controller at a small (Class D) airport would:
short, standard phrases, correct numbers, and strict about readbacks.

Coaching never happens on the radio. A separate **instructor panel** explains what you did
well, what to fix, and what a good pilot would have said.

---

## Contents

1. [Project status](#project-status)
2. [Quick start](#quick-start-github-codespaces)
3. [Flying Level 1](#flying-level-1-first-taxi-and-takeoff)
4. [Flying Level 2](#flying-level-2-crossing-a-runway-and-a-new-atis)
5. [Flying Level 3](#flying-level-3-fly-the-pattern-and-land)
6. [How it works](#how-it-works)
7. [The airport](#the-airport-level-1)
8. [Radio rules the controller follows](#radio-rules-the-controller-follows)
9. [Design decisions (and why)](#design-decisions-and-why)
10. [Testing](#testing)
11. [What we measured](#what-we-measured)
12. [Settings](#settings-env)
13. [Project layout](#project-layout)
14. [Roadmap](#roadmap)

---

## Project status

| Phase | What | Status |
|---|---|---|
| 1 | Text-only controller "brain", Level 1, `/dev` text trainer, tests | ✅ Done |
| 2a | Airport map + controller speaks (Piper voices, radio sound effects) | ✅ Done |
| 2b | Push-to-talk + speech-to-text, instruments, grading + debrief | ✅ Done |
| L2 | Level 2: second runway, runway crossing, ATIS change | ✅ Done |
| L3 | Level 3: traffic pattern, position reports, landing | ✅ Done |
| 3 | Airport diagram, ATIS audio, more levels, student vs. checkride modes | Planned |
| 4 | Simulated traffic, scoring debrief, Postgres, progress page | Planned |
| 5 | Docker + Railway deploy, passcode gate, polish | Planned |

**Hold the button (or SPACE) and talk**, or type. The controller talks back over a simulated radio. At the end of each lesson you get a grade and a written debrief; you need **95%** to unlock the next level.

---

## Quick start (GitHub Codespaces)

```bash
# 1. Make a Python 3.12 virtual environment and install packages
/usr/bin/python3.12 -m venv --without-pip .venv
/usr/bin/python3.12 -m pip --python .venv/bin/python install -r requirements.txt

# 2. Add your API key
cp .env.example .env          # then edit .env and set ANTHROPIC_API_KEY=...

# 3. Start the server
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Open the **Ports** tab in Codespaces, open the forwarded address for port **8000**, and go
to **`/dev`**.

> Why the odd venv command? The Codespace's Python 3.12 doesn't ship `ensurepip`, so we
> make the venv without pip and install into it using the system pip.
>
> Codespaces gives you an **HTTPS** address. That matters in Phase 2: browsers only allow
> the microphone on HTTPS or `localhost`.

**Never commit `.env`.** It holds your secret key. `.gitignore` already excludes it.

---

## Flying Level 1: First Taxi and Takeoff

You start parked at **Bad Brad Aviation** (the FBO) with the radio tuned to the ATIS.

| Step | What to do | What you should hear |
|---|---|---|
| 1 | With **127.65** active, press **Listen to ATIS**. Note the letter (Alpha, Bravo…), the runway and the altimeter. | (the ATIS text appears) |
| 2 | Press **GND** to set 121.9 in standby, then **⇄** to make it active. | |
| 3 | *"Bad Brad Ground, Cessna One Two Three Four Five, at Bad Brad Aviation, VFR departure to the west, with information Alpha."* | *"Cessna One Two Three Four Five, Bad Brad Ground, runway two seven, taxi via Alpha."* |
| 4 | Read it back: *"Runway two seven, taxi via Alpha, Cessna One Two Three Four Five."* | **Nothing.** A correct readback gets silence, just like real life. |
| 5 | Press **NEXT** (taxi to the run-up area), then **NEXT** (stop at the hold-short line). | |
| 6 | Switch to **118.7** (TWR). *"Bad Brad Tower, Cessna One Two Three Four Five, holding short runway two seven, ready for departure, departing to the west."* | *"…, Bad Brad Tower, wind two six zero at eight, runway two seven, cleared for takeoff, fly runway heading."* |
| 7 | Read back: *"Runway two seven, cleared for takeoff, Cessna One Two Three Four Five."* Then **NEXT**. | You're airborne. Level complete! 🎉 |

Things to try on purpose, to see how a real controller reacts:

- Say **"Roger"** instead of reading back → *"read back runway assignment."*
- Read back the **wrong runway** → *"Negative, runway two seven, taxi via Alpha."*
- Leave out the **ATIS letter** → the controller adds the wind and altimeter for you.
- Ask **Ground** for takeoff → *"contact tower one one eight point seven."*
- Call **Tower** while still taxiing → *"verify holding short runway two seven."* (no clearance)
- Talk on the **ATIS** frequency or a random one → silence, and the instructor explains why.
- Shorten your call sign before the controller does → the instructor flags it.

---

## Flying Level 2: Crossing a Runway and a New ATIS

Unlocks when you score 95% or better on Level 1. Same trip, but now a second runway,
**18/36**, crosses Taxiway Alpha between the ramp and Runway 27, and the ATIS changes while
you're doing your run-up.

| Step | What to do | What you should hear |
|---|---|---|
| 1 | Listen to the ATIS. Note the letter **and the altimeter**. Set the altimeter and transponder. | |
| 2 | Call Ground for taxi (as in Level 1). | *"…, runway two seven, taxi via Alpha, **hold short of runway one eight**."* |
| 3 | Read back **everything, including the hold short**: *"Runway two seven, taxi via Alpha, hold short of runway one eight, Cessna One Two Three Four Five."* | Nothing (correct). Leave out the hold short and you get *"read back hold short instructions."* |
| 4 | **NEXT**: you taxi to Runway 18 and stop at its hold-short line. NEXT won't go further. | |
| 5 | *"Bad Brad Ground, Cessna Three Four Five, holding short runway one eight at Alpha, request to cross."* | *"Cessna Three Four Five, cross runway one eight, continue taxi via Alpha."* |
| 6 | Read back: *"Cross runway one eight, continue via Alpha, Cessna Three Four Five."* | Nothing. You're cleared across. |
| 7 | **NEXT**: across Runway 18 to the run-up area. A new ATIS comes out. | *"Attention all aircraft, information Bravo now current. Altimeter three zero zero niner."* |
| 8 | Set the **new** altimeter (NEXT is blocked until you do). Then **NEXT** to the hold-short line. | |
| 9 | Switch to Tower. Call ready for departure **with the new letter**: *"…, ready for departure, departing to the west, with information Bravo."* | Takeoff clearance. Say the old letter and Tower says *"Information Bravo now current, altimeter …"* first. |
| 10 | Read back the takeoff clearance, **NEXT**. | Airborne. Level 2 complete! |

How the crossing works under the hood:

- The airplane only crosses Runway 18 after you **correctly read back** a crossing clearance.
  The server checks that; the AI can't move you across on its own.
- Ground's taxi clearance always includes the hold short (the level adds these rules to the
  controller's instructions: `controller_notes` in [`app/levels.py`](app/levels.py)).
- The grade checks *hold short of runway 18* and *cross runway 18* exactly, from your words.
- The ATIS update happens once, when NEXT puts you in the run-up area. You only hear the
  announcement if your radio is on Ground or Tower. If it isn't, you miss it, like in real
  life, and find out from the ATIS or from Tower.

Level 2 grade (100 points): ATIS 5, call to Ground 15, taxi readback with hold short 15,
holding-short call 10, crossing readback 10, **new** altimeter 10, transponder 10,
ready-for-departure call 15, takeoff readback 10.

---

## Flying Level 3: Fly the Pattern and Land

Unlocks after Level 2. You start **holding short of Runway 27**, run-up done. Fly one lap
of the **left traffic pattern** (south of the runway, 1,700 ft) and land. The map zooms out
to show the whole pattern: upwind → crosswind → downwind → base → final.

| Step | What to do | What you should hear |
|---|---|---|
| 1 | Listen to the ATIS. Set the altimeter and transponder (1200, ALT). Switch to Tower 118.7. | |
| 2 | *"Bad Brad Tower, Cessna One Two Three Four Five, holding short runway two seven, ready for departure, request closed traffic, with information Alpha."* | *"…, runway two seven, cleared for takeoff, make left closed traffic, report midfield downwind."* |
| 3 | Read back: *"Runway two seven, cleared for takeoff, left closed traffic, Cessna Three Four Five."* **NEXT** ×3 (upwind, crosswind, downwind). | |
| 4 | Abeam midfield: *"Cessna Three Four Five, midfield left downwind, full stop."* | *"Cessna Three Four Five, report base."* |
| 5 | **NEXT** (turn base): *"Cessna Three Four Five, left base."* | *"Cessna Three Four Five, runway two seven, cleared to land."* |
| 6 | Read back: *"Cleared to land runway two seven, Cessna Three Four Five."* **NEXT** (final), **NEXT** (touchdown). | Tower: *"…, turn right at the end, contact ground point niner."* |
| 7 | Read back: *"Right at the end, ground point niner, Cessna Three Four Five."* **NEXT**: clear of the runway. | Level 3 complete! |

- **No landing clearance, no landing.** On final without one, NEXT stops and tells you to
  call Tower (in real life you'd go around).
- The landing clearance is kept as a flag (`cleared_to_land`), so the airplane stays on its
  pattern leg; only NEXT flies it around. The AI can't move the airplane in the pattern.
- After touchdown the **server** has Tower give the exit instruction (with voice), like the
  ATIS announcement in Level 2. If your radio isn't on Tower, you miss it.

Level 3 grade (100 points): ATIS 5, ready-for-departure call 15, takeoff readback 15,
altimeter 10, transponder 10, downwind report 15, base report 10, landing readback 15,
exit readback 5.

---

## How it works

```
You type a call ──► POST /api/transmit ──► engine.py
                                            │
          ┌─────────────────────────────────┤
          │ 1. Which facility owns this frequency?   (ATIS / unused → no reply)
          │ 2. Ask the AI controller (Claude) with:
          │      • cached system prompt  = radio rules + airport data
          │      • per-turn message      = current state + your words
          │ 3. Claude answers in a fixed JSON shape (structured output)
          │ 4. Server VALIDATES the proposed state change
          │      illegal? → reject, retry once → still bad? → "say again"
          │ 5. Apply the change, update score, log the transmission
          ▼
Reply: controller text (written + spoken form), instructor feedback, new state
```

### The server is the boss, not the AI

The AI **proposes** what happens next (for example, "the plane is now taxiing"). The server
checks it against a table of allowed moves in [`app/state.py`](app/state.py). For example,
`PARKED → CLEARED_TO_LAND` is impossible, so it's rejected. Only Tower can clear for takeoff,
and only when the plane is holding short or lined up. That keeps the simulation honest even
if the AI makes a mistake.

### The airport map

The map on the right ([`static/diagram.js`](static/diagram.js)) is drawn from coordinates
in [`app/airport.py`](app/airport.py). It shows the runway (the active runway number is
green), Taxiway Alpha with hold-short markings, the run-up areas, the FBO and a wind arrow
from the ATIS. Your airplane moves as the flight goes on: parked → taxiing along Alpha (the
cleared route is a dashed green line) → run-up → holding short → lined up → takeoff roll →
airborne. A label under the map says what you're doing. When Runway 9 is in use, everything
happens at the west end instead.

The map code is general: each airport in `app/airport.py` has a `diagram` with its runways,
taxiway lines, hold-short markings (`toward` says which side the runway is on), airplane
positions for each phase, and the cleared route. Level 2's map adds Runway 18/36 crossing
Alpha, with hold-short lines on both sides.

### The controller's voice

- The server turns the controller's `spoken_text` into speech with **Piper** (free, runs on
  the server's CPU, about 0.5 s per call). Ground, Tower and the ATIS each have their own
  voice: `en_US-lessac-medium`, `en_US-ryan-medium` and `en_US-amy-medium`.
- The browser plays it through a **radio filter** ([`static/radio-fx.js`](static/radio-fx.js)):
  cut the lows and highs like a VHF radio, add a little distortion, static, and a squelch
  click at the end. The **Static** slider at 0 gives clean audio for beginners.
- **Speed** (0.9×–1.3×): real controllers talk fast. **Voice**: radio voice, browser voice
  (the browser's built-in speech), or off.
- While the controller is talking the frequency is **busy**: you can't transmit, just
  like a real radio. Every controller line has a 🔁 button to hear it again.
- **Listen to ATIS** plays the broadcast when 127.65 is your active frequency.
- The voice files (~190 MB) aren't in git. The server downloads them into `voices/` the
  first time it starts and loads them in the background. Until they're ready the browser
  voice is used.

### Talking (push-to-talk)

Hold **🎤 HOLD TO TALK** or the **SPACE bar**, say your call, let go. Presses under 0.3 s
are ignored and recordings stop at 30 s. You can't transmit while the controller is talking
(*FREQUENCY BUSY*). You can always type instead.

Speech becomes text in one of two ways (the **Speech** menu):
- **Server (best):** OpenAI `gpt-transcribe`, steered with aviation words (your call sign,
  "Bad Brad Ground", "niner", "wilco", runway numbers…) through its `keywords` and `prompt`
  options. Needs `OPENAI_API_KEY`. Audio is never saved on the server.
- **Browser (free):** Chrome/Edge's built-in speech recognition. Works without a key but is
  worse at aviation words.

### Instruments: altimeter and transponder

Like a real airplane, the instruments are wherever the last pilot left them. The altimeter
starts a little off, and the transponder is on an old code in STBY. You have to:
- set the **altimeter** to the ATIS altimeter during the run-up (NEXT won't leave the run-up
  until it's right);
- set the **transponder** to **1200** (the VFR code) and **ALT** before takeoff (NEXT won't
  start the takeoff roll until it's right).
Each time NEXT has to stop you, it costs those points on your grade.

### Grade and debrief

At the end of the lesson you get a score sheet and a written debrief.
- The **grade is computed by the server** from the level's rubric in
  [`app/levels.py`](app/levels.py), so it's consistent. Each radio call is scored on your
  **first try** (like a checkride). For every call the AI lists which required parts were
  there; simple facts (facility name, call sign, ATIS letter, runway) are double-checked
  exactly by [`app/call_checks.py`](app/call_checks.py) so the AI can't grade them unfairly.
- Points come off for: missing parts of a call, real mistakes (wrong runway read back,
  shortening your call sign before the controller did…), checklist items NEXT had to stop
  you for, transmitting where nobody's listening (−3), unreadable calls (−1).
- **95% passes** and unlocks the next level (progress is saved in your browser).
- The AI writes the debrief: what you did right, each mistake with why it matters, how to
  fix it, and the exact call to say instead.

Level 1 rubric: ATIS 5 · first call to Ground 25 · taxi readback 20 · altimeter 10 ·
transponder 10 · call to Tower 20 · takeoff readback 10.

### One runway at a time

The controller may only name the runway the ATIS says is in use (plus a runway your taxi
route crosses, for hold short and crossing). The server checks every reply; one that names
another runway is sent back to the AI to fix. So the radio, the map and NEXT always agree.
If you ask for a different runway, Ground says *"unable, runway two seven in use"* and gives
you the active one. If you leave out the ATIS letter, the server also makes sure Ground's
taxi clearance includes the wind and altimeter.

### Fixing "Cessna" in speech-to-text

Speech recognizers don't know aviation words, so "Cessna" comes out as "Tesla", "Sesna",
"Siena", "Jessner"..., and "hold short" as "holds short" or "hold shirt".
[`app/stt/fixups.py`](app/stt/fixups.py) turns "holds short" and friends into "hold short"
(the grade accepts them too), writes "runway eighteen" as "runway 18", and repairs a word
that sounds like your aircraft type when it
sits right before your call sign's numbers (and "bad bread
ground" → "Bad Brad Ground"). Words like "runway" or "information" are never changed, and
typed calls are left exactly as typed.

### The screen

On a laptop or desktop the whole trainer fits in the window: the transcript stretches to
fill its column and **push-to-talk is always at the bottom**, no scrolling. The **N-number
placard** in the top bar (like the one on a real panel) shows your tail number and call
sign, and once ATC shortens it, the short form. The top bar never scrolls away. Once a
flight starts, the New flight box shrinks to one line. On a phone the talk controls stick
to the bottom of the screen.

The map draws the airport as it really is (Runway 9 is always the west end); on a Runway 9
day only the airplane's route flips to the other end. A Node test
([`tests/test_diagram_js.py`](tests/test_diagram_js.py)) runs the map code to check the
airplane holds short next to the active runway's number.

**Numbers are never lost.** A repair that would drop or change any number (runway, call
sign, frequency) is refused and the original text is kept. The same rule applies to the
controller's cleaned-up version below.

### Map panel and scratch pad

Where you are (phase and position) and the big **NEXT** button sit right under the map, and
NEXT's messages ("Checklist first: …") show there too. Under that is a **scratch pad**: a
ruled notepad you type on, in a hand-printed font (Patrick Hand, SIL Open Font License,
bundled in [`static/fonts/`](static/fonts/)) big enough to read at a glance. Jot down the
ATIS letter, altimeter and clearances. It's kept in your browser until you press Erase.
(The SPACE bar types in the pad; click outside it to use SPACE for push-to-talk.)

### Audio and Bluetooth headsets

Every controller transmission starts with a short burst of static (the radio "keying up")
before the first word, and ends with a moment of silence before the squelch tail. Besides
sounding real, this keeps the first and last words from being cut off. Bluetooth headsets
fall asleep between sounds and clip the start of the next one, so **Keep headset awake**
(on by default, under the radio) plays an inaudible signal to keep them awake. Note that
many Bluetooth headsets switch to low-quality "phone call" mode while the microphone is in
use; a wired headset, or a separate mic, sounds best.

### Call signs: strict once, then relaxed

Only your **first call of the flight** must use the full call sign ("Cessna One Two Three
Four Five"). After that any recognizable form counts toward the grade: "345", "Cessna 345",
"12345", "November 12345". Leaving out the aircraft type or "November", or shortening your
call sign before ATC does, never costs points (the instructor may still mention it as a
tip). Saying no call sign at all still counts as missing.

### Takeoff sound

On every takeoff (NEXT from "cleared for takeoff") you hear the engine go to full power:
a small propeller airplane synthesized in the browser (no audio files), winding up, rolling,
lifting off, and fading as it climbs away. It's off when the voice setting is "Off".

### Radio check (any time, any level)

Say *"Bad Brad Ground, Cessna One Two Three Four Five, radio check"* (or Tower) and the
controller answers right away: *"Cessna One Two Three Four Five, Bad Brad Ground, loud and
clear."* Use it to test your mic. The server answers these itself
([`app/controller/radio_check.py`](app/controller/radio_check.py)), so the reply is instant,
nothing else changes, and it doesn't count toward your grade. Replies are picked at random
from what US controllers actually say: mostly "loud and clear" / "read you loud and clear"
(the FAA has no numbered readability scale), sometimes "read you five" (the ICAO 1–5 scale).
Forget your call sign and you get *"Station calling Bad Brad Ground, read you loud and clear.
Say call sign."* On the ATIS frequency nobody answers, but there's no penalty.

### What you said vs. what the mic heard

When you talk, the controller also returns your call as it understood it, with
speech-to-text errors fixed from context ("bad bread ground tesla 12345" → "Bad Brad Ground,
Cessna 12345"). The transcript shows that version, with *🎤 heard: …* underneath when it
differs, and that version is what gets graded. It fixes only mishearings, never your real
mistakes: a wrong runway or a missing ATIS letter stays as you said it, and the server
refuses a cleaned-up version that changes a runway number or adds a lot of words. Typed
calls are never changed.

### Random ATIS letters

Each flight starts on a random ATIS letter (real ATIS can be on any letter), so you have to
actually listen for it.

### The NEXT button

There's no flight simulator, so the **NEXT** button moves the airplane through the world
(taxi → run-up → hold-short line → airborne). In Level 2 it also stops you at the Runway 18
hold-short line. It **never talks for you**. If you haven't got
the clearance you need, NEXT does nothing and tells you why.

### Two voices that never mix

Every AI reply has two separate parts:

- **Radio** (`spoken_text` / `display_text`): 100% controller. No praise, no teaching.
- **Instructor** (`summary`, `went_well`, `fix`, `example_call`, `next_hint`, `score_delta`):
  friendly coaching in plain language.

`spoken_text` spells everything as it's said ("one two one point niner") for the
text-to-speech in Phase 2. `display_text` uses digits ("121.9") for the log.

---

## The airport (Level 1)

All airport facts live in [`app/airport.py`](app/airport.py). The controller is told it
may only use what's there, so it can't invent taxiways or frequencies.

```
          [Bad Brad Aviation ramp / FBO]
                       |
   (run-up)            |              (run-up)
  ==A=================A=================A==   <- Taxiway Alpha (north side, full length)
   |hold short                  hold short|
  [9]=========== RUNWAY 9/27 ===========[27]
  west end                          east end
```

| Item | Value |
|---|---|
| Airspace | Class D, surface to 2,500 ft AGL (3,200 ft MSL), 4 NM radius |
| Field elevation / pattern altitude | 700 ft MSL / 1,700 ft MSL |
| Runway | 9/27, 5,000 × 100 ft, left traffic both ways |
| Taxiway | Alpha, full-length parallel, joins the runway at both ends |
| ATIS / Ground / Tower | 127.65 / 121.9 / 118.7 |
| Reporting points | the water tower (6 NM NE), the quarry (5 NM SW), the Meijer (4 NM N), the highway interchange (7 NM W), the stadium (6 NM SE) |

**Level 2** adds **Runway 18/36** (3,200 × 75 ft, right traffic on 18, left on 36). It is the
crosswind runway: it crosses Runway 9/27 east of midfield and crosses Alpha east of the ramp,
so taxiing to Runway 27 means crossing it. Later levels will add taxiways Bravo and Charlie.

### ATIS

[`app/atis.py`](app/atis.py) makes up believable Michigan weather for the current month:
wind, visibility, clouds, temperature, altimeter and a NOTAM. It picks the runway most lined
up with the wind on the main runway (calm wind → Runway 27). Only if the crosswind on 9/27
is over 12 knots does it switch to 18/36. Level 2 keeps the wind westerly so Runway 27 is
always in use (and you always have to cross 18).

During Level 2 a new ATIS comes out (next letter, altimeter changed by 0.03–0.08, same
runway). The controller on your frequency announces it: *"Attention all aircraft, information
Bravo now current, altimeter …"* (FAA JO 7110.65, 2-9-2). The broadcast follows the FAA format, ending with
*"Advise on initial contact you have information Alpha."*

---

## Radio rules the controller follows

These come from the FAA **Aeronautical Information Manual (AIM) Chapter 4** and **FAA Order
JO 7110.65**. US (FAA) phraseology, not ICAO. The full list is in
[`app/controller/prompt.py`](app/controller/prompt.py).

- **Brief:** usually under 20 words. No "please", no chit-chat, no explanations.
- **Call sign first.** On the first reply, the facility name comes next: *"Cessna One Two
  Three Four Five, Bad Brad Ground, …"*
- **Numbers digit by digit:** "runway two seven", "one two one point niner", 9 = "niner",
  altimeter "two niner niner two", wind "two six zero at eight".
- **Call signs:** full call sign on first contact. Only after the *controller* shortens it
  ("Cessna Three Four Five") may the pilot shorten it too.
- **Readbacks:** runway assignments, hold-short instructions, line up and wait and runway
  crossings **must** be read back. A wrong readback gets *"Negative, …"*. A correct one gets
  silence.
- **Takeoff clearance:** runway first, then the clearance: *"runway two seven, cleared for
  takeoff."*
- **Ground vs. Tower:** Ground handles taxiing, Tower handles runways and the air. Call the
  wrong one and you're sent to the right frequency.
- **Never:** invent airport features, answer off-topic chatter (*"say request"*), or say
  non-standard things like "wrong frequency" or "great job".

Helpers in [`app/phraseology.py`](app/phraseology.py) turn numbers into spoken form. There's
also a safety net: if the AI accidentally leaves a digit in `spoken_text`, the server spells
it out.

---

## Design decisions (and why)

Before writing any code we read the full spec and checked it against the **current** API
docs. A few things in the original plan wouldn't have worked, so we changed them:

| Original plan | What we did | Why |
|---|---|---|
| Forced tool call for the AI's answer | **Structured outputs** (`client.messages.parse(output_format=ControllerResponse)`) | Forced tool calls are rejected by `claude-sonnet-5-5`, so switching models would break. Structured outputs guarantee the JSON shape on both Haiku 5.5 and Sonnet 5.5. |
| Temperature 0.2–0.4 for consistency | No temperature setting | Haiku 5.5 and Sonnet 5.5 reject non-default temperatures. Consistency comes from strict rules, the fixed schema and server checks instead. |
| — | `effort: low` + adaptive thinking | Fast enough, and accurate. With thinking off, a test failed (see below). |
| Prompt caching | Kept: the big rules + airport prompt is cached | Saves time and money. It's identical every turn, so it stays cached. |
| `piper` Python module | `piper_tts` (Phase 2) | Piper 1.9 renamed the module. |
| `whisper-1` / `gpt-4o-transcribe` | `gpt-transcribe` (Phase 2) | The old models shut down Feb 26, 2027 (confirmed on OpenAI's deprecations page). |
| Bigger airport for the first lesson | **Level 1** = one runway, one taxiway | Start simple, add complexity level by level. |
| Phases list | Added `RUNUP`; touch-and-go/option will be a type of landing clearance | The original list had no run-up step and no touch-and-go state. |
| Ground vs. pilot handoff | The pilot switches to Tower on their own when ready | Common at Class D airports. Ground says "contact tower" only if you call Ground for takeoff. |
| Tower hours 0600–2200 | Tower is always open in the sim | Simpler for practice. The hours are still in the airport data. |

---

## Testing

```bash
.venv/bin/python -m pytest -q                # all 127 tests (109 without the AI)
.venv/bin/python -m pytest -q -m golden -s   # only the real-AI tests, printing each exchange
```

- **Unit tests** (no API needed): number formatting (`29.92 → "two niner niner two"`,
  `121.9 → "one two one point niner"`), call signs (`N734BK → "Piper Seven Three Four Bravo
  Kilo"`), N-number validation (no I or O, max 5 characters), ATIS text, runway selection,
  the phase machine, the NEXT button, and the ATIS/unused frequency silence.
- **Level 2 tests** ([`tests/test_level2.py`](tests/test_level2.py)): NEXT stops at Runway 18,
  the AI can't move the airplane across, a correct crossing readback does, the ATIS changes
  once at the run-up, the old altimeter blocks NEXT, crosswind runway choice, exact
  hold-short/crossing checks.
- **Golden tests** ([`tests/test_golden_level1.py`](tests/test_golden_level1.py),
  [`tests/test_golden_level2.py`](tests/test_golden_level2.py)) call the real
  AI and check the rules above: runway before "cleared for takeoff", silence on a correct
  readback, "Negative" on a wrong one, wind and altimeter when the ATIS letter is missing,
  handoffs between Ground and Tower, and no takeoff clearance while still taxiing. Level 2:
the hold short is in the taxi clearance, a readback without it gets "read back hold short
instructions", the crossing clearance and readback, and Tower correcting an old ATIS letter. They're
  skipped automatically if `ANTHROPIC_API_KEY` isn't set. With Haiku a full run costs a
  fraction of a cent.

---

## What we measured

| Setting | Reply time | Accuracy |
|---|---|---|
| Thinking adaptive, effort low (**current**) | ~3–8 s | 8/8 golden tests pass |
| Thinking disabled | ~3–4 s | 7/8: forgot wind/altimeter once, said "wrong frequency" |

Prompt caching works: about 6,600 tokens are read from cache each turn. Most of the wait is
the AI writing the long instructor feedback. The goal is **under 2.5 s**, so Phase 2 plans
to **split each turn into two calls**: a short radio-only call (so you hear the controller
fast) and a separate instructor call that shows up a moment later.

---

## Settings (`.env`)

Copy [`.env.example`](.env.example) to `.env`.

| Variable | Default | What it does |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | **Required.** Your Anthropic API key |
| `ANTHROPIC_MODEL` | `claude-haiku-5-5` | Fast and cheap. `claude-sonnet-5-5` also works |
| `ANTHROPIC_EFFORT` | `low` | How hard the model thinks (`low` / `medium` / `high`) |
| `ANTHROPIC_THINKING` | `adaptive` | `disabled` is faster on Haiku but less accurate; Sonnet 5.5 requires `adaptive` |
| `DEBUG` | `true` | Shows the `/dev` page |
| `APP_PASSCODE` | empty | Password visitors must enter (shows a login page). **Required on Railway**: without it the deployed app refuses all requests, so strangers can't spend your API credits |
| `SESSION_SECRET` | derived | Optional: signs the 30-day login cookie |
| `TTS_PROVIDER` | `piper` | `piper` = server voices with radio effects; anything else = browser voice only |
| `TTS_VOICE_GROUND` / `_TOWER` / `_ATIS` | lessac / ryan / amy (medium) | Which Piper voice each one uses |
| `OPENAI_API_KEY` | — | Server speech-to-text. Without it, the browser's free recognition is used |
| `STT_MODEL` | `gpt-transcribe` | OpenAI transcription model |

---

## Project layout

```
app/
  main.py               Web server: pages and API routes
  config.py             Settings from .env
  airport.py            Airport facts — the only facts the controller may use
  atis.py               Weather generator + ATIS broadcast text
  phraseology.py        How numbers, call signs and weather are spoken
  tts/piper_tts.py      Controller voices (Piper text-to-speech)
  stt/openai_stt.py     Speech-to-text (gpt-transcribe) + stt/vocab.py aviation words
  grading.py            Grade from the rubric + AI-written debrief
  call_checks.py        Exact checks for facility name, call sign, ATIS letter, runway
  state.py              Session state + phase machine (what moves are legal)
  levels.py             Levels: start position, goals, what NEXT does
  controller/
    prompt.py           The controller's rules + per-turn context
    schema.py           The exact JSON shape the AI must answer with
    engine.py           Calls the AI, validates, retries, applies changes
static/
  dev.html              Trainer page (radio, transcript, instructor, NEXT, map)
  diagram.js            Airport map + moving airplane
  radio-fx.js           Radio sound effects and audio playback
  ptt.js                Push-to-talk (button + space bar, mic recording)
tests/
  test_phraseology.py   Numbers and call signs
  test_atis.py          ATIS text and runway choice
  test_state.py         Phase machine, sessions, NEXT, silent frequencies
  test_grading.py       Grade, instruments, ATIS letters, speech upload
  test_level2.py        Runway crossing and ATIS update
  test_golden_level1.py Real-AI rule checks for Level 1
  test_golden_level2.py Real-AI rule checks for Level 2
  test_level3.py        Pattern, landing clearance, exit instruction
  test_golden_level3.py Real-AI rule checks for Level 3
  test_runway_and_transcript.py  Runway guard, speech-to-text repair
```

### API routes

| Route | What it does |
|---|---|
| `GET /dev` | Text trainer page (only when `DEBUG=true`) |
| `GET /healthz` | Health check for deployment (no login needed) |
| `GET/POST /login` | Password page |
| `GET /api/levels` | List of levels |
| `POST /api/session` | Start a flight (level, aircraft type, tail number, mode) |
| `GET /api/session/{id}` | Current state |
| `POST /api/transmit` | Send a radio call (`session_id`, `active_freq`, `text`) |
| `POST /api/radio` | Change active/standby frequencies |
| `POST /api/next` | The NEXT button |
| `GET /api/tts_status` | Are the server voices loaded? |
| `GET /api/atis_audio` | The ATIS broadcast as audio |
| `POST /api/transmit` (with `audio`) | Push-to-talk recording instead of `text` |
| `GET /api/stt_status` | Is server speech-to-text set up? |
| `POST /api/instruments` | Set altimeter and transponder |
| `POST /api/atis_listened` | Mark the ATIS as heard (for the grade) |
| `POST /api/debrief` | Grade + written debrief at the end |

## Deploying to Railway

The `dev` branch deploys to Railway. [`railway.json`](railway.json) holds the start command
and health check, and [`.python-version`](.python-version) pins Python 3.12. In Railway →
Variables, set `ANTHROPIC_API_KEY` and `APP_PASSCODE`. Never put them in git.

Sessions are kept in memory for now (a server restart clears them). There's a limit of 20
transmissions per minute per session and 500 characters per call.

---

## Roadmap

- **Phase 2: Voice.** Hold SPACE or the on-screen button to talk. Speech-to-text uses
  OpenAI `gpt-transcribe`. Controller voices come from Piper (a different voice for Ground and
  Tower), with a radio filter, static and squelch clicks. The frequency is busy while the
  controller talks. Plus the two-call latency split above.
- **Phase 3: Airport and ATIS.** SVG airport diagram with your airplane, ATIS you can listen
  to, ATIS updates, more levels (VFR departure leaving Class D, arrival from the water tower),
  and checkride mode (no frequency shortcut buttons, no hints).
- **Phase 4: Traffic and scoring.** Other airplanes on frequency, sequencing ("number two
  following a Cherokee"), go-arounds, a debrief with scores, Postgres, and a progress page.
- **Phase 5: Deploy.** Docker image with the Piper voices built in, Railway hosting, passcode
  gate, rate limits, mobile layout.

### Adding a level

Add a `Level(...)` to [`app/levels.py`](app/levels.py) with its airport, start phase and
position, starting frequencies, goals, `next_steps` (what NEXT does in each phase),
`checklists`, and a `rubric` worth 100 points. Optional: `route_crossings` (runways the taxi
route crosses), `atis_update_on` (phase when a new ATIS comes out), `atis_wind_dirs` (to force
the active runway), `controller_notes` (extra rules for the controller), and `after_landing`
(Tower's exit instruction by runway). Set `requires`
to the level that must be passed first, and give its airport a `diagram` for the map.
Register it in `LEVELS`. Then add golden tests for the behavior that level teaches.
