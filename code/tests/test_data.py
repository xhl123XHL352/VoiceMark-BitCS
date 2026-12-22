import json
import subprocess
import sys
from pathlib import Path
import numpy as np
import soundfile as sf
from vmkit.common import read_jsonl, digest


def test_dataset_selection_preserves_whole_transcripts(tmp_path):
    for speaker in ("101", "202"):
        folder = tmp_path / speaker / "1"
        folder.mkdir(parents=True)
        text = []
        for i in range(2):
            uid = f"{speaker}-1-{i:04d}"
            x = np.sin(np.arange(64000) * .02).astype(np.float32) * .1
            sf.write(folder / (uid + ".flac"), x, 16000)
            text.append(f"{uid} FULL TRANSCRIPT FOR SPEAKER {speaker} UTTERANCE {i}.")
        (folder / f"{speaker}-1.trans.txt").write_text("\n".join(text))
    out = tmp_path / "selected.jsonl"
    cmd = [sys.executable, "-m", "vmkit.data", "librispeech", "--root", str(tmp_path), "--count", "4", "--out", str(out)]
    subprocess.run(cmd, check=True, capture_output=True)
    rows = read_jsonl(out)
    before = digest(out)
    subprocess.run(cmd, check=True, capture_output=True)
    assert before == digest(out)
    assert len(rows) == 4
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        assert sf.info(r["audio"]).duration == 4
        assert r["ref_text"].startswith("FULL TRANSCRIPT")
        assert r["speaker"] != by_id[r["target_id"]]["speaker"]
        assert r["ref_text"] != r["target_text"]
