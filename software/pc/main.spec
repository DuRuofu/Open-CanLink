# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path

sys.path.insert(0, SPECPATH)
from core.version import APP_VERSION
from core.firmware import BUNDLED, versions

versions(BUNDLED.read_bytes())
name = "Open-CanLink"
mac = sys.platform == "darwin"
a = Analysis(["main.py"], datas=[("examples/waveform-demo.json", "examples"), ("pyproject.toml", "."), ("logo.png", "."), ("ui/chevron.svg", "ui"), (str(BUNDLED), "firmware")])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [] if mac else a.binaries, [] if mac else a.datas,
          exclude_binaries=mac, name=name, console=False, upx=False,
          icon=None if mac else "logo.png")
if mac:
    files = COLLECT(exe, a.binaries, a.datas, name=name, upx=False)
    app = BUNDLE(files, name=name + ".app", icon="logo.png",
                 bundle_identifier="com.open-can-link.desktop",
                 version=APP_VERSION,
                 info_plist={"NSHighResolutionCapable": True, "CFBundleShortVersionString": APP_VERSION})
