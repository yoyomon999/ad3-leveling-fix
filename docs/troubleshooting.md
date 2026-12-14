# Troubleshooting

| Problem | Likely cause | Fix |
|---|---|---|
| Orca error 126 ("permission denied") when slicing | Post-processing line ends in `;`, or the python path is wrong | Remove any trailing `;` from the post-processing line; check the python3 path exists (`python3 --version` at that exact path) |
| The map seems to have no effect on the print | Sliced with Orca's command line (post-processing doesn't run there); or the 3MF/preset has no `post_process` set; or the printer's own correction is still ON and fighting the map | Always slice from the Orca **app**; check **Process → Others → Post-processing scripts** shows the line; recalibrate centre-only and answer **No** |
| The whole bed is too close or too far, evenly | The centre calibration itself is off, or a Z-offset issue | Redo the centre-only calibration (answer No); or use Orca's **Z offset** printer setting for a quick whole-bed shift |
| Extruder clicking at the front (or another specific area) | That area is too close in the map | Rate it "too close" (negative) on the bed test page and run `ad3_mesh_update.py` |
| Status page says "can't reach printer" / won't connect | Wrong IP, different network, or FlashPrint/Orca already holding the printer's connection | Check the printer and computer are on the same network; confirm the IP (Tools → About on the touchscreen, swipe to "IP Address"); close FlashPrint if it's connected to the printer |
| `ad3_mesh_update.py` exits saying "No saved tests yet" | No test has been rated and saved on the bed page yet | Print a test, rate it on `http://localhost:8765/bed`, click Save, then re-run the updater |
