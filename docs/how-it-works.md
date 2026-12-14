# How it works

The printer's own 9-point bed correction has a few bugs (see `firmware/FINDINGS.md`) that
make it unreliable with a modern slicer's z-hops. This repo works around all of them by
turning that correction off and doing the correction in the G-code itself, as an OrcaSlicer
post-processing step.

## The map

`ad3/ad3_mesh.json` holds a grid of points across the bed — by default 9×9, 15 mm apart, from
−60 to +60 mm in both X and Y, with (0, 0) at the bed centre. Each point's `z` value is how
many mm to **raise** the nozzle there (negative lowers it). A larger or smaller grid works
too; the script reads whatever shape is in the file.

## What `ad3_mesh.py` changes

For every `G0`/`G1` move in the G-code:

- The correction is applied in **full** up to Z 0.4 mm, then fades straight down to **zero**
  by Z 3.0 mm. Above that, nothing is touched.
- Between grid points, the correction is found by bilinear interpolation; outside the grid,
  the nearest edge value is used.
- A move longer than 10 mm, while still inside the fade range, is split into shorter pieces so
  each piece gets its own correction instead of one value for the whole move.
- A line that sets only Z (no X/Y — this is what a z-hop travel move looks like) gets the
  correction for wherever the head currently is in X/Y. This matters because the printer's own
  correction (when it's on) skips these lines entirely, which was one of the original bugs.
- Speed (`F`) and extrusion (`E`) are left alone; only `Z` changes.
- Everything else in the file (comments, other G/M codes, moves above the fade height) passes
  through unchanged.

## Turning a rating round into a map update

`ad3/ad3_mesh_update.py` reads the most recent saved test (or a round number you give it) from
`ad3/bed_tests.json` and adjusts the map:

- **5×5** layout (25 squares): maps onto the grid's even rows/columns.
- **4×4** layout (16 squares, in between the 5×5 spots): maps onto the odd rows/columns.
- **7×7** layout (49 brim patches): these sit between grid points entirely, so each rating is
  spread across the nearby grid points by the same bilinear interpolation used for printing,
  and every grid point ends up marked "measured" after one 7×7 round.

Each rated square moves its grid point(s) by `-rating × step` (default step 0.03 mm per
level; a "too far" rating lowers the nozzle, a "too close" rating raises it). Any grid point
that's never been directly measured is filled in afterward from its measured neighbours —
straight left/right or up/down pairs first (so a flat unmeasured area keeps its shape),
diagonal pairs next, and any single measured neighbour as a last resort at the edges.

The map before each update is kept as `ad3_mesh_before_round<N>.json`, so nothing is lost if a
round makes things worse.

## Why the printer's own correction has to be off

With the printer's correction on (answered "Yes" through the full 9-point calibration) and
this map also on, the two corrections would add together rather than agreeing — the bed would
end up over- or under-corrected depending on where the two disagree. Calibrating the centre
only and answering "No" turns the printer's own correction off, leaving one height reference
(the centre) for the printer to home from, with this repo's map doing the rest.

## Local fixes ("patches")

The map format also supports an optional `"patches"` list, for a one-off fix to a specific
spot the 9×9 grid doesn't capture well — for example a single strip of a model that prints
thin regardless of the surrounding grid. Each patch is a line segment with a half-width and a
raise/lower amount that blends smoothly to zero over a feather distance beyond it. Day-to-day
tuning shouldn't need this; it's here for edge cases the regular grid can't reach without
over-fitting a small local measurement to the whole bed.
