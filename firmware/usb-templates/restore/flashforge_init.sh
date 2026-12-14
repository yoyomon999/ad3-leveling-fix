#!/bin/sh
# AD3 Lite - RESTORE the stock 1.2.5 program.
# Puts back /opt/finder_rush/exe/finder-rush-mips.stock (saved by the install script),
# after checking its MD5. If that copy is missing, use the stock .tgz update instead.
# Always ends with exit 1 so the printer carries on booting.
ROOT="${AD3_TEST_ROOT:-}"
STICK=`dirname "$0"`
EXE="$ROOT/opt/finder_rush/exe/finder-rush-mips"
STOCK_MD5=df3e4a4ec07e90fe1046464173e9d404
LOG="$STICK/ad3_restore_log.txt"
md5() { if command -v md5sum >/dev/null 2>&1; then md5sum "$1" | cut -d' ' -f1; else md5 -q "$1"; fi; }
log() { echo "$*" >> "$LOG"; }
log "---- restore started (args: $*)"
[ -z "$ROOT" ] && [ "`uname -m`" != "mips" ] && { log "not the printer, stopping"; exit 1; }
if [ "`md5 "$EXE"`" = "$STOCK_MD5" ]; then log "stock program already installed, nothing to do"; sync; exit 1; fi
SRC="$EXE.stock"
[ -f "$SRC" ] && [ "`md5 "$SRC"`" = "$STOCK_MD5" ] || SRC="$STICK/ad3_patch1/finder-rush-mips.stock"
if [ -f "$SRC" ] && [ "`md5 "$SRC"`" = "$STOCK_MD5" ]; then
    cp "$SRC" "$EXE.new" && chmod a+x "$EXE.new" && sync
    [ "`md5 "$EXE.new"`" = "$STOCK_MD5" ] && mv -f "$EXE.new" "$EXE" && sync
    log "program md5 now: `md5 "$EXE"`"
    [ "`md5 "$EXE"`" = "$STOCK_MD5" ] && log "STOCK PROGRAM RESTORED OK" || log "restore failed: use the stock Adventurer3-Lite .tgz update"
else
    log "no good stock copy found: use the stock Adventurer3-Lite .tgz update"
fi
sync
exit 1
