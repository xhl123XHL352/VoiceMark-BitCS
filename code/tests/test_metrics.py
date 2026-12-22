import pytest
import numpy as np
from vmkit.metrics import hamming, candidates, bit_metrics, quality
from vmkit.attacks import apply


def test_binary_not_hex_distance():
    assert hamming("0111", "1000") == 4  # Hex magnitude distance would be 1.
    with pytest.raises(ValueError):
        hamming("00", "1")


def test_candidates_unique_repeatable_exclude_true():
    truth = "0" * 16
    bank = candidates(truth, 42)
    assert len(bank) == len(set(bank)) == 100
    assert bank[0] == truth
    assert bank == candidates(truth, 42)


def test_exact_is_not_bit_acc():
    truth = "0" * 16
    result = bit_metrics(truth, "0" * 15 + "1", [truth, "1" * 16])
    assert result["bit_acc"] == 15 / 16
    assert result["message_exact"] == 0


def test_far_ties_do_not_favor_truth_at_index_zero():
    truth = "0" * 16
    result = bit_metrics(truth, "0" * 15 + "1", [truth, "0" * 14 + "11"])
    assert result["far_expected"] == .5
    assert result["far_optimistic"] == 0
    assert result["far_pessimistic"] == 1


def test_wrong_candidate_wins():
    truth, pred = "0" * 16, "1" * 16
    result = bit_metrics(truth, pred, [truth, pred])
    assert result["far_expected"] == 1
    assert result["bit_acc"] == 0


def test_quality_scale_invariant():
    x = np.random.default_rng(1).normal(size=16000)
    assert quality(x, x * .2)["si_snr_db"] > 100
    with pytest.raises(ValueError):
        quality(x * 0, x)


def test_noise_snr_and_seed():
    x = np.sin(np.arange(16000) * .03).astype(np.float32)
    y = apply(x, "noise30db", 7)
    assert np.array_equal(y, apply(x, "noise30db", 7))
    assert 10 * np.log10(np.mean(x ** 2) / np.mean((y - x) ** 2)) == pytest.approx(30, abs=.001)


@pytest.mark.parametrize("attack", ["identity", "gain05", "gain12", "resample8k", "lowpass3k", "highpass300", "band300_3k"])
def test_attack_lengths_and_finite(attack):
    x = np.sin(np.arange(16001) * .03).astype(np.float32)
    y = apply(x, attack, 7)
    assert len(y) == len(x)
    assert np.isfinite(y).all()
