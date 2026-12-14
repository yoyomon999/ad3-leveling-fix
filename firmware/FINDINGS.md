# How the stock leveling works (reverse-engineering notes)

These notes come from reading the Adventurer 3 Lite's main program (`finder-rush-mips`,
firmware 1.2.5), read-only, with a disassembler. No code from that program is reproduced
here, only what it does.

## The switch

The 9-point "auto-calibration" correction has its own on/off flag, `autoCalibration-switch`,
stored on the printer. It is **not** shown anywhere on the touchscreen as a switch — it's set
by how you answer the calibration flow:

- Setting → Calibration visits back-left, back-middle, back-right, middle-right, then the
  **centre**, then asks "Do you want to continue and complete the auto-calibration?"
- **Yes** → it measures the remaining 4 points (middle-left, front-left, front-middle,
  front-right) and turns the switch **ON**.
- **No** → it stops there and turns the switch **OFF**. Only the centre height is used.

This is why "calibrate the centre only, answer No" gives the printer's own correction nothing
to do, leaving the full bed shape for `ad3/ad3_mesh.py` to handle instead.

## What ON actually corrects

When the switch is ON, the firmware builds flat planes between the 9 measured points
(`CalibrationAlgorithm::createPlane`) and looks up a Z correction for any X/Y
(`getValueOfZAxisAfterCalibration`). But it only rewrites a line's Z if that line is a `G1`
move under 50 characters, with **both** X and Y present, no `;` in it, and a nominal Z under
10 mm. A line with only Z (no X/Y) — which is exactly what a z-hop travel move looks like —
is left alone.

Two bugs compound that:

- **Front-middle is thrown away.** `initNinePointValue` overwrites the measured front-middle
  point with the average of the two front corners. Changing the front-middle calibration value
  on its own does nothing; you have to move both front corners to shift it.
- **The correction fades out by a move count, not by height.** The firmware counts every Z
  change under 10 mm and applies `(1 − count/10)` of the correction, reaching zero once the
  count hits 10. A slicer's z-hops burn through that count in the first few seconds of a print,
  so almost the entire print gets little or no correction even with the switch ON.

## Saving a calibration point

Each point is stored as `screen value − 3`, and `AutoCalibration::saveAllPointValue` then
shifts **every** stored point by the same amount, based on the difference between two of the
points at save time. So the 9 stored numbers are relative to each other and to the previous
calibration, not absolute heights — which is part of why manually nudging a value "2 mm high"
by itself doesn't produce a 2 mm change in the print.

## Where the calibration enters printing

Before streaming a file, the firmware homes and sends a line equivalent to
`G92 X80 Y-75 Z(150 − lowest stored point) A0 B0` (`BuildPrint::checkReturnHomeDone`), then
streams the file's own G/M lines. The 9 points are modelled at the corners (±75 mm) even
though the head visits them at ±70 mm.

## Calibration screen state

`Setting`'s calibration screen is created once per power-on and reused afterward. Its
progress state is only reset by the constructor, so after one completed run (Yes or No), a
second calibration in the **same power-on** only re-measures the centre — it doesn't restart
the full 9-point flow. The screen's state is cleared when a print starts, or by a power cycle.
That's worth knowing if a calibration seems to "stick" at centre-only.

## Why this repo doesn't try to re-fix it in firmware

The optional patches in this folder fix three of the problems above directly in the firmware
(see README.md). An earlier attempt also patched the "no X/Y" case so z-hop lines would get
corrected too — it worked in simulation but made real clicking/skipping worse on the printer,
so it isn't included. Doing the full correction in OrcaSlicer's post-processing step instead
(`ad3/ad3_mesh.py`, with the printer's own correction switched off) turned out to be more
reliable in practice, which is the method this repo leads with.
