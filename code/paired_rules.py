"""Compare source decisions with fixed decoder outputs and paired candidate lists.

Uses the shipped utterance-level log. In the out-of-project condition each marked
recording queries the next 100-entry list in its corpus, wrapping at the end.
A candidate is a registered row, not a verified owner. The gold source row never
appears in that list, even if two project rows use the same 16-bit code.
"""
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

from app_rules import chunks, distance

ROOT = Path(__file__).resolve().parents[1]
RULES = ("original", "no_ties", "exact_first", "unique_exact")
CASE = "8455-210777-0039"
COLUMNS = ("clean_fp", "correct", "wrong", "defer", "outside_fp")


def decisions(score, bits, codes):
    """Vary one condition at a time without changing the score or the bank."""
    if score < 0.01:
        return (None,) * 4
    query = chunks(bits)
    distances = [distance(query, code) for code in codes]
    best = min(distances)
    if best >= 10:
        return (None,) * 4
    index = distances.index(best)
    unique = distances.count(best) == 1
    return (index, index if unique else None, index if best == 0 else None,
            index if best == 0 and unique else None)


def replay(corpora, seed):
    rng = random.Random(seed)
    counts = [[0] * len(COLUMNS) for _ in RULES]
    case = {}
    collisions = 0
    for corpus, records in corpora.items():
        # Retain the order of the source file (VCTK first), as in registry_eval.py.
        rows = list(records)
        if seed is not None:
            rng.shuffle(rows)
        assert len(rows) % 100 == 0 and len(rows) >= 200
        groups = [rows[k:k + 100] for k in range(0, len(rows), 100)]
        banks = [[chunks(row["watermark"]) for row in group] for group in groups]
        for g, group in enumerate(groups):
            codes = banks[g]
            outside = banks[(g + 1) % len(groups)]
            for i, x in enumerate(group):
                neg = decisions(x["clean_score"], x["clean_prediction"], codes)
                pos = decisions(x["score"], x["prediction"], codes)
                absent = decisions(x["score"], x["prediction"], outside)
                if absent[3] is not None and x["prediction"] == x["watermark"]:
                    collisions += 1
                for c, a, b, d in zip(counts, neg, pos, absent):
                    c[0] += a is not None
                    c[1 if b == i else 3 if b is None else 2] += 1
                    c[4] += d is not None
                if seed is None and x["id"] == CASE:
                    pick = neg[0]
                    target = group[pick]
                    delta = [abs(a - b) for a, b in zip(chunks(x["clean_prediction"]), codes[pick])]
                    case = dict(id=CASE, corpus=corpus, bank=g+1, candidate_row=pick+1,
                                candidate_id=target["id"], score=x["clean_score"],
                                predicted=x["clean_prediction"], candidate=target["watermark"],
                                group_deltas=delta, distance=sum(delta),
                                bits_different=(int(x["clean_prediction"], 2) ^
                                                int(target["watermark"], 2)).bit_count(),
                                rejected_by_unique_exact=neg[3] is None)
    metrics = {name:dict(zip(COLUMNS, values)) for name, values in zip(RULES, counts)}
    for m in metrics.values():
        assert m["correct"] + m["wrong"] + m["defer"] == 4600
    return metrics, case, collisions


def build(src=ROOT / "results"):
    corpora = defaultdict(list)
    seen = set()
    for line in (src / "scale_snapshot.jsonl").read_text("utf8").splitlines():
        x = json.loads(line)
        assert x["id"] not in seen and x["index"] == len(corpora[x["corpus"]])
        seen.add(x["id"])
        corpora[x["corpus"]].append(x)
    assert {k:len(v) for k, v in corpora.items()} == {"libri":2600, "vctk":2000}
    with (src / "registry/shuffles.csv").open(encoding="utf-8-sig") as f:
        reference = {int(row["seed"]):row for row in csv.DictReader(f)}
    fixed, case, collisions = replay(corpora, None)
    assert case["distance"] < 10 and case["rejected_by_unique_exact"]
    with (src / "registry/app_rules.csv").open(encoding="utf-8-sig") as f:
        baseline = list(csv.DictReader(f))
    assert fixed["original"]["clean_fp"] == sum(t["clean_decision100"] == "fp" for t in baseline)
    assert fixed["original"]["wrong"] == sum(t["marked_decision100"] == "wrong" for t in baseline)
    assert fixed["unique_exact"]["correct"] == 4368
    records = []
    for seed in range(2025, 2055):
        metrics, _, n_same = replay(corpora, seed)
        check = reference[seed]
        for k, col in zip(COLUMNS, ("exact_fp", "exact_ok", "exact_wrong", "exact_miss")):
            assert metrics["unique_exact"][k] == int(check[col])
        rec = {"seed":seed}
        for rule in RULES:
            rec.update({rule+"_"+col:metrics[rule][col] for col in COLUMNS})
        rec["outside_strict_same_code"] = n_same
        records.append(rec)
    bounds = {k:[min(r[k] for r in records),max(r[k] for r in records)]
              for k in records[0] if k != "seed"}
    wins = {k:sum(r["unique_exact_"+k] < r["original_"+k] for r in records)
            for k in ("clean_fp","wrong","outside_fp")}
    return dict(pairs=len(seen), bank_size=100, banks=46, fixed=fixed, case=case,
                fixed_outside_strict_same_code=collisions, repeats=len(records),
                lower_error_counts=wins, ranges=bounds), records


def save(dest, src=ROOT / "results"):
    summary, records = build(src)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "paired_rules.json").write_text(json.dumps(summary, indent=2)+"\n",
                                            encoding="utf8", newline="\n")
    with (dest / "paired_seeds.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(records)
    return summary


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O")
    print(json.dumps(save(ROOT / "rebuilt/registry"), indent=2))
