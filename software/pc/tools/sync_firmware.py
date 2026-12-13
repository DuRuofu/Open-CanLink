"""Validate and atomically install a CH32 IAP image in the desktop project."""
import argparse
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.firmware import BUNDLED, versions

BRIDGE = ROOT.parent / "ch32" / "can_bridge"
SOURCE = BRIDGE / "obj" / "can_bridge.iap"


def sync(source):
    data = source.read_bytes()
    version, pcb = versions(data)
    if pcb != "1.0":
        raise ValueError(f"Unsupported PCB v{pcb}")
    if not BUNDLED.exists() or data != BUNDLED.read_bytes():
        BUNDLED.parent.mkdir(exist_ok=True)
        with NamedTemporaryFile(dir=BUNDLED.parent, delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(BUNDLED)
        BUNDLED.chmod(0o644)
    print(f"CH32V203 PCB v{pcb} / firmware v{version} / {len(data)} bytes -> {BUNDLED}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=SOURCE)
    sync(parser.parse_args().source)
