import argparse
import asyncio
import struct
import time
from pathlib import Path

from listen import BleakClient, normalize_uuid_16, parse
from decode import decode


def mode(value):
    return struct.pack('<6H', 0xfcfe, 0x30, 1, 1, 2, value)


async def record(seconds):
    print('Connecting to SR116-0AF2...', flush=True)
    device = BleakClient('73:01:06:00:0A:F2', winrt={'use_cached_services': True},
                         services=[normalize_uuid_16(0x56ff)], timeout=10)
    device._backend._device_info = 0x730106000AF2
    command = normalize_uuid_16(0x33f3)
    out = Path(__file__).with_name(f'live-{time.time_ns()}.opusraw')
    first = asyncio.Event()
    loop = asyncio.get_running_loop()
    last = None

    def receive(_, data):
        nonlocal last
        packet = parse(data)
        if not packet or packet[0] not in (0x32, 0x33):
            return
        audio = packet[3][6:]
        if not audio or len(audio) % 40:
            print('Unexpected audio packet size:', len(data), flush=True)
            return
        raw.write(audio)
        last = loop.time()
        if not first.is_set():
            print('Receiving audio. Speak now. Ctrl+C to finish early.', flush=True)
            first.set()

    try:
        with out.open('xb') as raw:
            async with device as client:
                print('Connected. Enabling notifications...', flush=True)
                await client.start_notify(normalize_uuid_16(0x33f4), receive)
                print('Requesting live recording...', flush=True)
                try:
                    await client.write_gatt_char(command, mode(1), response=True)
                    try:
                        await asyncio.wait_for(first.wait(), 5)
                    except TimeoutError:
                        print('No live audio within 5 seconds. Stopping.', flush=True)
                        return
                    deadline = loop.time() + seconds
                    while loop.time() < deadline:
                        await asyncio.sleep(0.1)
                        if not client.is_connected or loop.time()-last > 3:
                            print('Audio interrupted.', flush=True)
                            break
                finally:
                    if client.is_connected:
                        await client.write_gatt_char(command, mode(0), response=True)
                        print('Stop command sent.', flush=True)
                        await asyncio.sleep(0.3)
                    else:
                        print('Disconnected. Check recording status on the ring.')
    finally:
        if first.is_set():
            wav = out.with_suffix('.wav')
            audio = decode(out.read_bytes())
            with wav.open('xb') as dest:
                dest.write(audio)
            print('Saved:', wav)
        elif out.exists() and out.stat().st_size==0:
            out.unlink()
    return first.is_set()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Stream SR116 live audio to a local WAV')
    parser.add_argument('seconds', type=int, nargs='?', default=10)
    args = parser.parse_args()
    if args.seconds < 1:
        parser.error('Duration must be positive')
    try:
        asyncio.run(record(args.seconds))
    except KeyboardInterrupt:
        pass
    except TimeoutError:
        print('Bluetooth timed out at the step shown above. Wake the ring and retry.')
