"""Patch 1 + 2 + 3 for the AD3 Lite 1.2.5 main program (finder-rush-mips).
Patch 1: leveling correction fades by height.      (make_patch1.py)
Patch 2: calibration arrow step 0.1 -> 0.02 mm.    (make_patch2.py)
Patch 3: use the measured front-middle point.
  CalibrationAlgorithm::initNinePointValue stores point 8 (front-middle) from the
  calibration file at +0x100, then overwrites it with (point 7 + point 9) * 0.5 at
  0x55b630 (sw $v0, 0x100($s0)). That store becomes a nop, so the measured value stays.
  Point 8 is modelled at (0, -70), where it is measured.
Usage: python3 make_patch3.py <stock finder-rush-mips> <output file>
"""
import sys, os, struct, hashlib, importlib.util
here = os.path.dirname(os.path.abspath(__file__))
def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(here, filename))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
p1 = load("p1", "make_patch1.py")
p2 = load("p2", "make_patch2.py")

PATCHES = p1.PATCHES + [
    (p2.STEP_VADDR, p2.OLD_STEP, p2.NEW_STEP, "arrow step 0.1 -> 0.02 mm"),
    (0x55b630, struct.pack("<I", 0xAE020100), struct.pack("<I", 0), "keep measured front-middle (sw $v0,0x100($s0) -> nop)"),
]

def main(src, dst):
    data = bytearray(open(src, "rb").read())
    if hashlib.md5(data).hexdigest() != p1.STOCK_MD5:
        sys.exit("input is not the stock 1.2.5 finder-rush-mips; refusing")
    for vaddr, old, new, what in PATCHES:
        o = p1.off(vaddr)
        if bytes(data[o:o+len(old)]) != old:
            sys.exit(f"original bytes differ at {hex(vaddr)} ({what}); refusing")
        data[o:o+len(new)] = new
        print(f"patched {hex(vaddr)}: {what}")
    open(dst, "wb").write(data)
    print("md5", hashlib.md5(data).hexdigest())

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
