import json, os, subprocess
import numpy as np
from vosk import Model, KaldiRecognizer, SetLogLevel

SetLogLevel(-1)
MODEL = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "models", "vosk-model-small-en-us-0.15")
RATE = 16000
FRAMES = 4000
GAIN = 1.0

rec = KaldiRecognizer(Model(MODEL), RATE)
cmd = ["arecord", "-q", "-D", "plughw:CARD=sph0645", "-c", "2", "-r", str(RATE), "-f", "S32_LE", "-t", "raw"]
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
print("Listening... speak now (Ctrl+C to stop)")
try:
    while True:
        raw = proc.stdout.read(FRAMES * 8)
        if len(raw) < FRAMES * 8:
            break
        x = np.frombuffer(raw, dtype=np.int32)[0::2].astype(np.float64) / 65536.0
        x -= x.mean()
        pcm = np.clip(x * GAIN, -32768, 32767).astype(np.int16).tobytes()
        if rec.AcceptWaveform(pcm):
            text = json.loads(rec.Result()).get("text", "")
            if text:
                print("Heard:", text)
except KeyboardInterrupt:
    pass
finally:
    proc.terminate()
