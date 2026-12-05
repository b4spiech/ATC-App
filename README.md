# Bad Brad Tower — ATC Radio Trainer

Practice talking to Air Traffic Control at the fictional Bad Brad Municipal Airport (BBM).
You are the pilot; the app is Bad Brad Ground and Bad Brad Tower.

**Status: Phase 1 (text only), Level 1.** Type your radio calls on the `/dev` page.
Voice, push-to-talk and the radio sound come in Phase 2.

## Run it (GitHub Codespaces)

```bash
/usr/bin/python3.12 -m venv --without-pip .venv
/usr/bin/python3.12 -m pip --python .venv/bin/python install -r requirements.txt
cp .env.example .env        # then put your ANTHROPIC_API_KEY in .env
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Open the forwarded port 8000 (Codespaces gives you an HTTPS URL; the microphone in
Phase 2 only works on HTTPS or localhost) and go to `/dev`.

## Level 1: First Taxi and Takeoff

One runway (9/27), one taxiway (Alpha), the Bad Brad Aviation FBO at midfield.

1. Flip to **127.65** and press *Listen to ATIS*. Note the letter (Alpha, Bravo…).
2. Set **121.9** (Ground), flip it to ACTIVE, and request taxi:
   *"Bad Brad Ground, Cessna One Two Three Four Five, at Bad Brad Aviation, VFR departure to the west, with information Alpha."*
3. Read back the runway and route. A correct readback gets **no reply** — that's normal.
4. Press **NEXT** to taxi to the run-up area, then **NEXT** to the hold-short line.
5. Switch to **118.7** (Tower) and say you're ready for departure.
6. Read back the takeoff clearance, press **NEXT**, and you're flying.

## Tests

```bash
.venv/bin/python -m pytest -q             # everything (golden tests need ANTHROPIC_API_KEY)
.venv/bin/python -m pytest -q -m golden -s  # just the real-API rule checks, with transcripts
```

## Settings (`.env`)

| Variable | Default | What it does |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Required |
| `ANTHROPIC_MODEL` | `claude-haiku-5-5` | Also works with `claude-sonnet-5-5` |
| `ANTHROPIC_EFFORT` | `low` | How hard the model thinks; lower is faster |
| `ANTHROPIC_THINKING` | `adaptive` | `disabled` is faster on Haiku but less accurate; Sonnet 5.5 needs `adaptive` |
| `DEBUG` | `true` | Shows the `/dev` page |

## How it works

- `app/airport.py` — airport facts (the controller may only use these)
- `app/atis.py` — random Michigan weather and the ATIS broadcast
- `app/state.py` — the session and the phase machine (the server decides what's legal)
- `app/levels.py` — levels and what the NEXT button does
- `app/controller/` — the AI controller: prompt, response schema, and engine
- `app/phraseology.py` — how numbers and call signs are spoken ("one two one point niner")
