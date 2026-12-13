"""Two-board acceptance test. Run only on an isolated ESP32 + CH32 or dual CH32 CAN bus."""
import json
import time
from contextlib import ExitStack
import serial
from serial.tools.list_ports import comports


def port(vid, pid):
    matches = [p.device for p in comports() if (p.vid, p.pid) == (vid, pid)]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one {vid:04x}:{pid:04x}, found {matches}")
    return serial.Serial(matches[0], 115200, timeout=.05, write_timeout=1, exclusive=True)


def read(p, timeout=1):
    # readline() issues one overlapped ReadFile per byte on Windows. Keep
    # partial lines and any additional frames from the same CDC transfer.
    if not hasattr(p, "_bench_buffer"):
        p._bench_buffer = bytearray()
    buf = p._bench_buffer
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        pos = buf.find(b"\n")
        if pos < 0:
            buf.extend(p.read(p.in_waiting or 1))
            continue
        line = buf[:pos]
        del buf[:pos + 1]
        if line.strip():
            return json.loads(line)
    return None


def cmd(p, name, **args):
    p.write((json.dumps(dict(cmd=name, **args), separators=(',', ':')) + '\n').encode())
    msg = read(p)
    if not msg:
        raise RuntimeError(f"{p.port} {name}: timeout")
    if name in ('get_info', 'get_status', 'get_led'):
        assert msg['type'] == name[4:], msg
    else:
        assert msg.get('cmd') == name and msg.get('status') == 'ok', (name, msg)
    return msg


def transfer(tx, rx, frame, accept=True):
    cmd(tx, 'send', **frame)
    got = read(rx, .6 if accept else .12)
    if not accept:
        assert got is None, got
        return
    assert got and got['type'] == 'rx', (tx.port, frame, got)
    assert all(got[k] == v for k, v in frame.items()), (frame, got)
    assert got['dlc'] == len(frame['data']), got


def test(ch, esp, dual=False):
    pair = (ch, esp)
    for p, model in zip(pair, ('CH32V203', 'CH32V203' if dual else 'ESP32-S3')):
        info = cmd(p, 'get_info')
        print(p.port, info, flush=True)
        assert model in info['hw'], info
        if dual:
            assert info.get('periodic_v2') is True
            cmd(p, 'can_stop')
            cmd(p, 'set_filter', filter=[])
    sample = dict(id=0x321, ext=False, data=[0, 1, 127, 128, 255])
    ext = dict(id=0x18FF1234, ext=True, data=list(range(8)))
    try:
        cmd(ch, 'can_stop')
        ch.write(b'{"cmd":"send","id":1,"data":[]}\n{"cmd":"get_status"}\r\n')
        assert read(ch)['status'] == 'error'
        assert read(ch)['state'] == 'stopped'
        cmd(ch, 'set_filter', filter=[])
        for rate in (500000, 125000, 250000, 1000000):
            for p in pair:
                cmd(p, 'can_stop')
                cmd(p, 'set_bitrate', bitrate=rate)
                cmd(p, 'can_start')
            time.sleep(.06)
            for tx, rx in (pair, pair[::-1]):
                for f in (sample, ext, dict(id=0x7ff, ext=False, data=[])):
                    transfer(tx, rx, f)
            for p in pair:
                status = cmd(p, 'get_status')
                print(rate, p.port, status, flush=True)
                assert not status['bus_off'] and not status['tx_errors'] and not status['rx_errors']
        cmd(ch, 'set_filter', filter=[dict(id=0x320, mask=0x7f0, ext=False),
                                      dict(id=ext['id'], mask=0x1fffffff, ext=True)])
        transfer(esp, ch, sample)
        transfer(esp, ch, ext)
        transfer(esp, ch, dict(sample, id=0x330), False)
        cmd(ch, 'set_filter', filter=[])
        transfer(esp, ch, dict(sample, id=0x330))
        cmd(ch, 'periodic_start', period_ms=50, rid=1, **sample)
        stamps = []
        for _ in range(11):
            msg = read(esp, .3)
            assert msg and all(msg[k] == v for k, v in sample.items()), msg
            cmd(ch, "heartbeat", rid=1)
            stamps.append(time.monotonic())
        cmd(ch, 'periodic_stop', id=sample['id'])
        assert not read(esp, .2)
        mean = (stamps[-1] - stamps[0]) * 100
        print('Periodic mean (ms)', round(mean, 2))
        assert 44 <= mean <= 56
        for tx, rx in (pair, pair[::-1]):
            for identifier, extended in [(0, False), (0x7ff, False), (0x1fffffff, True)]:
                for length in range(9):
                    transfer(tx, rx, dict(id=identifier, ext=extended, data=[255]*length))
        for n in range(500):
            n %= 256
            transfer(ch, esp, dict(sample, data=[n]))
            transfer(esp, ch, dict(ext, data=[255-n]))
        print('PASS: rates, standard/extended, DLC 0/5/8, filters, periodic, boundary IDs, DLC 0-8, 1000 transfers')
    finally:
        for p in pair:
            for name, args in [('can_stop', {}), ('set_bitrate', dict(bitrate=500000))]:
                try:
                    cmd(p, name, **args)
                except Exception as exc:
                    print('Cleanup:', p.port, exc)
        cmd(ch, 'set_filter', filter=[])


if __name__ == '__main__':
    with ExitStack() as stack:
        ch32 = stack.enter_context(port(0x1A86, 0xFE0C))
        esp32 = stack.enter_context(port(0x303A, 0x4001))
        time.sleep(.25)
        test(ch32, esp32)
