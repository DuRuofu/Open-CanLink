"""Validate and atomically install a CH32 IAP image in the desktop project."""
import argparse
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.firmware import BUNDLED, BUNDLED_V2, versions

BRIDGE = ROOT.parent / "ch32" / "can_bridge"
SOURCE = BRIDGE / "obj" / "can_bridge.iap"


def sync(source):
    data = source.read_bytes()
    version, pcb = versions(data)
    target = BUNDLED_V2 if pcb == "2.0" else BUNDLED
    if not target.exists() or data != target.read_bytes():
        target.parent.mkdir(exist_ok=True)
        with NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(target)
        target.chmod(0o644)
    print(f"CH32V203 PCB v{pcb} / firmware v{version} / {len(data)} bytes -> {target}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=SOURCE)
    sync(parser.parse_args().source)
