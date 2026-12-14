# Firmware patches (optional, advanced)

**Optional.** The bed map (`ad3/`) works on a completely stock printer. These patches only
fix the printer's own 9-point correction, which the main setup turns off anyway. Only use
this if you specifically want the printer's own correction to work, or want its calibration
arrows finer.

**At your own risk.** This replaces the printer's main program with a byte-patched copy you
build yourself. Only for the Adventurer 3 **Lite** on firmware **1.2.5** — the patch scripts
check the file they're patching and refuse to run on anything else. It never touches the
motion board, the kernel, u-boot, or the startup script (`auto_run.sh`).

## What the patches do

| Patch | Fixes |
|---|---|
| 1 | The 9-point correction fades out after 10 Z changes in the file, not by height. A slicer's z-hops use that up in seconds, so almost the whole print gets no correction. Patch 1 makes it fade by height instead (full at the bed, down to nothing by 10 mm). |
| 2 | The calibration screen's up/down arrows move 0.1 mm per tap. Patch 2 makes them 0.02 mm, for finer calibration. |
| 3 | The firmware throws away the measured front-middle calibration point and substitutes the average of the two front corners. Patch 3 keeps the measured value. |

Patch 3 always includes 1 and 2 (they're built as one combined patch). Who benefits: anyone
who wants to use the printer's own 9-point correction (answer **Yes** through the full
calibration) instead of, or alongside, this repo's bed map. If you do use the map with
patch 2 installed, you still get the finer centre-calibration step. See `FINDINGS.md` for how
all of this was worked out.

An earlier patch 4 (correcting Z-only lines, like z-hops, in firmware) was built and tested
in simulation, but made clicking and skipped areas worse on the real printer. It is **not**
included here.

## Getting the stock firmware

Download `Adventurer3-Lite-1.2.5-2.1-20230725.tgz` from FlashForge's official download page:
<https://www.flashforge.com/blogs/download-center/adventure-series>, under
"Related Firmware of The Adventurer 3 Lite" (listed there as Firmware_1.2.5-2.1). Don't use a
file from anywhere else. `build_usb.py` (below) checks its SHA-256 and refuses anything that
doesn't match `cbe96f5d0a3fde179dbcb4fce92a3b2a1415f13259780cfb0cbe6eb69f162945`, so if
FlashForge repackages the download later, the script will tell you rather than patching the
wrong file.

## Steps

1. **Backup first.** Build the backup USB folder and run it on the printer before changing
   anything:
   ```
   python3 firmware/build_usb.py Adventurer3-Lite-1.2.5-2.1-20230725.tgz /tmp/ad3-usb
   ```
   Copy the *contents* of `/tmp/ad3-usb/USB backup/` onto a FAT32 USB stick's top level
   (nothing else on the stick). Printer off → stick in → printer on. It boots a few seconds
   slower, then comes up normally. Printer off → stick out → check the stick for an
   `ad3_backup_<date>` folder.
2. **Install.** Copy the contents of `/tmp/ad3-usb/USB install/` onto the stick (remove the
   backup files first). Printer off → stick in → printer on → printer off → stick out. Open
   `ad3_patch3_install_log.txt` on the stick: the last line should read
   **PATCH 1+2+3 INSTALLED OK**. Anything else means nothing was changed (or the previous
   program was put back automatically).
3. **Take the stick out** once done — left in, the install script just says "already
   installed" at every boot, which is harmless but slower.
4. **Undo:** copy the contents of `/tmp/ad3-usb/USB restore stock/` onto the stick instead,
   then the same power cycle. `ad3_restore_log.txt` should end with
   **STOCK PROGRAM RESTORED OK**.
5. **Last resort:** the stock `.tgz` alone (unmodified, as downloaded) on the stick reinstalls
   the entire stock firmware, the normal FlashForge way.

## USB drive notes

- **FAT32**, files at the **top level** of the drive — not inside a folder.
- Remove any other `flashforge_init.sh` or `Adventurer3*.tgz` from the stick first; the
  printer's startup script only runs one of them.
- Take the drive out once a step is done.

**Warning:** the backup's `firmware/` folder (if you run that step) contains raw copies of the
printer's flash storage, which include your saved Wi-Fi password. Don't share or upload that
folder.
