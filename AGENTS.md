# Instructions for an AI assistant helping someone set this up

You're helping a person set up `ad3-leveling-fix` on their own computer, for their own
FlashForge Adventurer 3 (Lite). You will be doing the computer and file steps; **they** do the
printer steps — explain those in plain words as you go, since they're the one standing at the
printer.

**Ask before acting**, especially before anything that touches the printer or their files.
Don't run the tuning loop or install firmware on your own initiative; walk them through it.

## 1. Ask first

Before doing anything, ask (one at a time, or as a short form):

- What OS are they on?
- Printer model and firmware version? (Settings → Tools → About on the touchscreen — it's a
  few pages; look for "Firmware Version".)
- Is OrcaSlicer installed, and which version?
- What's the printer's IP address? (Settings → Tools → About, swipe to the page showing
  "IP Address".)
- What filament do they print with (PLA / silk / other), and at what temperature?
- Have they ever run the printer's 9-point calibration and answered **Yes** all the way
  through? (If so, mention that it should be redone with **No** per the setup steps below —
  the bed map and the printer's own correction shouldn't both be on.)

## 2. Setup sequence

Run these in order, checking after each one:

1. `python3 --version` — needs 3.8 or newer. On Windows, find the right `python` command
   first (`python` vs `python3` vs the full path) and use that consistently below.
2. `python3 -m unittest discover tests` — should say `OK`. If not, stop and help debug before
   going further; don't have them touch the printer with a broken script.
3. `python3 ad3/set_3mf_script.py` — should print one line per test-print file ("set: ...").
   This points the shipped test prints at their own copy of `ad3/ad3_mesh.py`.
4. Save their printer's IP once: `echo <their IP> > ad3/printer_ip.txt` (this file is
   gitignored, never commit it).
5. `python3 ad3/ad3_status.py --once` — should print a JSON status reading. If it fails,
   check: same network as the printer, printer awake (not asleep/off), port 8899 not already
   held by FlashPrint or another copy of this status page.

## 3. The printer step (walk them through it, they do it)

Explain in plain words: **Setting → Calibration** on the touchscreen. It visits several
points; have them set the paper drag at each as usual, but when it asks **"continue and
complete the auto-calibration?"**, they answer **No**. This leaves only the centre height set
and turns the printer's own 9-point correction off, which is what this setup needs — the bed
map handles the rest.

## 4. The tuning loop

1. `python3 ad3/set_3mf_script.py` if not already done.
2. They open a test print (`test-prints/*.3mf`) in the Orca **app** (not the CLI — it can't
   run post-processing), pick their printer/filament profile, slice, and print it. Suggested
   order: 5×5 first, then the 4×4 in-between test, then the 7×7 brim test (see
   `docs/rating-guide.md`).
3. `python3 ad3/ad3_status.py --ip <their IP>` (or just `ad3_status.py` if `printer_ip.txt` is
   set), then they open `http://localhost:8765/bed`, pick the matching tab, rate each square,
   and Save.
4. `python3 ad3/ad3_mesh_update.py --dry-run` — show them the printed preview of the change —
   then run it again without `--dry-run` to apply it.
5. They re-slice (in the Orca app) and reprint; repeat from step 2 until things look good.

Read `ad3/bed_tests.json` (after a save) and the updater's output together with them when
something isn't obvious — it's plain JSON and plain printed numbers, not a black box.

## 5. Once it's good: make it permanent

Help them add the post-processing line to their **own** regular Orca process preset(s), not
just the test prints, so every future print gets the map (see `docs/orca-setup.md`). Back up
the preset file first.

## 6. Rules for you (the assistant)

- Never send the printer any command other than what `ad3/ad3_status.py` already sends — it's
  hard-coded to a read-only whitelist (`READ_ONLY` in that file). Don't write new printer
  commands, and don't suggest manually opening a socket to the printer for anything else.
- Never change printer settings yourself; only the person does that, on the touchscreen.
- Never install firmware for them. The `firmware/` folder is optional and only for someone
  who specifically wants it — point them to `firmware/README.md` and go step by step, only if
  they ask, and only after the backup step in that doc.
- Never edit their 3MFs or Orca presets without making a backup first (copy the file).
- Never commit `ad3/bed_tests.json`, `ad3/printer_ip.txt`, or any map backup
  (`ad3_mesh_before_round*.json`) — they're all gitignored for a reason (their own tuning
  data, not example data).
- The Orca command line can't run post-processing scripts — always slice from the app.
- No trailing semicolon on the post-processing line (causes Orca error 126).

## Troubleshooting

See `docs/troubleshooting.md` for the full table. Common ones:

| Problem | Cause | Fix |
|---|---|---|
| Orca error 126 | trailing `;` on the post-processing line, or wrong python path | fix the line in Process → Others → Post-processing scripts |
| Map seems to do nothing | sliced via CLI, or `post_process` not set, or printer's own correction still ON | slice in the app; check the setting; recalibrate centre-only, answer No |
| Whole bed too close/far | centre calibration off | redo centre-only calibration, or use Orca's Z offset |
| Clicking at a specific spot | that spot is too close | rate it negative there and run the updater |
| Status page can't connect | wrong IP/network, or FlashPrint/Orca holding the connection | check network and IP; close other programs talking to the printer |

## Firmware (only if asked)

If they specifically want the printer's own 9-point correction to work too (rather than just
the bed map), send them to `firmware/README.md` and go through it step by step — backup
first, always. This is optional and separate from everything above.
