import contextlib
import os
import sys
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from scipy.signal import resample_poly
from math import gcd
from .assets import verify_group


@contextlib.contextmanager
def working_directory(path):
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def load_audio(path, max_seconds=30):
    info = sf.info(path)
    if info.duration > max_seconds:
        raise ValueError(f"Audio {path} is {info.duration:.1f}s, limit {max_seconds}s; no silent truncation")
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    x = x[:, 0]  # Exact channel policy of official infer.py.
    if sr != 16000:
        # Use the same torchaudio resampler as the official implementation.
        import torchaudio
        x = torchaudio.functional.resample(torch.from_numpy(x), sr, 16000).numpy()
    if len(x) < 8000 or not np.isfinite(x).all() or float(np.mean(x ** 2)) < 1e-10:
        raise ValueError("Need finite, non-silent speech of at least 0.5 seconds")
    return np.ascontiguousarray(x)


def save_audio(path, x):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    clipping = float(np.mean(np.abs(x) >= 1))
    sf.write(path, x, 16000, subtype="PCM_16")
    return clipping


class VoiceMark:
    def __init__(self, assets, device="auto", threads=4):
        assets = Path(assets).resolve()
        self.lock = verify_group(assets)
        torch.set_num_threads(threads)
        self.device = "cuda" if device == "auto" and torch.cuda.is_available() else ("cpu" if device == "auto" else device)
        if self.device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA requested but unavailable; inspect torch/CUDA installation")
        sys.path.insert(0, str(assets))
        with working_directory(assets):
            from models import SBW
            import collections, typing, omegaconf
            # Both checkpoints must have passed the pinned file digests above.
            previous = os.environ.get("TORCH_FORCE_WEIGHTS_ONLY_LOAD")
            os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = "1"
            try:
                self.model = SBW()
            finally:
                if previous is None:
                    os.environ.pop("TORCH_FORCE_WEIGHTS_ONLY_LOAD", None)
                else:
                    os.environ["TORCH_FORCE_WEIGHTS_ONLY_LOAD"] = previous
            allowed = [collections.defaultdict, omegaconf.dictconfig.DictConfig, list,
                       omegaconf.base.Metadata, omegaconf.listconfig.ListConfig, int, dict,
                       typing.Any, omegaconf.nodes.AnyNode, omegaconf.base.ContainerMetadata]
            with torch.serialization.safe_globals(allowed):
                checkpoint = torch.load(assets / "voicemark.pth", map_location="cpu", weights_only=True)
        state = {k.removeprefix("module."): v for k, v in checkpoint["model_state_dict"].items()}
        incompatible = self.model.load_state_dict(state, strict=False)
        # Frozen tokenizer is separately loaded with strict=True in the original implementation.
        bad_missing = [k for k in incompatible.missing_keys if not k.startswith("st_model.")]
        if bad_missing or incompatible.unexpected_keys:
            raise RuntimeError(f"Incomplete learned weights: {bad_missing}, unexpected: {incompatible.unexpected_keys}")
        self.load_report = {"epoch": checkpoint.get("epoch"), "missing_frozen_keys": incompatible.missing_keys,
                            "missing_learned_keys": bad_missing, "unexpected_keys": incompatible.unexpected_keys}
        self.model.to(self.device).eval()

    def tensor(self, x):
        return torch.from_numpy(np.ascontiguousarray(x)).float().reshape(1, 1, -1).to(self.device)

    @torch.inference_mode()
    def embed(self, x, bits):
        message = torch.tensor([[int(b) for b in bits]], dtype=torch.long, device=self.device)
        output = self.model(self.tensor(x), message=message)
        return {key: value[0, 0].cpu().numpy() for key, value in output.items()}

    @torch.inference_mode()
    def decode(self, x):
        prob, bits, _ = self.model.detect_watermark(self.tensor(x))
        return float(prob), "".join(str(int(b)) for b in bits[0].cpu().tolist())
