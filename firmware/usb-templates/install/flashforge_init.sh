#!/bin/sh
# AD3 Lite patch 1+2+3 (height fade + 0.02 mm arrows + measured front-middle point) - INSTALL.
# Run by the printer's /opt/auto_run.sh at power-on from the USB stick.
# Replaces ONLY /opt/finder_rush/exe/finder-rush-mips, after checking every MD5.
# Accepts the stock 1.2.5 program, patch 1, 1+2 or 1+2+3+4 as the starting point (used to go back from patch 4).
# The stock program is kept as finder-rush-mips.stock (saved now if not saved before).
# Always ends with exit 1 so the printer carries on booting with the result.
ROOT="${AD3_TEST_ROOT:-}"
STICK=`dirname "$0"`
EXE="$ROOT/opt/finder_rush/exe/finder-rush-mips"
STOCK_MD5=df3e4a4ec07e90fe1046464173e9d404
P1_MD5=005c119f2d397bf86a15ce9e9204717d
NEW_MD5=7f3770e4b2703508683b11dcd7de2602
P12_MD5=30d65a6ae325b0aa985504200003571e
P1234_MD5=f885e680fee802b8a7c347322966128a
NEW="$STICK/ad3_patch3/finder-rush-mips"
LOG="$STICK/ad3_patch3_install_log.txt"
md5() { if command -v md5sum >/dev/null 2>&1; then md5sum "$1" | cut -d' ' -f1; else md5 -q "$1"; fi; }
log() { echo "$*" >> "$LOG"; }
log "---- install started (args: $*)"
[ -z "$ROOT" ] && [ "`uname -m`" != "mips" ] && { log "not the printer (uname -m), stopping"; exit 1; }
[ -n "$1" ] && [ "$1" != "Adventurer3-Lite" ] && { log "machine is $1, not Adventurer3-Lite, stopping"; exit 1; }
[ -f "$EXE" ] || { log "no $EXE, stopping"; exit 1; }
[ -f "$NEW" ] || { log "patched file missing on stick, stopping"; exit 1; }
CUR=`md5 "$EXE"`
log "installed program md5: $CUR"
if [ "$CUR" = "$NEW_MD5" ]; then log "patch 1+2+3 already installed, nothing to do"; sync; exit 1; fi
if [ "$CUR" != "$STOCK_MD5" ] && [ "$CUR" != "$P1_MD5" ] && [ "$CUR" != "$P12_MD5" ] && [ "$CUR" != "$P1234_MD5" ]; then log "installed program is not stock 1.2.5, patch 1, 1+2 or 1+2+3+4, stopping (nothing changed)"; sync; exit 1; fi
if [ "`md5 "$NEW"`" != "$NEW_MD5" ]; then log "patched file on stick is damaged (md5), stopping"; sync; exit 1; fi
# stock copy: keep the one patch 1 saved, or save it now from a stock install
if [ ! -f "$EXE.stock" ] || [ "`md5 "$EXE.stock"`" != "$STOCK_MD5" ]; then
    if [ "$CUR" = "$STOCK_MD5" ]; then cp "$EXE" "$EXE.stock" && sync; fi
fi
if [ -f "$EXE.stock" ] && [ "`md5 "$EXE.stock"`" = "$STOCK_MD5" ]; then log "stock copy present: $EXE.stock"
else log "WARNING: no stock copy on the printer; the stock .tgz update is the way back"; fi
PREV="$EXE.prev"; cp "$EXE" "$PREV" && sync
cp "$NEW" "$EXE.new" && chmod a+x "$EXE.new" && sync
if [ "`md5 "$EXE.new"`" != "$NEW_MD5" ]; then rm -f "$EXE.new"; log "copy to printer damaged, stopping (nothing changed)"; sync; exit 1; fi
mv -f "$EXE.new" "$EXE" && sync
FINAL=`md5 "$EXE"`
log "installed program md5 now: $FINAL"
if [ "$FINAL" = "$NEW_MD5" ]; then log "PATCH 1+2+3 INSTALLED OK"; rm -f "$PREV"; else
    cp "$PREV" "$EXE"; chmod a+x "$EXE"; sync; log "install check failed: previous program put back (md5 `md5 "$EXE"`)"
fi
sync
exit 1
