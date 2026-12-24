"""Validate the USB V2.0 files and build a reproducible release from tracked files."""
import csv
import hashlib
import re
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
BOARD = Path("hardware/ch32/v2.0")
PREFIX = "open-can-link-ch32v203-v2.0"
TAG = sys.argv[1] if len(sys.argv) == 2 else "usb-hw-v2.0"
if not re.fullmatch(r"usb-hw-v2\.0(?:\.\d+)?", TAG) or len(sys.argv) > 2:
    raise SystemExit("Expected usb-hw-v2.0 or usb-hw-v2.0.N")


def validate():
    pcb = ROOT / BOARD / "pcb"
    with (pcb / f"{PREFIX}-bom.csv").open(encoding="utf-8-sig", newline="") as f:
        refs = set()
        for row in csv.DictReader(f):
            names = [x.strip() for x in row["Designator"].split(",")]
            if (int(row["Quantity"]) != len(names) or not all(names)
                    or len(set(names)) != len(names) or refs.intersection(names)):
                raise ValueError(f"Invalid BOM row: {names}")
            refs.update(names)
    if not {"U1", "U6", "USB1", "CN1"} <= refs:
        raise ValueError("Missing V2 components")
    with ZipFile(pcb / f"{PREFIX}.epro2") as project:
        if project.testzip() or "project2.json" not in project.namelist() or not any(
                n.endswith(".epru") for n in project.namelist()):
            raise ValueError("Invalid EDA project")
    with ZipFile(pcb / f"{PREFIX}-gerber.zip") as gerber:
        layers = {Path(n).suffix.upper() for n in gerber.namelist()}
        if gerber.testzip() or not {".GTL", ".GBL", ".GKO", ".GTS", ".GBS", ".DRL"} <= layers:
            raise ValueError("Incomplete Gerber archive")
    print(f"Validated PCB archives and {len(refs)} BOM references")


def package():
    files = subprocess.check_output(["git", "ls-files", "-z", "--", str(BOARD)], cwd=ROOT)
    paths = [Path(p) for p in files.decode().split("\0") if p]
    paths += [Path(p) for p in ("LICENSE", "hardware/LICENSE", "hardware/README.md",
                               "hardware/ch32/README.md", "THIRD_PARTY_NOTICES.md")]
    required = ["pcb/README.md", f"pcb/{PREFIX}-schematic.svg", f"pcb/{PREFIX}.epro2",
                f"pcb/{PREFIX}-bom.csv", f"pcb/{PREFIX}-gerber.zip", "structure/README.md",
                "structure/cad/enclosure.FCStd", "structure/cad/enclosure.step",
                "structure/print/base.stl", "structure/print/lid.stl",
                "structure/print/lid_diffuser.stl", "structure/print/two_color/lid_A1mini_02.3mf"]
    for name in required:
        if BOARD / name not in paths or not (ROOT / BOARD / name).stat().st_size:
            raise ValueError(f"Missing release file: {name}")
    out = ROOT / "dist" / TAG
    out.mkdir(parents=True, exist_ok=True)
    archive = out / f"Open-CanLink-{TAG}.zip"
    base = f"https://github.com/DuRuofu/Open-CanLink/tree/{TAG}"
    with ZipFile(archive, "w") as z:
        def add(name, data):
            info = ZipInfo(archive.stem + "/" + name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, data, compress_type=ZIP_DEFLATED)
        add("README.md", ("# Open-CanLink USB V2.0 · DuRuofu\n\n"
                          "[制作指南](hardware/ch32/v2.0/pcb/README.md) · "
                          "[打印与装配](hardware/ch32/v2.0/structure/README.md) · "
                          "[硬件许可](hardware/README.md) · "
                          f"[完整源码]({base})\n").encode())
        for path in sorted(paths):
            data = (ROOT / path).read_bytes()
            if path.suffix == ".md":
                # Keep packaged links local and send other references to this tag.
                def link(match):
                    url = match[1]
                    if ":" in url or url.startswith("#"):
                        return match[0]
                    local, sep, anchor = url.partition("#")
                    target = (ROOT / path.parent / local).resolve().relative_to(ROOT)
                    if target in paths or any(p.is_relative_to(target) for p in paths):
                        return match[0]
                    return f"]({base}/{target}{sep}{anchor})"
                data = re.sub(r"\]\(([^ )]+)\)", link, data.decode()).encode()
            add(path.as_posix(), data)
    with ZipFile(archive) as z:
        if z.testzip():
            raise ValueError("Corrupt release ZIP")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (out / "SHA256SUMS.txt").write_bytes(f"{digest}  {archive.name}\n".encode())
    print(archive)


if __name__ == "__main__":
    validate()
    package()
