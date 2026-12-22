import hashlib
import json
import pytest
import soundfile as sf
import numpy as np
from vmkit.assets import verify
from vmkit.common import validate_manifest, write_jsonl


def test_lfs_pointer_or_truncation_not_accepted(tmp_path):
    p = tmp_path / "model"
    actual = b"actual model data"
    lock = {"size": len(actual), "sha256": hashlib.sha256(actual).hexdigest()}
    p.write_bytes(b"version https://git-lfs.github.com/spec/v1")
    assert not verify(p, lock)
    p.write_bytes(actual)
    assert verify(p, lock)
    p.write_bytes(actual[:-1])
    assert not verify(p, lock)


def test_duplicate_sample_cannot_leak_into_statistics(tmp_path):
    audio = tmp_path / "a.wav"
    sf.write(audio, np.ones(16000) * .1, 16000)
    row = {"id": "a", "audio": "a.wav", "watermark": "0" * 16}
    path = tmp_path / "m.jsonl"
    write_jsonl(path, [row, row])
    with pytest.raises(ValueError, match="Duplicate"):
        validate_manifest(path)


def test_manifest_relative_paths_are_manifest_relative(tmp_path):
    audio = tmp_path / "a.wav"
    sf.write(audio, np.ones(16000) * .1, 16000)
    path = tmp_path / "m.jsonl"
    write_jsonl(path, [{"id": "a", "audio": "a.wav", "watermark": "0" * 16}])
    assert validate_manifest(path)[0]["audio"] == str(audio.resolve())
