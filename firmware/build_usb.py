#!/usr/bin/env python3
"""Build the three USB folders from FlashForge's stock Adventurer 3 Lite 1.2.5 firmware update.

    python3 firmware/build_usb.py <Adventurer3-Lite-1.2.5-...tgz> <output folder>

Checks the .tgz's SHA-256, pulls finder-rush-mips out of it, checks its MD5, applies
patch 1+2+3, checks the result's MD5, then writes three ready-to-copy folders:
    <output>/USB install/        install template + the patched program
    <output>/USB restore stock/  restore template + the stock program
    <output>/USB backup/         backup template only
Nothing here touches a drive or the printer; it only reads the .tgz and writes to
<output folder>. See firmware/README.md for what to do with the result.
"""
import hashlib
import os
import shutil
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
TGZ_SHA256 = "cbe96f5d0a3fde179dbcb4fce92a3b2a1415f13259780cfb0cbe6eb69f162945"
STOCK_MD5 = "df3e4a4ec07e90fe1046464173e9d404"
PATCHED_MD5 = "7f3770e4b2703508683b11dcd7de2602"
MEMBER_NAME = "finder-rush-mips"


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_member(tf):
    for name in tf.getnames():
        if os.path.basename(name) == MEMBER_NAME:
            return name
    sys.exit(f"{MEMBER_NAME} not found inside the .tgz (checked every entry)")


def extract_stock(tgz_path, dest_path):
    got = sha256_of(tgz_path)
    if got != TGZ_SHA256:
        sys.exit(
            f"this isn't the expected stock firmware file (SHA-256 {got}, expected {TGZ_SHA256}).\n"
            "Get Adventurer3-Lite-1.2.5-2.1-20230725.tgz from FlashForge's official download page."
        )
    with tarfile.open(tgz_path, "r:gz") as tf:
        member = find_member(tf)
        extracted = tf.extractfile(member)
        if extracted is None:
            # a nested archive would show up as a regular file whose own contents are a tar/zip;
            # this stock release doesn't nest it, so treat anything else as unsupported
            sys.exit(f"{member} is not a plain file inside the .tgz; this build script doesn't handle that")
        with open(dest_path, "wb") as out:
            shutil.copyfileobj(extracted, out)
    got = md5_of(dest_path)
    if got != STOCK_MD5:
        sys.exit(f"extracted {MEMBER_NAME} has the wrong MD5 ({got}, expected {STOCK_MD5}); refusing")


def patch(stock_path, patched_path):
    sys.path.insert(0, HERE)
    import make_patch3
    make_patch3.main(stock_path, patched_path)
    got = md5_of(patched_path)
    if got != PATCHED_MD5:
        sys.exit(f"patched {MEMBER_NAME} has the wrong MD5 ({got}, expected {PATCHED_MD5}); refusing to ship it")


def copy_template(name, out_dir):
    src = os.path.join(HERE, "usb-templates", name, "flashforge_init.sh")
    dst = os.path.join(out_dir, "flashforge_init.sh")
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o755)


def main(tgz_path, out_root):
    if os.path.exists(out_root):
        sys.exit(f"{out_root} already exists; remove it first or pick an empty output folder")
    os.makedirs(out_root)

    stock_path = os.path.join(out_root, f"{MEMBER_NAME}.stock")
    extract_stock(tgz_path, stock_path)
    print(f"extracted {MEMBER_NAME} from the .tgz: md5 {STOCK_MD5} (matches stock 1.2.5)")

    patched_path = os.path.join(out_root, f"{MEMBER_NAME}.patched")
    patch(stock_path, patched_path)
    print(f"built patch 1+2+3: md5 {PATCHED_MD5}")

    install_dir = os.path.join(out_root, "USB install")
    os.makedirs(os.path.join(install_dir, "ad3_patch3"))
    copy_template("install", install_dir)
    shutil.copyfile(patched_path, os.path.join(install_dir, "ad3_patch3", MEMBER_NAME))

    restore_dir = os.path.join(out_root, "USB restore stock")
    os.makedirs(os.path.join(restore_dir, "ad3_patch1"))
    copy_template("restore", restore_dir)
    shutil.copyfile(stock_path, os.path.join(restore_dir, "ad3_patch1", f"{MEMBER_NAME}.stock"))

    backup_dir = os.path.join(out_root, "USB backup")
    os.makedirs(backup_dir)
    copy_template("backup", backup_dir)

    os.remove(stock_path)
    os.remove(patched_path)

    print()
    print(f"Built in {out_root}:")
    print(f"  'USB install'        -> copy to the top level of a FAT32 USB stick to install patch 1+2+3")
    print(f"  'USB restore stock'  -> copy to the top level of a FAT32 USB stick to go back to stock")
    print(f"  'USB backup'         -> copy to the top level of a FAT32 USB stick for a read-only backup")
    print("Nothing has been sent to any drive or printer.")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
