# -*- mode: python ; coding: utf-8 -*-
import sys
from pathlib import Path

sys.path.insert(0, SPECPATH)
from core.version import APP_VERSION
from core.firmware import BUNDLED, BUNDLED_V2, versions

versions(BUNDLED.read_bytes())
versions(BUNDLED_V2.read_bytes())
name = "Open-CanLink"
mac = sys.platform == "darwin"
version = None
if sys.platform == "win32":
    from PyInstaller.utils.win32 import versioninfo as vi
    number = tuple(map(int, APP_VERSION.split("."))) + (0,)
    version = vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=number, prodvers=number, fileType=1, OS=0x40004),
        kids=[
            vi.StringFileInfo([vi.StringTable("040904b0", [
                vi.StringStruct("FileDescription", name),
                vi.StringStruct("ProductName", name),
                vi.StringStruct("FileVersion", APP_VERSION),
                vi.StringStruct("ProductVersion", APP_VERSION),
            ])]),
            vi.VarFileInfo([vi.VarStruct("Translation", [1033, 1200])]),
        ])
a = Analysis(["main.py"], datas=[("examples/waveform-demo.json", "examples"), ("pyproject.toml", "."), ("logo.png", "."), ("ui/chevron.svg", "ui"), (str(BUNDLED), "firmware"), (str(BUNDLED_V2), "firmware")])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [] if mac else a.binaries, [] if mac else a.datas,
          exclude_binaries=mac, name=name, console=False, upx=False,
          icon=None if mac else "logo.png", version=version)
if mac:
    files = COLLECT(exe, a.binaries, a.datas, name=name, upx=False)
    app = BUNDLE(files, name=name + ".app", icon="logo.png",
                 bundle_identifier="com.open-can-link.desktop",
                 version=APP_VERSION,
                 info_plist={"NSHighResolutionCapable": True, "CFBundleShortVersionString": APP_VERSION})
