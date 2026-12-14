"""Patch 1 for the AD3 Lite 1.2.5 main program (finder-rush-mips):
make the 9-point leveling correction fade by HEIGHT (full at the bed, 0 at 10 mm)
instead of by a count of Z changes (which Orca's z-hops use up in the first seconds).

Usage: python3 make_patch.py <stock finder-rush-mips> <output file>
Refuses to run unless the input is the exact stock 1.2.5 file (MD5 check),
and checks every original instruction before replacing it.
"""
import sys, hashlib, struct

STOCK_MD5 = "df3e4a4ec07e90fe1046464173e9d404"
# ELF load segment holding .text: vaddr 0x400000 <-> file offset 0 (checked below)
def off(vaddr): return vaddr - 0x400000

def w(*words): return b"".join(struct.pack("<I", x) for x in words)
NOP = 0x00000000

PATCHES = [
    # 1) getCalibrationPoint start: "if count >= 10: return line unchanged" -> removed
    (0x55bdc4, w(0x10400128), w(NOP),
     "beqz $v0,0x55c268 -> nop"),
    # 2) fade factor: ratio = count / 10  ->  ratio = Z / 10.0
    (0x55c330,
     w(0x8E040004,   # lw   $a0, 4($s0)        count
       0x58800000 | ((0x55c65c - 0x55c338) >> 2),  # blezl $a0, 0x55c65c
       0x8E040008,   # lw   $a0, 8($s0)
       0x8E170000,   # lw   $s7, ($s0)
       0x0097182A,   # slt  $v1, $a0, $s7
       0x50600000 | (((0x55c65c - 0x55c348) >> 2) & 0xffff),  # beql $v1,$zero,0x55c65c
       0x8E040008,   # lw   $a0, 8($s0)
       0x0C1D0E40,   # jal  __floatsisf (0x743900)
       NOP,
       0x02E02021,   # move $a0, $s7
       0x0C1D0E40,   # jal  __floatsisf
       0x0040B821,   # move $s7, $v0
       0x00402821,   # move $a1, $v0
       0x0C1D0FE4,   # jal  __divsf3 (0x743f90)
       0x02E02021),  # move $a0, $s7
     w(0x8E040008,   # lw   $a0, 8($s0)        current Z
       0x3C050064,   # lui  $a1, 0x64
       0x0C1D0FE4,   # jal  __divsf3           Z / 10.0
       0x8CA51AEC,   # lw   $a1, 0x1aec($a1)   10.0 (delay slot)
       NOP, NOP, NOP, NOP, NOP, NOP, NOP, NOP, NOP, NOP, NOP),
     "fade factor count/10 -> Z/10.0"),
]

def main(src, dst):
    data = bytearray(open(src, "rb").read())
    if hashlib.md5(data).hexdigest() != STOCK_MD5:
        sys.exit("input is not the stock 1.2.5 finder-rush-mips; refusing")
    for vaddr, old, new, what in PATCHES:
        o = off(vaddr)
        assert len(old) == len(new), what
        if bytes(data[o:o+len(old)]) != old:
            sys.exit(f"original bytes differ at {hex(vaddr)} ({what}); refusing")
        data[o:o+len(new)] = new
        print(f"patched {hex(vaddr)}: {what}")
    open(dst, "wb").write(data)
    print("md5", hashlib.md5(data).hexdigest())

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
