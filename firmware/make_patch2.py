"""Patch 1 + 2 for the AD3 Lite 1.2.5 main program (finder-rush-mips).
Patch 1: leveling correction fades by height (see make_patch1.py).
Patch 2: calibration arrow step 0.1 mm -> 0.02 mm.
  The step is the double at 0x633060 (0.1). Only the arrow handlers of the
  9-point screen (AutoCalibration::on_Zp/on_Zm_pressed) and the single-point
  screen (ExtruderCalibration::on_Zp/on_Zm_pressed) load it, so changing the
  value changes only the arrow step. The screen already shows 2 decimals.
Usage: python3 make_patch2.py <stock finder-rush-mips> <output file>
"""
import sys, os, struct, hashlib, importlib.util
here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("p1", os.path.join(here, "make_patch1.py"))
p1 = importlib.util.module_from_spec(spec); spec.loader.exec_module(p1)

STEP_VADDR = 0x633060
OLD_STEP = struct.pack("<d", 0.1)
NEW_STEP = struct.pack("<d", 0.02)

def main(src, dst):
    data = bytearray(open(src, "rb").read())
    if hashlib.md5(data).hexdigest() != p1.STOCK_MD5:
        sys.exit("input is not the stock 1.2.5 finder-rush-mips; refusing")
    for vaddr, old, new, what in p1.PATCHES + [(STEP_VADDR, OLD_STEP, NEW_STEP, "arrow step 0.1 -> 0.02 mm")]:
        o = p1.off(vaddr)
        if bytes(data[o:o+len(old)]) != old:
            sys.exit(f"original bytes differ at {hex(vaddr)} ({what}); refusing")
        data[o:o+len(new)] = new
        print(f"patched {hex(vaddr)}: {what}")
    open(dst, "wb").write(data)
    print("md5", hashlib.md5(data).hexdigest())

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
