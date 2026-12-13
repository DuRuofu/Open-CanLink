"""Offline CANopen summary. Run from software/pc via python -m tools.analyze_canopen."""
import argparse
from contextlib import closing
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3

from core.can_protocol import CanFrame, parse_message
from core.canopen_monitor import Monitor, load_mapping


def analyze(path, mapping=None, heartbeat_ms=1500):
    model = Monitor(mapping, heartbeat_ms)
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    start = None
    last = 0
    frames = 0
    with closing(sqlite3.connect(uri, uri=True)) as db:
        complete = db.execute("SELECT 1 FROM metadata WHERE key='end'").fetchone() is not None
        for stamp, kind, raw in db.execute("SELECT monotonic_ns,kind,raw FROM events ORDER BY rowid"):
            if start is None:
                start = stamp
            now = (stamp - start) / 1e9
            if now - last >= .05:
                model.expire(now)
                last = now
            if kind == "rx":
                msg = parse_message(raw)
                if isinstance(msg, CanFrame):
                    frames += 1
                    model.feed(msg, now)
        if start is not None:
            model.expire(now)
    return dict(normal_end=complete, received_frames=frames,
                nodes={nid: asdict(node) for nid, node in model.nodes.items()},
                pdos={f"0x{cid:03X}": asdict(pdo) for cid, pdo in model.pdos.items()},
                recent_events=[asdict(event) for event in model.events])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--mapping", type=Path)
    parser.add_argument("--heartbeat-ms", type=int, default=1500)
    args = parser.parse_args()
    if not 50 <= args.heartbeat_ms <= 120000:
        parser.error("heartbeat-ms must be between 50 and 120000")
    try:
        result = analyze(args.recording, load_mapping(args.mapping) if args.mapping else None, args.heartbeat_ms)
    except (OSError, sqlite3.Error, ValueError, OverflowError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
