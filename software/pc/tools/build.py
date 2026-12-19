"""Build the native desktop distribution with both verified CH32 applications."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from sync_firmware import ROOT, SOURCE, BRIDGE, BUNDLED, sync


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rebuild", action="store_true", help="compile CH32 with WCH on macOS")
    mode.add_argument("--bundled", action="store_true", help="use the checked-in IAP images")
    mode.add_argument("--firmware", type=Path, help="sync a specific .iap file")
    args = parser.parse_args()
    if args.rebuild:
        subprocess.run(["bash", "dev.sh", "build"], cwd=BRIDGE, check=True)
    use_bundle = args.bundled or (os.name == "nt" and not args.rebuild) or not SOURCE.exists()
    source = args.firmware or (BUNDLED if use_bundle else SOURCE)
    print("Firmware source:", source, flush=True)
    sync(source)
    env = dict(os.environ, PYINSTALLER_CONFIG_DIR=str(ROOT / "build" / "cache"))
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm",
                    "--log-level", "WARN", "main.spec"], cwd=ROOT, check=True, env=env)
    dist = ROOT / "dist"
    if sys.platform == "darwin":
        target = dist / "Open-CanLink.app"
        binary = target / "Contents" / "MacOS" / "Open-CanLink"
    else:
        target = binary = dist / ("Open-CanLink.exe" if os.name == "nt" else "Open-CanLink")
    subprocess.run([str(binary), "--check-firmware"], cwd=dist, check=True, timeout=90)
    print("Built and verified:", target)


if __name__ == "__main__":
    main()
