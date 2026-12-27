"""Bit order follows the official embedder/decoder; no hex conversion is needed."""
import random
import numpy as np


def hamming(a, b):
    if len(a) != len(b) or set(a + b) - {"0", "1"}:
        raise ValueError("Equal length binary strings required")
    return sum(x != y for x, y in zip(a, b))


def candidates(truth, seed):
    # Unique alternatives, exclude truth; bank fixed per sample across all attacks.
    rng = random.Random(seed)
    others = rng.sample([v for v in range(65536) if v != int(truth, 2)], 99)
    return [truth] + [f"{v:016b}" for v in others]


def bit_metrics(truth, prediction, bank):
    if len(truth) != 16 or len(prediction) != 16:
        raise ValueError("VoiceMark uses 16 bits")
    distances = [hamming(prediction, c) for c in bank]
    best = min(distances)
    tied = sum(d == best for d in distances)
    in_tie = distances[0] == best
    return {"bit_acc": 1 - hamming(truth, prediction) / 16,
            "message_exact": int(truth == prediction), "bit_errors": hamming(truth, prediction),
            "far_expected": 1 - (1 / tied if in_tie else 0),
            "far_optimistic": int(not in_tie),
            "far_pessimistic": int(not in_tie or tied > 1),
            "candidate_tie": int(tied > 1), "candidate_count": len(bank)}


def quality(reference, output, sr=16000, perceptual=False):
    n = min(len(reference), len(output))
    if n < 1:
        raise ValueError("Empty signal")
    a = np.asarray(reference[:n], dtype=np.float64)
    b = np.asarray(output[:n], dtype=np.float64)
    ac, bc = a - a.mean(), b - b.mean()
    energy = np.sum(ac * ac)
    if energy < 1e-12:
        raise ValueError("Silent reference")
    target = np.dot(bc, ac) / energy * ac
    value = 10 * np.log10((np.sum(target ** 2) + 1e-12) / (np.sum((bc - target) ** 2) + 1e-12))
    result = {"si_snr_db": float(value), "aligned_samples": n,
              "reference_samples": len(reference), "output_samples": len(output)}
    if perceptual:
        from pesq import pesq
        from pystoi import stoi
        result.update(pesq=float(pesq(sr, a, b, "wb")), stoi=float(stoi(a, b, sr, extended=False)))
    return result


def bootstrap_mean(values, seed=2025, replicates=2000):
    x = np.asarray(values, dtype=np.float64)
    if len(x) == 0:
        return None
    rng = np.random.default_rng(seed)
    means = [float(rng.choice(x, len(x), replace=True).mean()) for _ in range(replicates)]
    return {"mean": float(x.mean()), "ci95": np.quantile(means, [.025, .975]).tolist(), "n": len(x)}
