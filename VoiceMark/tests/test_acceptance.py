"""Reject mismatched, altered, or truth-assisted checks. Only mutate temporary copies."""
import json,shutil,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from client.acceptance import digest,inspect,read

def modify(p,d):
    p.write_text(json.dumps(d,ensure_ascii=False),encoding="utf8")

class TestAcceptance(unittest.TestCase):
    def setUp(self):
        self.clean=ROOT/"validation/one-click-cpu"
        self.zh=ROOT/"validation/one-click-zh"
        self.audio=ROOT/"tests/fixtures/fresh-zh.wav"

    def local_copy(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return shutil.copytree(self.clean,Path(tmp.name)/"copy")

    def test_original(self):
        en=inspect(self.clean)
        zh=inspect(self.zh,self.audio)
        self.assertEqual(en["correct"],16)
        self.assertIsNone(en["second_label"])
        self.assertEqual(zh["second_label"],"VoiceMark")
        self.assertEqual((zh["same"],zh["correct"]),(True,16))
        with self.assertRaises(ValueError):inspect(self.clean,self.audio)

    def test_truth_injected(self):
        tmp=self.local_copy()
        p=tmp/"acceptance.json"
        d=read(p)
        d["detect"]+=["--bits",read(tmp/"http/write.json")["payload"]]
        modify(p,d)
        with self.assertRaisesRegex(ValueError,"参数"):inspect(tmp)

    def test_wrong_wav(self):
        tmp=self.local_copy()
        shutil.copyfile(tmp/"http/write-source.wav",tmp/"recheck/tested.wav")
        with self.assertRaisesRegex(ValueError,"WAV"):inspect(tmp)

    def test_modified_frame_even_if_digest_updated(self):
        tmp=self.local_copy()
        p=tmp/"acceptance.json"
        r=tmp/"recheck/receipt.json"
        value=read(r)
        track=value["tracks"][0]
        track["frame_scores"]=list(reversed(track["frame_scores"]))[:1]+[0.]
        modify(r,value)
        modify(p,dict(read(p),receipt=digest(r)))
        with self.assertRaisesRegex(ValueError,"帧分数"):inspect(tmp)

if __name__=="__main__":unittest.main()
