# OrcaSlicer setup

## The post-processing line

OrcaSlicer: **Process → Others → Post-processing scripts**. One line, no trailing semicolon
(Orca appends the G-code file path itself — a trailing `;` makes it try to run an empty
command, which fails with "Error code 126… permission denied"):

```
"<path to python3>" "<full path to this repo>/ad3/ad3_mesh.py"
```

Typical python3 paths:
- macOS / Linux: `/usr/bin/python3`
- Windows: wherever you installed Python, e.g. `C:\Users\you\AppData\Local\Programs\Python\Python311\python.exe`

`python3 ad3/set_3mf_script.py` sets this automatically on the test-print 3MFs, using
`sys.executable` as the python path by default (pass `--python` to use a different one).

## The CLI can't run it

OrcaSlicer's command-line slicing refuses post-processing scripts outright. Always slice from
the **app**, not the CLI, or the map never gets applied.

## Adding it to your own print profiles

The test prints already have the line set. To get the map on every print, add the same line
to your regular process preset(s):

1. Back up your preset file first (just copy it somewhere).
2. In Orca: **Process → Others → Post-processing scripts** → paste the line above → save the
   preset.
3. Or edit the preset JSON directly (`"post_process"` key), then restart Orca to load it:
   - macOS: `~/Library/Application Support/OrcaSlicer/user/default/process/`
   - Windows: `%APPDATA%\OrcaSlicer\user\default\process\`
   - Linux: `~/.config/OrcaSlicer/user/default/process/`
4. An already-saved `.3mf` project keeps its own copy of this setting — re-select the process
   profile, or re-paste the line into that project, if an old project isn't picking it up.

## Which printer profile

Use whichever Orca printer profile you already use for the Adventurer 3 (Lite); this repo
doesn't need a special profile, just the post-processing line above.

## If the whole bed is uniformly too close or too far

That's usually a calibration or nozzle-height issue, not a map issue — redo the centre-only
calibration (README step 2), or use Orca's own **Z offset** printer setting as a quick
whole-bed shift. Save the map adjustments for spots that differ from the rest of the bed.

## Re-slice after every map change

The G-code keeps whatever map it was sliced with — `ad3_mesh_update.py` changes the map file
on disk, not any G-code you already generated. Re-slice (in the app) after every map update,
before printing again.
