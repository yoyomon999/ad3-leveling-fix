# Rating guide

The bed test page (`http://localhost:8765/bed`) shows the plate from above with the **back of
the plate at the top of the page** and the front (door side) at the bottom — match that to how
you're looking at the printer when you read the real print.

## Rating scale

Click a square, then pick how it looks, from very close to very far. A square you don't mark
counts as "good" (0).

| Rating | Means | Looks like |
|---|---|---|
| very close (−3) / close (−2) / a bit close (−1) | nozzle too close to the bed there | thin, see-through, rough or sandpapery; shiny, flattened lines; possible extruder clicking |
| good (0) | correct | flat, solid, lines just touching, matte |
| a bit far (+1) / far (+2) / very far (+3) | nozzle too far from the bed there | round separate lines with gaps, loose, peels up easily |

For the 7×7 brim test specifically: **too far** shows as gaps between the 7 lines, round or
loose lines, or lines that lift/don't stick; **too close** shows as the 7 lines flattened into
one shiny sheet, see-through or rough, ridges pushed up between lines, or clicking.

If the **centre square** isn't good, redo the centre-only calibration on the printer (step 2
in the README) rather than adjusting the map — the map corrects relative to the centre, so a
wrong centre throws off every reading.

## Suggested test order

1. **5×5** (25 squares) first — coarse pass, gets most of the bed close.
2. **4×4 in-between** (16 squares) next — fills in the midpoints the 5×5 test skips.
3. **7×7 brim** (49 patches) last — finer check using thin single-line patches like a model's
   actual brim/first-layer lines, good for confirming the map before a real print.

Repeat any of them as needed; each round only moves the grid points it measured plus fills
in their unmeasured neighbours, so re-running a round later just refines things further.

## Test prints

| File | Layout | Filament | Nozzle temp | Layer height | First-layer speed | About |
|---|---|---|---|---|---|---|
| `5x5 test (25 squares) PLA.3mf` | 5×5 | PLA | 215 °C | 0.2 mm | 15 mm/s | ~13 min, ~1 g |
| `5x5 test (25 squares) SILK.3mf` | 5×5 | Silk | 220 °C | 0.2 mm | 15 mm/s | ~13 min, ~1 g |
| `4x4 in-between test (16 squares) SILK.3mf` | 4×4 | Silk | 220 °C | 0.2 mm | 15 mm/s | ~9 min |
| `7x7 brim test (49 patches) SILK.3mf` | 7×7 | Silk | 220 °C | 0.2 mm | 10 mm/s | ~30 min, ~1.5 g |

Pick whichever filament profile matches what's loaded in the printer; the PLA and SILK
versions of the 5×5 test are otherwise identical. On the bed test page, pick the matching tab
("25 squares (5×5)", "16 in-between (4×4)", or "49 brim patches (7×7)") **before** rating, so
the save is tagged with the right layout.
