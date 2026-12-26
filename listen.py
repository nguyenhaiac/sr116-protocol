import asyncio
import sys
import time
import struct
from collections import Counter
from pathlib import Path

from bleak import BleakClient
from bleak.uuids import normalize_uuid_16


def parse(data):
    if len(data) < 10 or data[:2] != b'\xfe\xfc':
        return None
    cmd, total, index, size = struct.unpack_from('<4H', data, 2)
    if size == len(data)-10:
        return cmd, total, index, data[10:]


async def listen(seconds, count=False, fetch=False, reset=False):
    counts = Counter()
    path = Path(__file__).with_name(f'capture-{time.time_ns()}.tsv')
    device = BleakClient('73:01:06:00:0A:F2', winrt={'use_cached_services': True}, services=[normalize_uuid_16(n) for n in (0x56ff,0xff12)])
    # Already connected peripherals may no longer advertise on Windows.
    device._backend._device_info = 0x730106000AF2
    async with device as client:
        with path.open('x', encoding='ascii') as log:
            log.write('elapsed_ms\tchannel\tbytes\thex\n')
            start = time.monotonic_ns()
            finished = asyncio.Event()
            last_audio = None

            def receive(char, data):
                nonlocal last_audio
                ms = (time.monotonic_ns() - start) // 1000000
                channel = char.uuid[4:8]
                counts[channel] += 1
                pkt = parse(data)
                if pkt and pkt[0] == 0x3d:
                    print('Count reply:', pkt[3].hex(), flush=True)
                log.write(f'{ms}\t{channel}\t{len(data)}\t{data.hex()}\n')
                if fetch and pkt and pkt[0] == 0x34:
                    if last_audio is None:
                        print('First audio packet:', pkt[2], 'of', pkt[1], flush=True)
                    last_audio = time.monotonic()
                    if pkt[1] == pkt[2] and pkt[1]:
                        finished.set()
                if counts[channel] <= 5 or counts[channel] % 100 == 0:
                    print(ms, channel, len(data), 'bytes', flush=True)

            subscribed = []
            try:
                for short in (0x33F4, 0xFF14):
                    uuid = normalize_uuid_16(short)
                    await client.start_notify(uuid, receive)
                    subscribed.append(uuid)
                    print('Subscribed:', uuid, flush=True)
                print('Ready:', path, flush=True)
                if count or fetch:
                    await asyncio.sleep(1)
                    if fetch and reset:
                        await client.write_gatt_char(normalize_uuid_16(0x33f3), struct.pack('<5H',0xfcfe,0x40,1,1,0), response=True)
                        await asyncio.sleep(1)
                    cmd = 0x34 if fetch else 0x3d
                    await client.write_gatt_char(normalize_uuid_16(0x33f3), struct.pack('<5H',0xfcfe,cmd,1,1,0), response=True)
                for tick in range(seconds):
                    try:
                        await asyncio.wait_for(finished.wait(), timeout=1)
                    except TimeoutError:
                        pass
                    log.flush()
                    if fetch and last_audio is None and tick >= 4:
                        print('No audio packets within five seconds', flush=True)
                        break
                    if finished.is_set() or (last_audio and time.monotonic()-last_audio > 12):
                        break
                    if not client.is_connected:
                        print('Disconnected early')
                        break
            finally:
                for uuid in subscribed:
                    if client.is_connected:
                        try:
                            await client.stop_notify(uuid)
                        except OSError as error:
                            print('Notification cleanup:', error)
                print('Packets:', dict(counts))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('seconds', type=int, nargs='?', default=60)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--count', action='store_true')
    group.add_argument('--fetch', action='store_true', help='Experimental: request offline audio without clear or reset')
    parser.add_argument('--reset-transfer', action='store_true', help='Stop a stalled transfer before fetching')
    args = parser.parse_args()
    asyncio.run(listen(args.seconds, args.count, args.fetch, args.reset_transfer))
