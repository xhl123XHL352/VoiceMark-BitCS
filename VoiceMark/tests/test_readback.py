"""Check the numerical probe independently of the installation of accelerator packages."""
from pathlib import Path
import copy
import json
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.check_readback import CONFIGS,ENDS,HOME,decision,residual_hash,fp32
from vmkit.common import read_jsonl


class TestFixedWaveforms(unittest.TestCase):
    def test_all_six_have_identical_unordered_inputs(self):
        known=None
        for name in CONFIGS:
            rows=read_jsonl(HOME/name/"results.jsonl")
            samples={(v["id"],v["role"],v["sha256"]) for v in rows}
            self.assertEqual(len(samples),99)
            self.assertEqual(len({v[0] for v in samples}),33)
            if known is not None:self.assertEqual(samples,known)
            known=samples

    def test_measured_logits_must_generate_the_stored_bits(self):
        [example]=read_jsonl(HOME/ENDS[0]/"results.jsonl")[:1]
        n=len(example["indices"])
        self.assertEqual(decision(example,n)["pred"],example["pred"])
        for field in ("pred","frame_scores","logits","residual_hash","score"):
            r=copy.deepcopy(example)
            if field=="pred":
                r["pred"]=str(1-int(r["pred"][0]))+r["pred"][1:]
            elif field=="score":
                r["score"]+=.02
            elif field=="residual_hash":
                r[field]=r[field][1:]
            else:
                r[field].pop()
            with self.subTest(field=field),self.assertRaises(ValueError):
                decision(r,n)

    def test_endpoints_match_their_repeated_observations(self):
        summary=json.loads((HOME/"summary.json").read_text(encoding="utf8"))
        focus=summary["focus"]
        for name in ENDS:
            rows=read_jsonl(HOME/name/"results.jsonl")
            [raw]=[r for r in rows if r["sha256"]==focus["sha256"]]
            z,s=[fp32(HOME/name/(k+".f32"),raw["features"][k],focus["frames"]) for k in ("encoder","semantic")]
            self.assertEqual(residual_hash(z,s),raw["residual_hash"])
            [natural]=[r for r in read_jsonl(HOME/("cross-"+name)/"results.jsonl") if r["encoder"]==r["semantic"]==name]
            for k in ("pred","score","residual_hash","frame_scores","logits"):
                self.assertEqual(natural[k],raw[k])
            self.assertEqual(decision(natural,focus["frames"]),summary["waves"][focus["sha256"]]["observed"][name])


if __name__=="__main__":
    unittest.main()
