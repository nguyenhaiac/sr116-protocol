import csv, sys, wave, io
from pathlib import Path
from datetime import datetime, timezone
import av
from extract_audio import recordings

def decode(data):
    codec = av.CodecContext.create('opus', 'r')
    codec.layout = 'mono'
    codec.sample_rate = 48000
    resampler = av.AudioResampler(format='s16', layout='mono', rate=16000)
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wav:
        wav.setparams((1,2,16000,0,'NONE','NONE'))
        def emit(frame):
            for pcm in resampler.resample(frame):
                wav.writeframesraw(bytes(pcm.planes[0])[:pcm.samples*2])
        for i in range(0,len(data),40):
            for frame in codec.decode(av.Packet(data[i:i+40])):
                emit(frame)
        for frame in codec.decode(None):
            emit(frame)
        emit(None)
        print('Seconds:',wav.getnframes()/16000)
    return buf.getvalue()

if __name__ == '__main__':
    path=Path(sys.argv[1])
    partial='--partial' in sys.argv
    with path.open(newline='') as f:
        for i,(stamp,data) in enumerate(recordings(csv.DictReader(f,delimiter='\t'), partial),1):
            print('Device time (assuming Unix seconds):', datetime.fromtimestamp(stamp,timezone.utc))
            audio=decode(data)
            out=path.with_suffix(f'.{i}.preview.wav' if partial else f'.{i}.wav')
            with out.open('xb') as dest:
                dest.write(audio)
            print(out)
