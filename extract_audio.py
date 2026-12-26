import csv
from pathlib import Path
import sys
from listen import parse


def recordings(rows, partial=False):
    frames = bytearray()
    expected = 1
    total = None
    for row in rows:
        data = bytes.fromhex(row['hex'])
        pkt = parse(data)
        if not pkt:
            if data.startswith(bytes.fromhex('fefc3400')):
                raise ValueError('Incomplete 0x34 notification; check BLE fragmentation')
            continue
        cmd, n, index, payload = pkt
        if cmd == 0x3d and len(payload) == 2:
            print('Stored recordings:', int.from_bytes(payload, 'little'))
        if cmd != 0x34:
            continue
        if index != expected or index > n or total not in (None, n):
            raise ValueError(f'Unexpected packet {index}/{n}, wanted {expected}/{total}')
        if len(payload) < 6 or (len(payload)-6) % 40:
            raise ValueError(f'Unexpected audio payload length: {len(payload)}')
        if index == 1:
            timestamp = int.from_bytes(payload[:6], 'little')
        frames.extend(payload[6:])
        total, expected = n, index+1
        if index == n:
            if frames:
                yield timestamp, bytes(frames)
            frames.clear()
            total, expected = None, 1
    if total is not None:
        if partial and frames:
            print('Partial recording:', expected-1, '/', total)
            yield timestamp, bytes(frames)
            return
        raise ValueError(f'Transfer incomplete: received {expected-1}/{total}')


if __name__ == '__main__':
    path = Path(sys.argv[1])
    with path.open(encoding='ascii', newline='') as f:
        for i, (stamp, data) in enumerate(recordings(csv.DictReader(f, delimiter='\t')), 1):
            out = path.with_suffix(f'.{i}-{stamp}.opusraw')
            with out.open('xb') as dest:
                dest.write(data)
            print(out, len(data)//40, 'raw Opus frames')
