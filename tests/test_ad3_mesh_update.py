import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
UPDATE_SCRIPT = os.path.join(REPO, "ad3", "ad3_mesh_update.py")


def load_module():
    spec = importlib.util.spec_from_file_location("ad3_mesh_update_test", UPDATE_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def flat_mesh():
    xs = [-60, -45, -30, -15, 0, 15, 30, 45, 60]
    ys = [60, 45, 30, 15, 0, -15, -30, -45, -60]
    return {
        "xs": xs, "ys": ys,
        "z": [[0] * 9 for _ in range(9)],
        "measured": [[False] * 9 for _ in range(9)],
        "patches": [], "note": "flat",
    }


class TestFiveByFiveRound(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.mesh_path = os.path.join(self.d.name, "ad3_mesh.json")
        self.tests_path = os.path.join(self.d.name, "bed_tests.json")
        json.dump(flat_mesh(), open(self.mesh_path, "w"))
        ratings = [[0] * 5 for _ in range(5)]
        ratings[2][2] = -1  # dead centre of the 5x5 layout, rated "too close"
        tests = [{
            "round": 1, "saved_at": "2026-12-14 1:00 PM", "file": "", "note": "",
            "ratings": ratings, "scale": "-3..3", "layout": "5x5",
            "coords": [-60, -30, 0, 30, 60], "map_used": None,
        }]
        json.dump(tests, open(self.tests_path, "w"))

    def tearDown(self):
        self.d.cleanup()

    def test_minus_one_raises_centre_by_step(self):
        mod = load_module()
        mod.MESH = self.mesh_path
        mod.TESTS = self.tests_path
        with redirect_stdout(io.StringIO()):
            mod.main([])
        m = json.load(open(self.mesh_path))
        # 5x5 node (2,2) in the full 9x9 grid is the dead centre: index 4,4
        self.assertAlmostEqual(m["z"][4][4], 0.03, places=4)
        self.assertTrue(m["measured"][4][4])

    def test_dry_run_does_not_save(self):
        mod = load_module()
        mod.MESH = self.mesh_path
        mod.TESTS = self.tests_path
        before = open(self.mesh_path).read()
        with redirect_stdout(io.StringIO()):
            mod.main(["--dry-run"])
        after = open(self.mesh_path).read()
        self.assertEqual(before, after)


class TestSevenBySevenRound(unittest.TestCase):
    def test_marks_all_81_measured(self):
        d = tempfile.TemporaryDirectory()
        try:
            mesh_path = os.path.join(d.name, "ad3_mesh.json")
            tests_path = os.path.join(d.name, "bed_tests.json")
            json.dump(flat_mesh(), open(mesh_path, "w"))
            ratings = [[0] * 7 for _ in range(7)]
            tests = [{
                "round": 1, "saved_at": "2026-12-14 1:00 PM", "file": "", "note": "",
                "ratings": ratings, "scale": "-3..3", "layout": "7x7",
                "coords": [-60, -40, -20, 0, 20, 40, 60], "map_used": None,
            }]
            json.dump(tests, open(tests_path, "w"))
            mod = load_module()
            mod.MESH = mesh_path
            mod.TESTS = tests_path
            with redirect_stdout(io.StringIO()):
                mod.main([])
            m = json.load(open(mesh_path))
            self.assertTrue(all(all(row) for row in m["measured"]))
        finally:
            d.cleanup()


class TestNoSavedTests(unittest.TestCase):
    def test_exits_with_message_when_no_tests_file(self):
        d = tempfile.TemporaryDirectory()
        try:
            mesh_path = os.path.join(d.name, "ad3_mesh.json")
            json.dump(flat_mesh(), open(mesh_path, "w"))
            mod = load_module()
            mod.MESH = mesh_path
            mod.TESTS = os.path.join(d.name, "bed_tests.json")  # never created
            with self.assertRaises(SystemExit) as cm:
                with redirect_stdout(io.StringIO()):
                    mod.main([])
            self.assertIn("No saved tests yet", str(cm.exception))
        finally:
            d.cleanup()


if __name__ == "__main__":
    unittest.main()
