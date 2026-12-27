"""Explicit lightweight evaluation protocol; NOT AudioCraft default replication."""
import subprocess
import tempfile
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfiltfilt, resample_poly

LIGHT = ["identity", "resample8k", "gain05", "gain12", "lowpass3k", "highpass300", "band300_3k", "noise30db", "mp3_64k"]
PARAMETERS = {"protocol": "a021-light-v1", "sample_rate": 16000, "resample8k": "16000->8000->16000 scipy polyphase",
              "gain05": 0.5, "gain12": 1.2, "filters": "6th order Butterworth zero-phase",
              "noise30db": "Gaussian, power SNR 30 dB, per-sample fixed seed", "mp3_64k": "ffmpeg libmp3lame 64 kbps mono"}


def apply(x, name, seed):
    if name == "identity":
        return x.copy()
    if name == "resample8k":
        return resample_poly(resample_poly(x, 1, 2), 2, 1)[:len(x)]
    if name.startswith("gain"):
        return x * {"gain05": .5, "gain12": 1.2}[name]
    if name in ("lowpass3k", "highpass300", "band300_3k"):
        freq, kind = {"lowpass3k": (3000, "lowpass"), "highpass300": (300, "highpass"),
                      "band300_3k": ([300, 3000], "bandpass")}[name]
        return sosfiltfilt(butter(6, freq, btype=kind, fs=16000, output="sos"), x).astype(np.float32)
    if name == "noise30db":
        rng = np.random.default_rng(seed)
        noise = rng.normal(size=len(x))
        noise *= np.sqrt(np.mean(x ** 2) / (1000 * np.mean(noise ** 2)))
        return (x + noise).astype(np.float32)
    if name == "mp3_64k":
        with tempfile.TemporaryDirectory() as tmp:
            src, mp3, dst = [Path(tmp) / s for s in ("input.wav", "compressed.mp3", "output.wav")]
            sf.write(src, x, 16000, subtype="PCM_16")
            for cmd in (["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c:a", "libmp3lame", "-b:a", "64k", str(mp3)],
                        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "16000", "-ac", "1", str(dst)]):
                subprocess.run(cmd, check=True, capture_output=True)
            y, _ = sf.read(dst, dtype="float32")
        return y
    raise ValueError("Unknown attack: " + name)
