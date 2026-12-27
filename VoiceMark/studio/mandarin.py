"""Supply the actual reference and Whisper strings for a client-side CER recount."""
import hashlib
from pathlib import Path


def inputs(rows):
    from lab.content_report import mapping
    table = mapping()
    source = Path(__file__).resolve().parents[1] / "third_party/OpenCC/TSCharacters.txt"
    letters = set()
    observations = []
    for item in rows:
        if item.get("asr_metric") != "CER" or item["corpus"] != "mandarin":
            continue
        generated = item["bucket"] == "expanded"
        if not generated and (item["bucket"], item["chain"], item["kind"]) != ("open", "raw", "clean"):
            raise ValueError("普通话原音记录来源不符。")
        for field in ("asr_ref", "asr"):
            letters.update(item[field])
        fields = ("row", "id", "sha256", "duration", "asr_ref", "asr", "asr_edits",
                  "asr_folded", "asr_units", "asr_hyp")
        observations.append(dict(
            **{key: item[key] for key in fields},
            kind=item["kind"] if generated else "source",
            target_id=item["target_id"] if generated else item["id"],
        ))
    # Return only observed character alternatives. Nothing in the raw record is replaced.
    return dict(rows=observations, table_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                variants={c: table[ord(c)] for c in sorted(letters) if ord(c) in table})


def showcase(rows):
    """Include every recording of a Mandarin target with any original CER over 100%."""
    subset = [r for r in rows if r.get("asr_metric") == "CER" and r["corpus"] == "mandarin"]
    targets = {r.get("target_id", r["id"]) for r in subset if r["asr_edits"] > r["asr_units"]}
    return [r for r in subset if r.get("target_id", r["id"]) in targets]
