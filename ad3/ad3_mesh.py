#!/usr/bin/env python3
"""OrcaSlicer post-processing script: bed mesh correction for the Adventurer 3 Lite.

Use with the printer's OWN 9-point correction switched OFF (calibrate the centre only and
answer "No" at "continue and complete the auto-calibration?"). The printer then sets one
height from the centre; this script adds the measured bed shape to the print file itself.

The map is ad3_mesh.json next to this script (set AD3_MESH to use a different file):
    {"xs": [9 x values], "ys": [9 y values, BACK row to FRONT row],   # mm from bed centre
     "z":  [[9 values], ... 9 rows ...]}                              # mm to RAISE the nozzle at that spot
A 3x3 example of the same shape (any grid size works, the script reads it from the file):
    {"xs": [-30, 0, 30], "ys": [30, 0, -30], "z": [[0.05, 0.03, 0.04], [0.02, 0, 0.02], [0.03, 0.02, 0.05]]}
Positive = bed is higher there than at the centre -> nozzle goes up. Between spots the map is
interpolated (bilinear); outside the grid the edge value is used.
Optional "patches": local fixes on top of the grid, e.g.
    {"type": "strip", "x1":..,"y1":..,"x2":..,"y2":.., "half_width": 5.5, "feather": 5, "dz": 0.04, "note": ".."}
raises the nozzle by dz along that line segment (within half_width mm), blending to 0 over feather mm.

What it changes (absolute moves only, G90 + M82/M83 tracked):
  - every G0/G1 move made while the nominal Z <= FADE_END gets Z = nominal Z + map * fade,
    where fade = 1 up to FADE_START and falls linearly to 0 at FADE_END;
  - such moves longer than MAX_PIECE mm are split into pieces so each piece follows the map;
  - height-only lines ("G1 Z.2") get the map value at the current X/Y.
Everything else is copied unchanged.

Orca: Process -> Others -> Post-processing scripts (no semicolon at the end):
    "/usr/bin/python3" "/full/path/to/this/repo/ad3/ad3_mesh.py"
    macOS/Linux python3 is usually /usr/bin/python3; on Windows use the path to python.exe,
    e.g. "C:\\Users\\you\\AppData\\Local\\Programs\\Python\\Python311\\python.exe"
"""
import json
import math
import os
import re
import sys

NUM = r"(-?\d*\.?\d+)"
FADE_START = 0.4    # mm: full correction up to here
FADE_END = 3.0      # mm: no correction from here up
MAX_PIECE = 10.0    # mm
MESH = os.environ.get("AD3_MESH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "ad3_mesh.json")


def fmt(v, digits=3):
    s = f"{v:.{digits}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def word(code, letter):
    m = re.search(r"\s" + letter + NUM, " " + code)
    return float(m.group(1)) if m else None


def load_mesh(path=MESH):
    m = json.load(open(path))
    xs, ys, z = m["xs"], m["ys"], m["z"]
    assert len(z) == len(ys) and all(len(r) == len(xs) for r in z)
    # internal: ys ascending
    order = sorted(range(len(ys)), key=lambda i: ys[i])
    patches = m.get("patches", [])
    for pt in patches:
        assert pt.get("type") == "strip" and all(k in pt for k in ("x1", "y1", "x2", "y2", "half_width", "feather", "dz"))
    return xs, [ys[i] for i in order], [z[i] for i in order], patches


def patch_value(patches, x, y):
    """Local fixes: a strip (line segment with a half-width) raises the nozzle by dz,
    blending smoothly (cosine) to 0 over `feather` mm beyond the strip."""
    total = 0.0
    for pt in patches:
        ax, ay, bx, by = pt["x1"], pt["y1"], pt["x2"], pt["y2"]
        vx, vy = bx - ax, by - ay
        L2 = vx * vx + vy * vy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / L2))
        d = math.hypot(x - (ax + vx * t), y - (ay + vy * t))
        hw, fe = pt["half_width"], pt["feather"]
        if d <= hw:
            w = 1.0
        elif d >= hw + fe:
            w = 0.0
        else:
            w = 0.5 * (1 + math.cos(math.pi * (d - hw) / fe))
        total += pt["dz"] * w
    return total


def interp(mesh, x, y):
    return grid_value(mesh, x, y) + patch_value(mesh[3], x, y)


def grid_value(mesh, x, y):
    xs, ys, z = mesh[0], mesh[1], mesh[2]
    x = min(max(x, xs[0]), xs[-1]); y = min(max(y, ys[0]), ys[-1])
    i = max(0, min(len(xs) - 2, sum(1 for v in xs if v <= x) - 1))
    j = max(0, min(len(ys) - 2, sum(1 for v in ys if v <= y) - 1))
    tx = (x - xs[i]) / (xs[i + 1] - xs[i]); ty = (y - ys[j]) / (ys[j + 1] - ys[j])
    return ((1 - tx) * (1 - ty) * z[j][i] + tx * (1 - ty) * z[j][i + 1]
            + (1 - tx) * ty * z[j + 1][i] + tx * ty * z[j + 1][i + 1])


def fade(zn):
    if zn <= FADE_START:
        return 1.0
    if zn >= FADE_END:
        return 0.0
    return (FADE_END - zn) / (FADE_END - FADE_START)


def process(lines, mesh):
    x = y = None; zn = None; e = 0.0
    absolute = True; abs_e = True
    changed = split = 0
    out = []
    for line in lines:
        body = line.rstrip("\r\n"); nl = line[len(body):]
        code = body.split(";", 1)[0].strip()
        comment = body[len(body.split(";", 1)[0]):] if ";" in body else ""
        if code.startswith("G90"): absolute = True
        elif code.startswith("G91"): absolute = False
        elif code.startswith("M82"): abs_e = True
        elif code.startswith("M83"): abs_e = False
        elif code.startswith("G92"):
            ev = word(code, "E")
            if ev is not None: e = ev
        is_move = code.split(" ")[0] in ("G0", "G1") if code else False
        if not (absolute and is_move):
            out.append(line); continue
        mx, my, mz, me, mf = (word(code, c) for c in "XYZEF")
        nx = mx if mx is not None else x
        ny = my if my is not None else y
        nzn = mz if mz is not None else zn
        cmd = code.split()[0]
        if nzn is None or nx is None or ny is None or nzn >= FADE_END:
            out.append(line)
        else:
            dist = math.hypot(nx - x, ny - y) if (x is not None and y is not None) else 0.0
            n = max(1, int(math.ceil(dist / MAX_PIECE))) if (mx is not None or my is not None) else 1
            pieces = []
            for k in range(1, n + 1):
                t = k / n
                px = (x + (nx - x) * t) if x is not None else nx
                py = (y + (ny - y) * t) if y is not None else ny
                p = [cmd]
                if mx is not None or n > 1: p.append("X" + fmt(px))
                if my is not None or n > 1: p.append("Y" + fmt(py))
                p.append("Z" + fmt(nzn + interp(mesh, px, py) * fade(nzn)))
                if me is not None:
                    p.append("E" + fmt((e + (me - e) * t) if abs_e else me / n, 5))
                if k == 1 and mf is not None:
                    p.append("F" + fmt(mf, 0))
                pieces.append(" ".join(p))
            if n > 1: split += 1
            changed += 1
            pieces[-1] += comment
            out.extend(pc + nl for pc in pieces)
        if mx is not None: x = mx
        if my is not None: y = my
        if mz is not None: zn = mz
        if me is not None: e = me if abs_e else e + me
    return out, changed, split


def main(path):
    mesh = load_mesh()
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()
    out, changed, split = process(lines, mesh)
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(out)
    print(f"ad3_mesh: adjusted {changed} low moves, split {split} long ones")


if __name__ == "__main__":
    target = sys.argv[-1]
    # only touch G-code: run with no file, it would edit itself
    if target.endswith(".py") or os.path.abspath(target) == os.path.abspath(__file__):
        sys.exit("ad3_mesh: give it a G-code file (OrcaSlicer passes one automatically)")
    main(target)
