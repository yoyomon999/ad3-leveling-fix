#!/bin/sh
# AD3 Lite read-only backup (step 1 of the firmware patch plan).
#
# The printer's /opt/auto_run.sh runs this from the USB stick at power-on,
# before the printer's main program starts. It ONLY READS the printer and
# writes copies onto the USB stick. It changes nothing on the printer.
#
# It always ends with "exit 1": for auto_run.sh that means "carry on booting
# normally". (exit 0 would make the printer sit and wait for a power cycle.)
#
# Not copied on purpose: Wi-Fi settings, cloud/Polar registration, RSA keys,
# passwords. Only their names show up in the file listings.

ROOT="${AD3_TEST_ROOT:-}"          # empty on the printer; set only for testing on a computer
STICK=`dirname "$0"`
STAMP=`date +%Y%m%d-%H%M%S 2>/dev/null || echo now`
OUT="$STICK/ad3_backup_$STAMP"
mkdir -p "$OUT" || exit 1
LOG="$OUT/backup_log.txt"

log() { echo "$*" >> "$LOG"; }

log "AD3 read-only backup, started $STAMP"
log "args: $*"
log "uname: `uname -a 2>&1`"

# --- 1. Calibration and settings files (small text files the program keeps) ---
mkdir -p "$OUT/settings"
for dir in "$ROOT/opt" "$ROOT/data"; do
    [ -d "$dir" ] || continue
    find "$dir" -type f \( \
        -name 'auto-calibration*' -o -name 'autoCalibration-switch*' -o \
        -name 'extruder-calibration*' -o -name 'select-extruder*' -o \
        -name 'language-config*' -o -name '*nozzle*' -o -name '*ozzleTemp*' -o \
        -name 'screwflag' -o -name '*.ini' -o -name '*.cfg' -o -name '*.conf' \
        \) -size -64k 2>/dev/null | while read f; do
        case "`basename "$f"`" in
            *wifi*|*Wifi*|*WIFI*|*wireless*|*cloud*|*Cloud*|*regist*|*Regist*|*polar*|*Polar*|*key*|*priv*|*.pem|*passwd*|*shadow*)
                log "skipped (private): $f"; continue ;;
        esac
        dest="$OUT/settings`echo "$f" | sed "s#^$ROOT##"`"
        mkdir -p "`dirname "$dest"`"
        cp "$f" "$dest" && log "copied: $f"
    done
done

# --- 2. The installed main program and start-up script (to compare with 1.2.5) ---
mkdir -p "$OUT/program"
for f in "$ROOT/opt/finder_rush/exe/finder-rush-mips" "$ROOT/opt/auto_run.sh" "$ROOT/opt/version" ; do
    [ -f "$f" ] && cp "$f" "$OUT/program/" && log "copied: $f"
done
( cd "$OUT/program" && for f in *; do
    [ -f "$f" ] || continue
    if command -v md5sum >/dev/null 2>&1; then md5sum "$f"; else md5 -r "$f"; fi
  done ) > "$OUT/program/md5.txt" 2>&1

# --- 3. Logs ---
if [ -d "$ROOT/data/log" ]; then
    mkdir -p "$OUT/log"
    for f in "$ROOT"/data/log/*; do
        [ -f "$f" ] && cp "$f" "$OUT/log/" && log "copied: $f"
    done
fi

# --- 4. Full read-only copy of the firmware ---
# Every partition of the built-in flash chip (u-boot, kernel, root file system,
# settings), read with dd. Reading only; nothing is written to the printer.
# NOTE: this raw copy includes the printer's saved Wi-Fi settings, so keep it private.
mkdir -p "$OUT/firmware"
if [ -f "$ROOT/proc/mtd" ]; then
    cp "$ROOT/proc/mtd" "$OUT/firmware/mtd_partitions.txt"
    grep '^mtd' "$ROOT/proc/mtd" | while read dev size erase name; do
        n=`echo "$dev" | sed 's/[^0-9]//g'`
        name=`echo "$name" | tr -d '"'`
        src="$ROOT/dev/mtd${n}ro"
        [ -e "$src" ] || src="$ROOT/dev/mtd${n}"
        if [ -e "$src" ]; then
            dd if="$src" of="$OUT/firmware/mtd${n}_${name}.bin" bs=64k 2>>"$LOG" && log "read: $src ($name)"
        fi
    done
fi
# Motion-board firmware files the updater leaves on the printer, and the radio calibration copy.
for f in "$ROOT"/opt/stm32/*.hex "$ROOT/opt/art.img"; do
    [ -f "$f" ] && cp "$f" "$OUT/firmware/" && log "copied: $f"
done
( cd "$OUT/firmware" && for f in *; do
    [ -f "$f" ] || continue
    if command -v md5sum >/dev/null 2>&1; then md5sum "$f"; else md5 -r "$f"; fi
  done ) > "$OUT/firmware/md5.txt" 2>&1

# --- 4b. The 3 most recent print files on the printer (to replay them in the emulator) ---
mkdir -p "$OUT/recent_prints"
# (the printer clock is unreliable, so also take every calibration test file by name)
ls -t "$ROOT"/data/*.gcode "$ROOT"/data/*.g "$ROOT"/data/*.gx 2>/dev/null | head -n 3 | while read f; do
    cp "$f" "$OUT/recent_prints/" && log "copied: $f"
done
for f in "$ROOT"/data/calibration_check*; do
    [ -f "$f" ] && cp "$f" "$OUT/recent_prints/" && log "copied: $f"
done

# --- 5. Listings only (names and sizes, no contents) ---
ls -laR "$ROOT/opt" > "$OUT/listing_opt.txt" 2>&1
ls -laR "$ROOT/data" > "$OUT/listing_data.txt" 2>&1
df > "$OUT/df.txt" 2>&1

log "finished `date +%H:%M:%S 2>/dev/null`"
sync
exit 1
