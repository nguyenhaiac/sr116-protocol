"""SR116 health history via LoraFit 1.1.29 qf7, local reports only."""
import argparse
import asyncio
import csv
import json
import struct
from datetime import datetime, timedelta
from pathlib import Path

from listen import BleakClient, normalize_uuid_16 as uuid, parse
from bleak.exc import BleakError

FORMATS = {6: '<BB', 0x1d: '<6sIHH', 0x21: '<6sHIHH', 0x22: '<6sBB', 0x24: '<6sBBh4s',
           11: '<6sB', 0x15: '<6sh', 0x18: '<6sB'}
NAMES = {6: 'Battery', 0x1d: 'Current activity', 0x21: 'Activity history', 0x22: 'Sleep',
         0x24: 'Health history', 11: 'Heart rate', 0x15: 'Temperature', 0x18: 'SpO2'}


def decode(cmd, data):
    fmt = FORMATS[cmd]
    size = struct.calcsize(fmt)
    if len(data) % size:
        raise ValueError(f'{len(data)} bytes; expected multiples of {size}')
    for pos in range(0, len(data), size):
        item = data[pos:pos+size]
        if item == b'\xff'*size:
            continue
        values = struct.unpack(fmt, item)
        row = {'source': NAMES[cmd]}
        if cmd == 6:
            row.update(battery_pct=values[0], charging_code=values[1])
        else:
            seconds = int.from_bytes(values[0], 'little')
            row['device_seconds'] = seconds
            if 0 < seconds < 253402300800:
                row['ring_local'] = (datetime(1970,1,1)+timedelta(seconds=seconds)).isoformat()
            if cmd in (0x1d, 0x21):
                if cmd == 0x21:
                    row['duration_raw'] = values[1]
                row.update(steps=values[-3], calories_raw=values[-2], distance_raw=values[-1])
            elif cmd == 0x22:
                row.update(sleep_quality_code=values[1], movement=values[2])
            elif cmd == 0x24:
                row.update(hr_raw=values[1], spo2_raw=values[2], temp_raw=values[3], reserved=values[4].hex())
            else:
                row[{11:'hr_raw', 0x15:'temp_raw', 0x18:'spo2_raw'}[cmd]] = values[1]
            if 0 < row.get('hr_raw',0) < 255:
                row['heart_bpm'] = row['hr_raw']
            if 0 < row.get('spo2_raw',0) <= 100:
                row['spo2_pct'] = row['spo2_raw']
            if row.get('temp_raw',0) not in (0,-1,-32768,32767):
                row['temperature_C'] = row['temp_raw'] / (10 if cmd==0x24 else 100)
        yield row


async def collect(args, folder, rows, notes):
    device = BleakClient('73:01:06:00:0A:F2', timeout=12, winrt={'use_cached_services':True},
                         services=[uuid(0x56ff)])
    device._backend._device_info = 0x730106000AF2
    queues = {cmd:asyncio.Queue() for cmd in FORMATS}
    async def send(cmd, payload=b''):
        packet = struct.pack('<5H',0xfcfe,cmd,1,1,len(payload))+payload
        await device.write_gatt_char(uuid(0x33f3),packet,response=True)

    async def request(cmd, payload, reply=None, timeout=4):
        reply = reply or cmd
        name = NAMES[reply]
        print('Reading',name, f'(up to {timeout}s)',flush=True)
        queues[reply] = asyncio.Queue()
        await send(cmd,payload)
        chunks = {}
        total = None
        while True:
            try:
                _, n, index, data = await asyncio.wait_for(queues[reply].get(),timeout)
            except TimeoutError:
                notes.append(f'{name}: no reply' if not chunks else f'{name}: incomplete {len(chunks)}/{total}')
                return
            if reply in (11,0x15,0x18):
                n = index = 1
            if not (1 <= index <= n) or total not in (None,n):
                notes.append(f'{name}: unexpected sequence {index}/{n}')
                return
            total = n
            chunks[index] = data
            if len(chunks)==total:
                break
        try:
            items = list(decode(reply,b''.join(chunks[i] for i in range(1,total+1))))
        except ValueError as exc:
            notes.append(f'{name}: {exc}')
            return
        rows.extend(items)
        notes.append(f'{name}: {len(items)} sample(s)')

    print('Connecting to SR116-0AF2...',flush=True)
    with (folder/'packets.jsonl').open('x') as log:
        def receive(_,data):
            p = parse(data)
            if p and p[0] in queues:
                print(json.dumps({'at':datetime.now().isoformat(),'hex':data.hex()}),file=log,flush=True)
                queues[p[0]].put_nowait(p)
        async with device:
            await device.start_notify(uuid(0x33f4),receive)
            await asyncio.sleep(1)
            for cmd, payload in [(6,b'\0\0'),(0x1d,b''),(0x24,bytes([args.selector])),(0x21,bytes([args.selector])),(0x22,bytes([args.selector]))]:
                await request(cmd,payload)
                await asyncio.sleep(.25)
            if args.measure:
                for start, stop, reply in [(7,8,11),(0x17,0x17,0x18),(0x14,0x14,0x15)]:
                    try:
                        await request(start,b'' if start==7 else b'\x01',reply,60)
                    finally:
                        if device.is_connected:
                            await send(stop,b'' if stop==8 else b'\x00')
                    await asyncio.sleep(1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--selector',type=int,default=0,choices=range(0,8),help='History selector byte')
    parser.add_argument('--measure',action='store_true',help='Also temporarily activate live sensors')
    args = parser.parse_args()
    asyncio.run(run_report(args))


async def run_report(args):
    folder = Path(__file__).parent / datetime.now().strftime('health-%Y%m%d-%H%M%S-%f')
    folder.mkdir()
    rows, notes = [], []
    try:
        await collect(args,folder,rows,notes)
    except TimeoutError:
        notes.append('Bluetooth timed out. Wake the ring and disconnect LoraFit, then retry.')
    except (OSError, RuntimeError, BleakError) as exc:
        notes.append(str(exc))
    finally:
        if rows:
            with (folder/'health.csv').open('x',newline='') as f:
                writer = csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
                writer.writeheader()
                writer.writerows(rows)
        for field in ['battery_pct','steps','heart_bpm','spo2_pct','temperature_C']:
            values = [r for r in rows if field in r and (field!='steps' or r['source']=='Current activity')]
            if values:
                r = max(values,key=lambda r:r.get('device_seconds',0))
                notes.append(f"{field}: {r[field]} {r.get('ring_local','')} [{r['source']}]")
        report = '\n'.join(notes)
        (folder/'summary.txt').write_text(report,encoding='utf8')
        print(report,folder,sep='\n')
    return folder


if __name__=='__main__':
    main()
