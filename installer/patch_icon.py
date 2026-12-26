#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Replace the icon resource of a Windows PE file using PyInstaller's helper.

Usage: python patch_icon.py <target.exe> <icon.ico>
"""
import sys
import tempfile

from PyInstaller import config as pyi_config
from PyInstaller.utils.win32.icon import CopyIcons


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) != 2:
        print("usage: patch_icon.py <target.exe> <icon.ico>")
        return 2
    target, icon = argv
    with tempfile.TemporaryDirectory(prefix="zwiki_icon_") as tmp:
        pyi_config.CONF["workpath"] = tmp
        CopyIcons(target, icon)
    print("icon patched:", target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())