"""Exercise the extra attribution check using actual downloaded browser readings."""
import json,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio.review import compare
from studio.support import support
from studio.decision import LABELS
from lab.verify_support import readout

class TestReview(unittest.TestCase):
    def setUp(self):
        self.track=json.loads((ROOT/"validation/browser-cpu/receipt-embed-0.json").read_text(encoding="utf8"))["tracks"][1]
        v=self.track
        self.pred=v["prediction"]
        self.weights=[s["values"] for s in v["symbols"]]
        self.raw=dict(readings=[dict(pred=self.pred,score=v["score"])],weights=[self.weights],
                      labels=[dict(name="核对编号",bits=self.pred)])

    def test_primary_unchanged(self):
        baseline=compare({k:v for k,v in self.raw.items() if k!="weights"})
        detailed=compare(self.raw)
        result=detailed["results"][0]
        extra=result.pop("review")
        detailed.pop("review_settings")
        self.assertEqual(baseline,detailed)
        self.assertEqual(extra["ratio"],1)
        self.assertTrue(extra["retained"])

    def test_one_bit_different(self):
        alternate=str(1-int(self.pred[0]))+self.pred[1:]
        self.raw["labels"][0]["bits"]=alternate
        out=compare(self.raw)["results"][0]
        self.assertEqual(out["votes"]["adaptive"],alternate)
        self.assertFalse(out["review"]["retained"])
        self.assertAlmostEqual(out["review"]["ratio"],self.weights[0][5]/self.weights[0][4],places=10)

    def test_no_fresh_assignment(self):
        self.raw["labels"]=[dict(name=k,bits=v) for k,v in LABELS.items()]
        out=compare(self.raw)["results"][0]
        self.assertIsNone(out["votes"]["adaptive"])
        self.assertIsNone(out["review"])

    def test_ill_formed(self):
        for value in [None,{},[],[[1]*16]*4,[[0.0]*16]*4,[[False]*16]*4,self.weights[::-1]]:
            with self.assertRaises(ValueError):
                compare(dict(self.raw,weights=[value]))
        with self.assertRaises(ValueError):compare(dict(self.raw,weights=[]))
        with self.assertRaises(ValueError):compare(dict(self.raw,unexpected=True))

    def test_recorded_values(self):
        for folder in ["browser-gpu","browser-cpu"]:
            for f in (ROOT/"validation"/folder).glob("receipt-*.json"):
                for v in json.loads(f.read_text(encoding="utf8"))["tracks"]:
                    expected=v["improved"]["bits"]
                    values=[s["values"] for s in v["symbols"]]
                    actual=support(v["prediction"],expected,values)
                    votes,detail=readout(v["prediction"],tuple(LABELS.values()),2,v["score"],values)
                    self.assertEqual(actual,detail)
                    self.assertEqual(votes["radius"],expected)

if __name__=="__main__":unittest.main()
