#!/usr/bin/env python3
"""Point a test-print 3MF's OrcaSlicer post-processing at this repo's ad3_mesh.py.

    python3 ad3/set_3mf_script.py [--python /path/to/python3] [files...]
    python3 ad3/set_3mf_script.py --clear [files...]

With no files given, acts on every .3mf in test-prints/. --python defaults to the
interpreter running this script (sys.executable). --clear removes the post-processing
line instead (used to ship clean test prints with the repo).

Each 3MF is a zip file; the setting lives in Metadata/project_settings.config (JSON) as
"post_process". No trailing semicolon: OrcaSlicer appends the G-code path itself, and a
trailing ";" makes it try to run an empty command (error 126).
"""
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
MESH_SCRIPT = os.path.join(HERE, "ad3_mesh.py")
TEST_PRINTS = os.path.join(os.path.dirname(HERE), "test-prints")
CONFIG_PATH = "Metadata/project_settings.config"


def default_files():
    if not os.path.isdir(TEST_PRINTS):
        return []
    return sorted(
        os.path.join(TEST_PRINTS, n) for n in os.listdir(TEST_PRINTS) if n.lower().endswith(".3mf")
    )


def set_one(path, python, clear):
    with zipfile.ZipFile(path, "r") as zin:
        names = zin.namelist()
        infos = zin.infolist()
        data = {n: zin.read(n) for n in names}

    cfg = json.loads(data[CONFIG_PATH])
    if clear:
        cfg["post_process"] = []
        for key, val in list(cfg.items()):
            if isinstance(val, str) and "192.168." in val:
                cfg[key] = ""
    else:
        line = f'"{python}" "{MESH_SCRIPT}"'
        cfg["post_process"] = [line]
    data[CONFIG_PATH] = json.dumps(cfg).encode()

    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in infos:
            zout.writestr(info, data[info.filename])
    os.replace(tmp, path)
    print(f"{'cleared' if clear else 'set'}: {os.path.basename(path)}")


def main(argv):
    clear = "--clear" in argv
    if clear:
        argv = [a for a in argv if a != "--clear"]
    python = sys.executable
    if "--python" in argv:
        i = argv.index("--python")
        python = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    files = argv if argv else default_files()
    if not files:
        sys.exit(f"No .3mf files given and none found in {TEST_PRINTS}")
    for f in files:
        set_one(f, python, clear)


if __name__ == "__main__":
    main(sys.argv[1:])
