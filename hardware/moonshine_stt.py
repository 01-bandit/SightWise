"""Moonshine speech-to-text (2026-12-10): a faster drop-in for WhisperTranscriber.

Why: Whisper's encoder always processes a 30-second window, however short the command, so on the Pi
every transcription costs ~3.5 s (5 s while YOLO runs). Moonshine (Useful Sensors, MIT licence) is an
encoder-decoder made for small devices whose encoder works on the real length of the audio, so a 2 s
command costs a fraction of that. English only.

Model files (laptop -> rsync to the Pi, they are not downloaded at run time):
    models/moonshine/<variant>/encoder_model.onnx, decoder_model_merged.onnx   (from Hugging Face
    UsefulSensors/moonshine, onnx/merged/<tiny|base>/<float|quantized>)
    models/moonshine/tokenizer.json

Runs on onnxruntime (already on the Pi for Piper) and tokenizers (already there for faster-whisper):
no new Python package. The decoding loop follows the reference code of useful-moonshine-onnx
(greedy, with the decoder's key/value cache), plus a confidence value (mean token log-probability)
so the same "low confidence" filter as Whisper can reject background talk.

transcribe(pcm_int16) -> (text, segments) with the same shape as WhisperTranscriber.
"""
import math
import time
from pathlib import Path

import numpy as np

import config

SAMPLE_RATE = 16000
SHAPES = {"tiny": (6, 8, 36), "base": (8, 8, 52)}      # layers, key/value heads, head dim
START_TOKEN, EOS_TOKEN = 1, 2


class MoonshineTranscriber:
    def __init__(self, variant=None, threads=None, models_dir=None):
        import onnxruntime as ort
        import tokenizers
        self.variant = variant or config.MOONSHINE_VARIANT                 # e.g. "tiny" or "tiny-q"
        root = Path(models_dir or config.MOONSHINE_DIR)
        d = root / self.variant
        self.model_dir = str(d)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads or config.WHISPER_THREADS
        opts.inter_op_num_threads = 1
        prov = ["CPUExecutionProvider"]
        self.encoder = ort.InferenceSession(str(d / "encoder_model.onnx"), opts, providers=prov)
        self.decoder = ort.InferenceSession(str(d / "decoder_model_merged.onnx"), opts, providers=prov)
        self.enc_inputs = {i.name for i in self.encoder.get_inputs()}
        self.dec_inputs = {i.name for i in self.decoder.get_inputs()}
        self.layers, self.heads, self.head_dim = SHAPES[self.variant.split("-")[0]]
        self.tokenizer = tokenizers.Tokenizer.from_file(str(root / "tokenizer.json"))

    def generate(self, audio):
        """audio: float32 [samples] at 16 kHz -> (token ids, mean log-probability)."""
        x = audio[None, :].astype(np.float32)
        enc = {"input_values": x}
        mask = np.ones_like(x, dtype=np.int64)
        if "attention_mask" in self.enc_inputs:
            enc["attention_mask"] = mask
        hidden = self.encoder.run(None, enc)[0]
        past = {f"past_key_values.{i}.{a}.{b}": np.zeros((0, self.heads, 1, self.head_dim), np.float32)
                for i in range(self.layers) for a in ("decoder", "encoder") for b in ("key", "value")}
        # About 6.5 tokens per second of speech; a command never needs more than this cap
        # (and a stuck decoder can't run on, like Whisper's 22 s loops).
        max_len = min(config.WHISPER_MAX_TOKENS, int(math.ceil(len(audio) / SAMPLE_RATE * 8)) + 6)
        tokens, logps, ids = [], [], [[START_TOKEN]]
        for i in range(max_len):
            cached = i > 0
            inp = dict(input_ids=np.array(ids, dtype=np.int64), encoder_hidden_states=hidden,
                       use_cache_branch=np.array([cached]), **past)
            if "encoder_attention_mask" in self.dec_inputs:
                inp["encoder_attention_mask"] = mask
            logits, *present = self.decoder.run(None, inp)
            row = logits[0, -1].astype(np.float64)
            nxt = int(row.argmax())
            m = row.max()
            logps.append(float(row[nxt] - m - math.log(np.exp(row - m).sum())))   # log-softmax
            if nxt == EOS_TOKEN:
                break
            tokens.append(nxt)
            ids = [[nxt]]
            for k, v in zip(past.keys(), present):
                if not cached or "decoder" in k:     # the encoder cross-attention cache is fixed after step 0
                    past[k] = v
        return tokens, (sum(logps) / len(logps) if logps else -99.0)

    def transcribe(self, pcm_int16):
        audio = pcm_int16.astype(np.float32) / 32768.0
        if len(audio) < SAMPLE_RATE // 10:
            return "", []
        tokens, avg_logprob = self.generate(audio)
        text = self.tokenizer.decode(tokens).strip()
        # no_speech_prob: Moonshine has no such output; 0 keeps accept()'s check neutral.
        return text, [{"text": text, "no_speech_prob": 0.0, "avg_logprob": avg_logprob}]


if __name__ == "__main__":                         # quick check: python -m hardware.moonshine_stt file.wav
    import sys
    import wave
    t = MoonshineTranscriber()
    with wave.open(sys.argv[1]) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    t0 = time.perf_counter()
    print(t.transcribe(pcm), f"{time.perf_counter() - t0:.2f} s")
