#!/usr/bin/env python3
"""Apply a saved bed test (the /bed page) to the 9x9 map in ad3_mesh.json.

    python3 ad3_mesh_update.py [round number, default = latest] [--step 0.03] [--dry-run]

Layouts (as saved by the page):
  "5x5"  25 squares at x,y = -60,-30,0,30,60   -> map nodes with even row and even column
  "4x4"  16 squares at x,y = -45,-15,15,45     -> map nodes with odd row and odd column
  "7x7"  49 brim patches at x,y = -60..60 step 20. These sit between map nodes, so the
         ratings are spread over all 81 nodes by straight-line (bilinear) interpolation
         between the 4 surrounding patches, and every node is marked measured.
Each rated node moves by -rating x step (rating -3 very close .. +3 very far; "far" lowers
the nozzle). Rated nodes are marked "measured". Every node that has never been measured is
then refilled as the average of its measured neighbours (up/down/left/right and diagonals),
so the in-between spots follow both tests. The previous map is saved as
ad3_mesh_before_round<N>.json. Nothing is sent anywhere.
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MESH = os.environ.get("AD3_MESH") or os.path.join(HERE, "ad3_mesh.json")
TESTS = os.path.join(HERE, "bed_tests.json")
LAYOUT_NODES = {"5x5": [0, 2, 4, 6, 8], "4x4": [1, 3, 5, 7]}
SPOT_COORDS = {"7x7": [-60, -40, -20, 0, 20, 40, 60]}


def interp_ratings(r, coords, x, y):
    """Rating at (x, y) by bilinear interpolation. r rows are back (high y) first."""
    def seg(v):
        for k in range(len(coords) - 1):
            if coords[k] <= v <= coords[k + 1]:
                return k, (v - coords[k]) / (coords[k + 1] - coords[k])
        raise ValueError(f"{v} outside the test spots")
    i, u = seg(x)
    k, w = seg(y)                       # k counts from the front (low y)
    n = len(coords)
    j0, j1 = n - 1 - k, n - 2 - k       # rows in r for y=coords[k] and coords[k+1]
    return (r[j0][i] * (1 - u) * (1 - w) + r[j0][i + 1] * u * (1 - w)
            + r[j1][i] * (1 - u) * w + r[j1][i + 1] * u * w)


def fill_unmeasured(z, measured):
    """Fill unmeasured nodes from measured neighbours.
    Straight-line pairs first (left+right, above+below): that is plain linear
    interpolation, so a 0-rated area keeps its shape. Diagonals are used only
    when no straight pair exists, and edge nodes fall back to any measured
    neighbour."""
    n = len(z)
    def ok(j, i):
        return 0 <= j < n and 0 <= i < n and measured[j][i]
    for j in range(n):
        for i in range(n):
            if measured[j][i]:
                continue
            pairs = [(z[j][i - 1] + z[j][i + 1]) / 2 for _ in [0] if ok(j, i - 1) and ok(j, i + 1)]
            pairs += [(z[j - 1][i] + z[j + 1][i]) / 2 for _ in [0] if ok(j - 1, i) and ok(j + 1, i)]
            if not pairs:
                pairs = [(z[j + a][i + b] + z[j - a][i - b]) / 2
                         for a, b in ((1, 1), (1, -1)) if ok(j + a, i + b) and ok(j - a, i - b)]
            if not pairs:
                pairs = [z[j + dj][i + di] for dj in (-1, 0, 1) for di in (-1, 0, 1)
                         if (dj or di) and ok(j + dj, i + di)]
            if pairs:
                z[j][i] = round(sum(pairs) / len(pairs), 4)


def main(argv):
    step = 0.03
    dry = "--dry-run" in argv
    if "--step" in argv:
        step = float(argv[argv.index("--step") + 1])
    nums = [a for a in argv if a.isdigit()]
    if not os.path.exists(TESTS):
        sys.exit("No saved tests yet. Rate a test print on http://localhost:8765/bed and press Save first.")
    tests = json.load(open(TESTS))
    t = next(t for t in tests if t["round"] == int(nums[0])) if nums else tests[-1]
    layout = t.get("layout", "5x5")
    m = json.load(open(MESH))
    z, meas = m["z"], m.get("measured") or [[False] * 9 for _ in range(9)]
    print(f"test #{t['round']} ({layout}, {t['saved_at']}), step {step} mm per level")
    if layout in SPOT_COORDS:
        coords = SPOT_COORDS[layout]
        assert len(z) == 9 and len(t["ratings"]) == len(coords), "ad3_mesh.json must be the 9x9 map (xs/ys -60..60 step 15)"
        for row in t["ratings"]:
            print("   ratings: " + " ".join(f"{r:+d}" if r else " 0" for r in row))
        print("change per map point (mm, + = nozzle raised):")
        for j, y in enumerate(m["ys"]):
            ch = []
            for i, x in enumerate(m["xs"]):
                d = -interp_ratings(t["ratings"], coords, x, y) * step
                z[j][i] = round(z[j][i] + d, 4)
                meas[j][i] = True
                ch.append(f"{d:+.3f}" if abs(d) > 1e-9 else "   .  ")
            print("   " + " ".join(ch))
        idx = []
    else:
        idx = LAYOUT_NODES[layout]
        assert len(z) == 9 and len(t["ratings"]) == len(idx), "ad3_mesh.json must be the 9x9 map (xs/ys -60..60 step 15)"
    for a, j in enumerate(idx):
        line = []
        for b, i in enumerate(idx):
            r = t["ratings"][a][b]
            z[j][i] = round(z[j][i] - r * step, 4)
            meas[j][i] = True
            line.append(f"{r:+d}" if r else " 0")
        print("   ratings: " + " ".join(line))
    fill_unmeasured(z, meas)
    m["z"], m["measured"] = z, meas
    m["note"] = (m.get("note", "").split(" | last update:")[0]
                 + f" | last update: test #{t['round']} ({layout}) at {step} mm/level")
    print("new 9x9 map (back row first):")
    for row in z:
        print("   " + " ".join(f"{v:+.3f}" for v in row))
    if dry:
        print("dry run: nothing saved")
        return
    shutil.copyfile(MESH, os.path.join(os.path.dirname(MESH), f"ad3_mesh_before_round{t['round']}.json"))
    json.dump(m, open(MESH, "w"), indent=1)
    print("saved ad3_mesh.json (previous map kept as ad3_mesh_before_round%d.json)" % t["round"])


if __name__ == "__main__":
    main(sys.argv[1:])
