# ad3-leveling-fix

A bed-leveling fix for the FlashForge Adventurer 3, done entirely in the print file: no
firmware changes required.

The Adventurer 3's own 9-point bed correction has a few quirks (see `firmware/FINDINGS.md`)
that make it unreliable with a modern slicer — on one printer, it ended up applying almost no
correction across most of a print. This repo turns that correction off and instead bakes the
bed's measured shape into the G-code itself, as an OrcaSlicer post-processing step. You print
a small test, rate each spot on a local web page, and a script adjusts the map. Repeat until
the first layer looks right everywhere.

## Does this fit my printer?

Tested on the Adventurer 3 **Lite**, firmware 1.2.5. The bed map probably works on other
Adventurer 3 models. The firmware patches (optional, see below) only accept the Lite 1.2.5
program and refuse anything else. Needs OrcaSlicer (tested on 2.5.3) and Python 3.8+. Works on
macOS, Windows, and Linux.

## Easiest way: let an AI assistant set it up

Clone this repo, open the folder in Claude Code (or another coding assistant that can run
commands), and say:

> Set up the AD3 bed mesh for me. Follow AGENTS.md.

It will ask a few questions (your OS, printer IP, filament, etc.), run the setup, and walk
you through printing and rating the first test.

## Set it up by hand

1. Clone or download this repo. Note the full path to `ad3/ad3_mesh.py` — you'll need it for
   OrcaSlicer.
2. On the printer's touchscreen: **Setting → Calibration**. Go through it as usual, but when
   it asks **"continue and complete the auto-calibration?"**, answer **No**. This sets one
   height from the centre and leaves the rest of the bed uncorrected — the map (below) handles
   that instead.
3. `python3 ad3/set_3mf_script.py` — points the included test prints at your copy of
   `ad3_mesh.py`.
4. Open `test-prints/5x5 test (25 squares) ...3mf` in the OrcaSlicer **app** (not the command
   line), pick your printer and filament profile, slice, and print it.
5. `python3 ad3/ad3_status.py --ip <your printer's IP>`, then open
   `http://localhost:8765/bed` in a browser. Pick the matching tab, rate each square, and
   Save.
6. `python3 ad3/ad3_mesh_update.py --dry-run` to preview the change, then run it again
   without `--dry-run` to apply it.
7. Re-slice (in the app) and reprint; repeat until everything rates "good". Suggested order:
   5×5, then the 4×4 in-between test, then the 7×7 brim test.
8. Once it's good, add the post-processing line to your own regular Orca print profile(s) so
   every print gets the map — see `docs/orca-setup.md`.

## How it works

- The printer's own correction is turned off; the map lives in the G-code instead.
- `ad3/ad3_mesh.py` applies the map in full near the bed, fading to nothing by 3 mm up.
- Moves are split and height-only lines are corrected too (the printer's own correction
  skips those — one of its bugs).
- `ad3/ad3_mesh_update.py` turns a rating round into a map change, filling in unmeasured spots
  from their neighbours.
- Full details: `docs/how-it-works.md`.

## Optional: firmware patches

The bed map above works with the printer's own 9-point correction switched off, and that's
all most people need. If you'd rather also get the printer's own correction working properly
(for example to use it as a quick coarse levels before the map, or just because you prefer
the touchscreen flow), `firmware/` has three small, optional patches for that correction's
own bugs:

- **Fade by height, not move count** — stock fades out the correction after 10 Z changes in
  the file, which a slicer's z-hops burn through in seconds; the patch fades it by actual
  height instead.
- **Finer calibration arrows** — 0.02 mm per tap instead of 0.1 mm.
- **Honest front-middle point** — stock throws away the measured front-middle calibration
  point and substitutes an average of the front corners; the patch keeps what you measured.

These patch the printer's main program only (never the motion board, kernel, or startup
script), and only for the Adventurer 3 Lite on firmware 1.2.5 — the build script checks and
refuses anything else. See `firmware/README.md` for install/undo steps and `firmware/FINDINGS.md`
for how all of this was worked out.

## Rating

| Rating | Means |
|---|---|
| − (too close) | thin, see-through, rough, possible clicking — 0.03 mm per level |
| 0 (good) | flat, solid, matte |
| + (too far) | round lines, gaps, loose — 0.03 mm per level |

Full guide, including the test-print settings table: `docs/rating-guide.md`.

## Files

| Path | What it is |
|---|---|
| `ad3/ad3_mesh.py` | OrcaSlicer post-processing script that applies the map |
| `ad3/ad3_mesh.json` | the bed map (ships flat) |
| `ad3/ad3_mesh_update.py` | turns a saved rating round into a map update |
| `ad3/ad3_status.py` | read-only printer status page + the bed-test rating page |
| `ad3/set_3mf_script.py` | points the test-print 3MFs at your copy of `ad3_mesh.py` |
| `test-prints/` | the 5×5, 4×4, and 7×7 test prints |
| `firmware/` | optional firmware patches (see `firmware/README.md`) |
| `docs/` | how it works, rating guide, Orca setup, troubleshooting |
| `examples/ad3_mesh_example.json` | a real tuned map from one printer, for reference only |

## Safety

The status page (`ad3_status.py`) only ever sends read-only printer commands (see its
`READ_ONLY` list) — it can't move, heat, pause, or cancel anything. Nothing here changes a
printer setting; the only printer-side step is answering **No** during calibration, which you
do by hand on the touchscreen. The `firmware/` folder is entirely optional.

## When to start over

Redo the centre-only calibration (and expect to re-tune the map a bit) after: answering
**Yes** through a full calibration by mistake, a new bed plate, a nozzle change, or moving the
printer to a new surface.

## Credits

Built from reverse-engineering and testing on one Adventurer 3 Lite. Not affiliated with or
endorsed by FlashForge. MIT licensed — see `LICENSE`.
