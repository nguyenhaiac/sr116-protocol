# SR116-0AF2 Bluetooth LE Protocol

Reverse-engineered from the **LoraFit 1.1.29-gp** Android application and verified
against a physical **SR116-0AF2** smart ring.


This document separates **hardware-verified behavior** from **static app evidence** and
**unresolved questions**. All multi-byte fields are little-endian unless noted.

---

## 1. GATT interface

Standard Bluetooth base UUID: `0000xxxx-0000-1000-8000-00805f9b34fb`

| Service | Characteristic | Properties | Purpose |
|---|---|---|---|
| `0x56FF` custom | `0x33F3` | Write, WriteWithoutResponse | Send protocol commands |
| `0x56FF` custom | `0x33F4` | Notify | Responses, events, audio, health data |
| `0xFF12` custom | `0xFF15` | Read, WriteWithoutResponse | Secondary channel — no traffic observed |
| `0xFF12` custom | `0xFF14` | Notify | Secondary notifications — no traffic observed |
| `0x180F` Battery | `0x2A19` | Read, Notify | Standard battery level; read 5%, 8% during tests |
| `0x180A` Device Info | `0x2A50` | Read | PnP ID observed as `01-AC-05-20-02-10-01` |
| `0x1800` GAP | `0x2A00` / `0x2A01` | Read | Device name / appearance |
| `0x1801` GATT | `0x2A05` | Indicate | Standard service-changed indicator |
| `0x1812` HID | multiple | HID | Keyboard, mouse, touch screen, consumer control |
| `0xFEF5` vendor | multiple | various | Unknown vendor service; purpose not verified |

### Connection notes

- Enable notifications on `0x33F4` **before** writing commands to `0x33F3`.
- Use a large ATT MTU for audio. Observed audio notifications are **496 bytes**;
  request MTU 517 on Android. If smaller notifications arrive, frames may need
  reassembly across notifications.
- Windows/Bleak: an already-connected ring may no longer advertise. The helper scripts
  use cached GATT services and set the backend device handle directly.
- Disconnect LoraFit and any other open host before testing. BLE peripherals generally
  cannot maintain independent connections to multiple centrals.
- No encryption, authentication, or checksum was observed in the protocol payloads.
  Treat captures and recordings as private data.

---

## 2. Packet framing

Every framed packet starts with `FE FC`:

```text
Offset  Size  Field
0       2     Magic: FE FC
2       2     Command ID (uint16)
4       2     Total packets in this response (uint16)
6       2     Current packet index (uint16, starts at 1)
8       2     Payload length (uint16)
10      N     Payload (N bytes)
```

- Response packets for the same command share `total` and increment `index` from 1 to `total`.
- Multi-packet responses must be reassembled by index.
- Audio command `0x34` uses `total` up to 5,342 packets; `index` identifies sequence order.
- Some notifications are **unframed** (they do not begin with `FE FC`), especially during
  startup. Ignore them when parsing framed packets, but preserve them in captures.

### Command frame builder

The helper scripts build outgoing command frames with:

```python
struct.pack('<5H', 0xfcfe, command, 1, 1, len(payload)) + payload
```

which is equivalent to `FE FC <cmd u16> 01 00 01 00 <len u16> <payload>`.

---

## 3. Observed startup traffic

A connection typically produces these notifications in order. Values vary between
connections (timestamps and trailing bytes change).

| Command | Observed payload / meaning | Status |
|---|---|---|
| `0x25` | 12 bytes: `88 00` + address `73 01 06 00 0A F2` + 4 unknown bytes | Address confirmed; remaining fields unknown |
| unframed | `0C 88 00 73 01 06 00 0A F2 3A 00 48 00` | Unknown startup block |
| `0x44` | `0A` + ASCII `SR116-0AF2` (length-prefixed name) | Verified |
| `0x37` | `02 00 00 01` | Unknown capability/status field |
| `0x1D` | 14-byte current activity record (see §5) — usually zeros initially | Verified format |
| `0x2F` | `40 00` | Unknown audio/status field |
| `0x06` | 2-byte battery push, e.g. `11 01` = 17%, charging code 1 | Verified format |

Example `0x25` notification:

```hex
FE FC 25 00 01 00 01 00 0C 00 88 00 73 01 06 00 0A F2 DA A5 01 A0
```

Example `0x44`:

```hex
FE FC 44 00 01 00 01 00 0B 00 0A 53 52 31 31 36 2D 30 41 46 32
```

### Uninterpreted notifications

- `0x35` with empty payload (`FE FC 35 00 01 00 01 00 00 00`) was received when no
  audio was returned / around empty transfers. Exact semantics are unconfirmed.
- `0x11` with empty payload was observed after a long idle wait. Meaning unknown.
- `0x36` is sent by the ring after a completed audio download (see §7) and is also the
  command used to clear a recording.

---

## 4. Command summary

| Command | Direction | Payload | Function | Evidence |
|---|---|---|---|---|
| `0x06` | TX / RX / notify | TX `00 00`; RX `BB BB` | Battery percent + charging code | Hardware verified |
| `0x07` | TX | empty | Start live heart-rate measurement | Hardware verified |
| `0x08` | TX | empty | Stop live heart-rate measurement | Sent after measurement |
| `0x0B` | RX | `6-byte timestamp + HR byte` | Live heart-rate result | Hardware verified (80 bpm) |
| `0x14` | TX | `01` start, `00` stop | Temperature sensor control | Sent; no result observed |
| `0x15` | RX | `6-byte timestamp + int16` | Live temperature | Not observed |
| `0x17` | TX | `01` start, `00` stop | SpO₂ sensor control | Hardware verified |
| `0x18` | RX | `6-byte timestamp + SpO₂ byte` | Live SpO₂ result | Hardware verified (98%) |
| `0x1D` | RX / notify | 14 bytes per record | Current activity | Hardware verified |
| `0x21` | TX/RX | selector byte → 16 bytes/record | Activity history | No reply observed |
| `0x22` | TX/RX | selector byte → 8 bytes/record | Sleep/movement history | Hardware verified |
| `0x24` | TX/RX | selector byte → 14 bytes/record | Health history | Hardware verified |
| `0x30` | TX | `01 00` start, `00 00` stop | Live/streaming audio mode | Static + app method; live stream not verified |
| `0x32`, `0x33` | RX | `6-byte timestamp + Opus frames` | Live audio stream | Unverified (never observed) |
| `0x34` | TX/RX | TX empty; RX audio chunks | Download oldest offline recording | Hardware verified |
| `0x36` | TX/RX | uint16 count | Ring completion marker; clear/ack command | Hardware verified for clearing |
| `0x3D` | TX/RX | TX empty; RX uint16 count | Query stored recording count | Hardware verified |
| `0x3F` | TX | empty | Stop offline recording | Static only |
| `0x40` | TX | empty | Stop/reset an offline transfer | Hardware verified recovery from stall |
| `0x44` | RX | length-prefixed name | Device name | Hardware verified |
| `0x2F` | RX | `40 00` | Unknown | Unresolved |

---

## 5. Health and activity protocol

All history responses are composed of fixed-size records. Records consisting entirely
of `0xFF` bytes are skipped. Timestamps are **6-byte little-endian seconds** (48-bit).

Timestamp handling: LoraFit's `qf7.readTimestamp()` reads six bytes LE and then calls
`BleCommonUtils.deviceTimestampToUtcTimestamp()`, which subtracts the host timezone
offset from the seconds value. The helper scripts currently interpret the raw value as
naive Unix seconds. Confirm timezone convention on the target host before using
timestamps for long-term health records.

### 5.1 Battery — command `0x06`

Request payload: `00 00` (2 bytes). Response payload: 2 bytes.

```text
Offset  Size  Field
0       1     Battery percent (0–100)
1       1     Charging code (meaning unverified; observed 1 while charging)
```

Verified example:

```hex
FE FC 06 00 01 00 01 00 02 00 11 01
```

=> 17% battery, charging code 1. The ring also pushes `0x06` notifications while
measuring sensors; ignore unsolicited battery packets when waiting for another reply.
The standard GATT characteristic `0x2A19` also returns battery percent.

### 5.2 Current activity — `0x1D`

Request payload: empty. Response/notification: one 14-byte record (struct `<6sIHH`):

```text
Offset  Size  Field
0       6     Device timestamp (LE seconds)
6       4     Steps (uint32 LE)
10      2     Calories raw (uint16 LE) — units unverified
12      2     Distance raw (uint16 LE) — units unverified
```

Hardware-verified fields; observed values were 0 in early tests. The raw calorie and
distance units are not established by the protocol parser and are labelled `raw` in
the helper output.

### 5.3 Activity history — `0x21`

Request payload: one selector byte (`0`–`7`). Response: records of 16 bytes
(struct `<6sHIHH`):

```text
Offset  Size  Field
0       6     Device timestamp
6       2     Duration raw (uint16)
8       4     Steps (uint32)
12      2     Calories raw (uint16)
14      2     Distance raw (uint16)
```

Selector `0` and `1` returned **no reply** during testing. The layout is from LoraFit's
static parser; no hardware record has been decoded yet. Selector meaning is not proven
to be a day offset.

### 5.4 Sleep / movement — `0x22`

Request payload: one selector byte. Response: 8-byte records (struct `<6sBB`):

```text
Offset  Size  Field
0       6     Device timestamp
6       1     sleep_quality_code
7       1     movement
```

Hardware verified: one request returned 15 samples, later 18 samples, at roughly
5-minute intervals. Sleep-quality and movement code meanings are **not** verified.
These are movement/sleep samples, not confirmed sleep stages or sleep duration.
Example record:

```hex
4B 71 2E 6B 00 00 00 02
```

=> timestamp bytes `4B 71 2E 6B 00 00` (1798205771), quality code 0, movement 2.

### 5.5 Health history — `0x24`

Request payload: one selector byte. `0` worked; selector `1` returned no reply in one
test. Response: 14-byte records (struct `<6sBBh4s`):

```text
Offset  Size  Field
0       6     Device timestamp
6       1     Heart rate raw (BPM; 1..254 valid)
7       1     SpO₂ raw (%; 1..100 valid)
8       2     Temperature raw (int16 LE; °C × 10; 0.1 °C resolution)
10      4     Reserved / unknown (changes between readings)
```

Verified example record:

```hex
DF 76 2E 6B 00 00 90 62 36 01 15 64 00 24
```

Decoded: timestamp `DF 76 2E 6B 00 00` (1798207199 → `2026-12-25 13:59:59`
in the helper's naive interpretation), heart rate `0x90` = **144 bpm**, SpO₂
`0x62` = **98%**, temperature `0x0136` = 310 → **31.0 °C**, reserved `15640024`.

Hardware retrieved 3 records initially, then 6 records on a later sync covering
13:59–14:59 at roughly 5-minute scheduling. The four reserved bytes are preserved in
the helper CSV; their meaning is unresolved. Temperature is a ring sensor reading and
is not verified as core body temperature.

### 5.6 Live sensor commands

| Sensor | Start | Stop | Result | Notes |
|---|---|---|---|---|
| Heart rate | `0x07` empty | `0x08` empty | `0x0B` payload `<6sB` | Hardware verified: 80 bpm after ~60 s |
| SpO₂ | `0x17` payload `01` | `0x17` payload `00` | `0x18` payload `<6sB` | Hardware verified: 98% after ~58–60 s |
| Temperature | `0x14` payload `01` | `0x14` payload `00` | `0x15` payload `<6sh` (value / 100 °C) | Sent; no result within 60 s observed |

Live measurements can take about 60 seconds per sensor. Keep the ring still/worn.
A single call may fail to return a value (e.g. heart rate timed out once, later
returned 80 bpm; temperature returned no reply in tested runs). `health.py --measure`
waits up to 60 s per sensor and always attempts the stop command.

---

## 6. Audio recording protocol

### 6.1 Storage model

The ring stores **offline recordings** in a queue. They are independent of a live
connection; recordings created by the ring while disconnected are available later.

- `0x3D` queries how many recordings are stored.
- `0x34` requests the **oldest/current** recording. It does **not** remove it from the ring;
  downloading twice returns the same audio.
- A completed download is followed by a `0x36` notification containing a 16-bit count.
- To advance to the next recording, the host sends `0x36` after verifying a local backup.
  In the tested 2-file case, the ring reported count `2`, the completed download produced
  `0x36` payload `02 00`; echoing `0x36` with `02 00` dropped stored count from **2 → 1**,
  and the next `0x34` request returned the next recording (30 packets, 7.2 s).
- Retrieval does not require clearing; repeated `0x34` retrieval of the same file was
  verified.
- Do **not** send `0x36` until a complete local copy has been verified. The current
  helper scripts intentionally do not send `0x36` automatically.

### 6.2 Count — `0x3D`

```text
TX: FE FC 3D 00 01 00 01 00 00 00
RX: FE FC 3D 00 01 00 01 00 02 00 <count lo> <count hi>
```

Verified count replies: `01 00` (one recording), `02 00` (two recordings), `00 00`
(no recordings).

### 6.3 Download — `0x34`

Request payload: empty. The ring streams framed `0x34` packets:

```text
Offset  Size  Field
0       2     Magic FE FC
2       2     Command 0x0034
4       2     Total packets in recording
6       2     Packet index (1..total)
8       2     Payload length (observed 486 on Windows notifications)
10      6     Timestamp-like prefix (LE bytes; first packet used as recording start stamp)
16      480   Opus audio frames: 12 × 40-byte raw Opus packets
```

Observed notification size was **496 bytes** including the 10-byte header. Each packet
contains **12 × 40-byte Opus frames = 240 ms** of audio at 48 kHz mono (each 40-byte
packet is 20 ms). Every packet in observed captures included the 6-byte prefix before
its 40-byte frames; the helper extractor discards the prefix after the first packet and
uses packet 1's value as the recording timestamp. Whether later prefixes change
per-packet was not verified.

Verified examples:

| Recording | Packets | Duration | Notes |
|---|---:|---:|---|
| First test recording | 53 | 12.72 s | 53 × 12 × 20 ms; complete 53/53 retrieved twice |
| Second test recording | 30 | 7.20 s | Complete after clearing first |
| Long recording | 5,342 | 1,282.08 s ≈ 21 m 22 s | Partial retrieval 2,102 packets decoded to 504.48 s preview |

Example first audio header from a long recording:

```hex
FE FC 34 00 DE 14 01 00 E6 01 ...
```

=> command `0x34`, total `0x14DE` = 5342, index 1, payload length `0x01E6` = 486.

### 6.4 Completion marker / clear — `0x36`

After a download completes, the ring sends:

```text
FE FC 36 00 01 00 01 00 02 00 <uint16 count>
```

Observed payload `02 00` when the ring had 2 recordings. Sending the same `0x36`
command with that count payload after verification clears the oldest recording
(count went 2 → 1). LoraFit's static method is `clearOfflineAudioData(int remainingFileCount)`.

**This command is destructive.** Verify local WAV and byte-for-byte raw frames first.

### 6.5 Reset a stalled transfer — `0x40`

Send `0x40` with empty payload, wait about 1 second, then send `0x34`. In testing this
recovered a transfer that had stalled mid-stream and allowed a clean 30/30 packet
download from index 1. LoraFit's static name is `stopOfflineRecordTransfer()`.

### 6.6 Live streaming — `0x30`, `0x32`, `0x33` (experimental)

LoraFit's `controlAudioMode(int)` builds command `0x30` with a 2-byte payload:
`01 00` to start live/online recording and `00 00` to stop. Host code listens for
notifications `0x32`/`0x33` with the same 6-byte prefix + 40-byte frames format.

This was **not verified on hardware**. Attempts to get live audio from the Windows
helper did not produce `0x32`/`0x33` packets; the ring's physical recording gesture
still worked for offline recordings. Treat live streaming as experimental.

### 6.7 Other related commands

| Command | Static name | Notes |
|---|---|---|
| `0x2F` | — | Observed `40 00` at startup; meaning unknown |
| `0x35` | — | Observed empty payload around empty transfer; meaning unconfirmed |
| `0x3F` | `stopOfflineRecord()` | Stops offline recording; not exercised in helper tests |
| `0x40` | `stopOfflineRecordTransfer()` | Reset transfer; hardware recovery verified |

### 6.8 Decoding raw Opus frames

- Frames are **raw 40-byte Opus packets**, not an Ogg container. Concatenating frames
  into a file and renaming to `.ogg` will not work without Ogg framing.
- `decode.py` uses PyAV's `opus` decoder at 48 kHz mono and resamples to **16 kHz
  mono s16 WAV**. Output duration is `frames × 20 ms`.
- Windows helper WAV output: 16,000 Hz, mono, 16-bit PCM.
- Android MediaCodec (Codec2 `c2.android.opus.decoder`) notes verified during testing:
  - Provide `csd-0` = 19-byte `OpusHead` (version 1, 1 channel, pre-skip 312,
    input rate 48000, gain 0, mapping family 0).
  - Also provide `csd-1` = uint64 LE nanoseconds `6_500_000` (312 samples codec delay)
    and `csd-2` = uint64 LE nanoseconds `80_000_000` (80 ms pre-roll).
  - Without `csd-1`/`csd-2`, Android's C2 Opus decoder treats the first audio frames as
    codec-delay/seek-preroll headers and can discard all decoded samples as pre-skip.
  - MediaCodec output observed as 48 kHz mono PCM16. A 51-frame synthetic test decoded
    to 1.0135 s (51 × 960 samples minus 312 pre-skip = 48,648 samples).

---

## 7. Helper scripts in this folder

Run from `C:\Users\hainguyen\SR116` with the bundled virtual environment:

```powershell
.\.venv\Scripts\python.exe <script>
```

| Script | Purpose |
|---|---|
| `health.py` | Read battery, current activity, health history (`0x24`), sleep (`0x22`), optional activity history (`0x21`), and live measurements (`--measure`). Writes `health-<timestamp>/health.csv`, `summary.txt`, `packets.jsonl`. |
| `listen.py` | Connect and capture notifications to `capture-<ns>.tsv`. `--count` sends `0x3D`; `--fetch` sends `0x34`; `--reset-transfer` sends `0x40` then waits 1 s before `0x34`. Stops on last audio packet, 5 s no first audio, or 12 s idle. |
| `extract_audio.py` | Parse a **complete** `0x34` packet sequence from a TSV into `<capture>.<n>-<stamp>.opusraw`; validates index continuity and 40-byte frame alignment. |
| `decode.py` | Decode a TSV capture to WAV. `--partial` recovers a continuous prefix from a stalled/partial capture as `*.preview.wav`. |
| `record.py` | Experimental live microphone capture: sends `0x30` mode 1, listens for `0x32`/`0x33`, decodes to `live-*.wav`. Not verified on hardware; no live audio seen in attempts. |
| `Read Health.cmd` | Windows launcher for `health.py`. |
| `Measure Health.cmd` | Windows launcher for `health.py --measure`. |
| `Record Ring.cmd` | Windows launcher for `record.py`. |
| `inspect_app.py` | Static Android XAPK/DEX inspection helper (requires LoraFit XAPK in Downloads and `androguard` in `.venv`). |
| `PROTOCOL.md` | This document. |

### Examples

```powershell
# Read stored health data (selector 0)
.\.venv\Scripts\python.exe health.py

# Also trigger live heart rate, SpO2, temperature (up to 60 s each)
.\.venv\Scripts\python.exe health.py --measure

# Query recording count and listen for 5 seconds
.\.venv\Scripts\python.exe listen.py 5 --count

# Request the oldest recording (no clear)
.\.venv\Scripts\python.exe listen.py 120 --fetch

# Recover a stalled transfer: send 0x40, wait 1 s, then request 0x34
.\.venv\Scripts\python.exe listen.py 120 --fetch --reset-transfer

# Decode a complete capture, or recover a partial prefix
.\.venv\Scripts\python.exe decode.py capture-<ns>.tsv
.\.venv\Scripts\python.exe decode.py capture-<ns>.tsv --partial

# Extract raw Opus frames only (complete capture)
.\.venv\Scripts\python.exe extract_audio.py capture-<ns>.tsv
```

### TSV capture format

```text
elapsed_ms<TAB>channel<TAB>bytes<TAB>hex
```

`channel` is `33f4` (or `ff14` if secondary notifications appear). `hex` is the complete
notification bytes. The helpers do not send `0x36`; clearing requires manual/verified code.

### Health CSV fields

- `source`: `Battery`, `Current activity`, `Activity history`, `Sleep`, `Health history`,
  `Heart rate (live)`, `Blood oxygen (live)`, `Temperature (live)`
- `device_seconds`, `ring_local`: device timestamp as 6-byte LE seconds and naive ISO string
- `battery_pct`, `charging_code`
- `steps`, `calories_raw`, `distance_raw`, `duration_raw`
- `hr_raw` / `heart_bpm`, `spo2_raw` / `spo2_pct`, `temp_raw` / `temperature_C`
- `sleep_quality_code`, `movement`
- `reserved`: 4-byte hex field from health history

`summary.txt` reports the latest value per metric. Reports are local; nothing is uploaded.

---

## 8. Static LoraFit implementation references

Recovered with Androguard from `com.wq.lorafit` DEX files:

- `com/watchfun/bleManager/device2/CardManager2` dispatches to ring implementations
  `f97` (JYRingDevice, uses `qf7`) or `ea7` (JieTuo, uses `s97`).
- `qf7` and `s97` both implement packet framing (`buildPacket`), audio parsing
  (`parseAudioPacketData`), history parsing (`parseCommandData`), timestamp reading
  (`readTimestamp`), and device commands such as `getHealthRecord`, `getSleepData`,
  `getStepCountInfo`, `openHeartRate`, `closeHeartRate`, `openCloseSpo2`,
  `openCloseTemperature`, `controlAudioMode`, `getOfflineAudioData`,
  `clearOfflineAudioData`, `queryOfflineAudioFileCount`, `stopOfflineRecord`,
  `stopOfflineRecordTransfer`.
- `x90` (`AudioSessionCoordinator`) contains offline sync state handling; it queries
  `0x3D`, requests `0x34`, handles `0x36` completion/remaining count, and may stop/reset
  transfers before requesting data.
- `BleCommonUtils.deviceTimestampToUtcTimestamp` multiplies seconds by 1000, obtains the
  host timezone offset for that instant, subtracts offset seconds from the raw value.

Static evidence is from the shipped APK; not every method path has been exercised on
this specific ring firmware.

---

## 9. Known unknowns and cautions

Unresolved or unverified items:

- `0x25` trailing 4 bytes; unframed startup block; `0x37`, `0x2F`, `0x11` meanings.
- `0x35` exact semantics; whether all firmware versions emit `0x36` after every download.
- Health/activity history selector byte meaning (`0` worked; `1` no reply; not proven day offset).
- `0x21` activity history format is static-only; no hardware reply observed.
- Calorie and distance units in `0x1D`/`0x21`; charging code meanings; sleep quality and movement codes.
- Four reserved bytes in `0x24` health records.
- Whether audio packet timestamp prefixes advance per packet; timezone convention in `deviceTimestampToUtcTimestamp`.
- Live temperature result (`0x15`) and live streaming (`0x32`/`0x33`) not verified.
- FF12/FF15/FF14 purpose; FEF5 vendor service purpose.
- Ring storage capacity and how many days of history it retains.
- Whether `0x36` count semantics are always "remaining file count"; only the 2→1 transition was tested.

**Safety:** `0x36`, `0x3F`, `0x40`, and mode commands can alter ring state. Back up
recordings and verify raw frames before sending `0x36`. Keep `.tsv`, `.opusraw`, `.wav`,
and `health-*` files private: they contain audio, health data, and device identifiers.
