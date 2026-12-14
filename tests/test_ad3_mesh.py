import importlib.util
import math
import os
import re
import subprocess
import sys
import tempfile
import unittest
import json

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
MESH_SCRIPT = os.path.join(REPO, "ad3", "ad3_mesh.py")


def load_module():
    spec = importlib.util.spec_from_file_location("ad3_mesh_test", MESH_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_mesh(path, z):
    xs = [-100, 0, 100]
    ys = [-100, 0, 100]
    json.dump({"xs": xs, "ys": ys, "z": z, "measured": [[True] * 3] * 3, "patches": []}, open(path, "w"))


def z_values(lines):
    out = []
    for line in lines:
        m = re.search(r"\bZ(-?\d*\.?\d+)", line)
        if m and (line.strip().startswith("G1") or line.strip().startswith("G0")):
            out.append(float(m.group(1)))
    return out


class TestFlatMap(unittest.TestCase):
    def test_flat_map_leaves_z_unchanged(self):
        mod = load_module()
        with tempfile.TemporaryDirectory() as d:
            mesh_path = os.path.join(d, "mesh.json")
            write_mesh(mesh_path, [[0, 0, 0], [0, 0, 0], [0, 0, 0]])
            mesh = mod.load_mesh(mesh_path)
            lines = [
                "G90\n", "M83\n",
                "G1 Z0.2 F600\n",
                "G1 X0 Y0 F3000\n",
                "G1 X30 Y0 E1.0 F1200\n",
                "G1 Z1.0 F600\n",
                "G1 X40 Y0 E0.3 F1200\n",
            ]
            out, changed, split = mod.process(lines, mesh)
            for z in z_values(out):
                # with a flat (all-zero) map, every corrected Z equals its nominal value
                self.assertTrue(any(math.isclose(z, nominal, abs_tol=0.001) for nominal in (0.2, 1.0)))


class TestUniformOffset(unittest.TestCase):
    def test_fade_and_cutoff(self):
        mod = load_module()
        with tempfile.TemporaryDirectory() as d:
            mesh_path = os.path.join(d, "mesh.json")
            write_mesh(mesh_path, [[0.10] * 3] * 3)
            mesh = mod.load_mesh(mesh_path)
            lines = [
                "G90\n", "M83\n",
                "G1 Z0.2 F600\n",
                "G1 X0 Y0 F3000\n",
                "G1 X10 Y0 E0.3 F1200\n",
                "G1 Z1.0 F600\n",
                "G1 X10 Y0 E0.1 F1200\n",
                "G1 Z5.0 F600\n",
                "G1 X10 Y0 E0.1 F1200\n",
            ]
            out, changed, split = mod.process(lines, mesh)
            zs = z_values(out)
            # first-layer Z 0.2, full correction (fade=1): 0.2 + 0.10 = 0.3
            self.assertTrue(any(math.isclose(z, 0.3, abs_tol=0.002) for z in zs))
            # Z 1.0, partial fade: 1.0 + 0.10 * fade(1.0)
            fade_at_1 = mod.fade(1.0)
            expected = 1.0 + 0.10 * fade_at_1
            self.assertTrue(any(math.isclose(z, expected, abs_tol=0.002) for z in zs))
            # Z 5.0 is at/above FADE_END: left completely unchanged
            self.assertTrue(any(math.isclose(z, 5.0, abs_tol=1e-9) for z in zs))


class TestLongMoveSplit(unittest.TestCase):
    def test_split_and_relative_e(self):
        mod = load_module()
        with tempfile.TemporaryDirectory() as d:
            mesh_path = os.path.join(d, "mesh.json")
            write_mesh(mesh_path, [[0, 0, 0], [0, 0, 0], [0, 0, 0]])
            mesh = mod.load_mesh(mesh_path)
            lines = [
                "G90\n", "M83\n",
                "G1 Z0.2 F600\n",
                "G1 X0 Y0 F3000\n",
                "G1 X15 Y0 E1.6 F1200\n",  # 15 mm, longer than MAX_PIECE (10 mm)
            ]
            out, changed, split = mod.process(lines, mesh)
            self.assertEqual(split, 1)
            # 15 mm / MAX_PIECE(10) -> 2 pieces, each carrying half the extrusion (M83: relative)
            pieces = [l for l in out if re.search(r"\bE0\.8\b", l)]
            self.assertEqual(len(pieces), 2)
            self.assertTrue(any("X7.5" in l for l in out))
            self.assertTrue(any("X15" in l for l in out))


class TestZOnlyLine(unittest.TestCase):
    def test_zonly_line_uses_current_xy(self):
        mod = load_module()
        with tempfile.TemporaryDirectory() as d:
            mesh_path = os.path.join(d, "mesh.json")
            # map varies with x only: -0.5 at x=-100, 0 at x=0, +0.5 at x=100, same for every y
            write_mesh(mesh_path, [[-0.5, 0, 0.5], [-0.5, 0, 0.5], [-0.5, 0, 0.5]])
            mesh = mod.load_mesh(mesh_path)
            lines = [
                "G90\n", "M83\n",
                "G1 Z0.2 F600\n",
                "G1 X40 Y0 F3000\n",   # establishes current X/Y = (40, 0); interp(40,0) = 0.2
                "G1 Z1.0 F600\n",      # Z-only line: should use the map value at (40, 0)
            ]
            out, changed, split = mod.process(lines, mesh)
            zonly = [l for l in out if l.strip().startswith("G1 Z") or (l.strip().startswith("G1") and "X" not in l)]
            # find the line produced for the Z-only move (has X40 carried forward, per n>1-or-explicit logic,
            # or just Z on its own if neither X nor Y were in the source line and n==1)
            fade_at_1 = mod.fade(1.0)
            expected = 1.0 + 0.2 * fade_at_1
            found = any(
                re.search(r"\bZ(-?\d*\.?\d+)", l) and math.isclose(float(re.search(r"\bZ(-?\d*\.?\d+)", l).group(1)), expected, abs_tol=0.002)
                for l in out
            )
            self.assertTrue(found, f"expected a line with Z close to {expected} in {out}")


class TestRefusesPyArgument(unittest.TestCase):
    def test_refuses_py_file(self):
        result = subprocess.run(
            [sys.executable, MESH_SCRIPT, MESH_SCRIPT],
            capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("give it a G-code file", result.stderr)


if __name__ == "__main__":
    unittest.main()
