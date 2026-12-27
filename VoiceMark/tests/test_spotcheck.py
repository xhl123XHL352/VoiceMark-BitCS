"""Use the published VoiceMark readings to catch wrong rows, rankings and modified files."""
import copy,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from client.spotcheck import selection,verify_blind,check,read,TITLES
INDEX=ROOT/"data/signals.jsonl"
CAPTURE=ROOT/"validation/spot-pair"
RANDOM=ROOT/"validation/spot-sample"

class TestSpotCheck(unittest.TestCase):
    def test_held_examples(self):
        result=check(CAPTURE,INDEX)
        a,b=result["rows"]
        self.assertEqual([a["row"],b["row"]],[16703,17444])
        self.assertEqual(a["errors_against_truth"],[2,4])
        self.assertEqual(b["read"],"1011101110100100")
        self.assertEqual(len(b["errors_against_truth"]),11)

    def test_seed_replay(self):
        r=check(RANDOM,INDEX)
        self.assertEqual([x["bucket"] for x in r["rows"]],list(TITLES))
        self.assertEqual(r["n"],len(TITLES))

    def test_wrong_input_rejected(self):
        meta=read(CAPTURE/"selection.json")
        _,items=selection(INDEX,meta["mode"],False)
        p=CAPTURE/"blind"
        t=read(p/"blind.json")["readings"][0]
        with self.assertRaisesRegex(ValueError,"WAV"):verify_blind(p/"001.wav",items[1],t)
        altered=copy.deepcopy(t)
        altered["logits"][0]=list(reversed(altered["logits"][0]))
        with self.assertRaisesRegex(ValueError,"最低位"):verify_blind(p/"001.wav",items[0],altered)
        with self.assertRaisesRegex(ValueError,"逐帧"):verify_blind(p/"001.wav",items[0],dict(t,frames=[]))

    def test_non_voicemark(self):
        with self.assertRaisesRegex(ValueError,"不属于"):selection(INDEX,{"rows":[16701]},False)

if __name__=="__main__":unittest.main()
