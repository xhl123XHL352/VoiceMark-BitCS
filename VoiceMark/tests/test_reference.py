"""Cross-check real retained prompts and reject changes in temporary copies only."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from lab.reference_alignment import prefix
from lab.verify_reference import independent_boundary,verify_reference,DETAIL

DATA=ROOT/"data"
FIELDS=("ref_text","original_words","kept_words","heard_words","full_cost","prefix_cost")


class TestBoundary(unittest.TestCase):
    def test_rule_on_retained_recordings(self):
        # Optional when using the smaller offline kit. The JSONL test below always runs.
        table=ROOT/"records/reference/align/results.jsonl"
        if not table.is_file():
            self.skipTest("Full recording kit required for raw retained clips")
        refs={}
        with (DATA/"signals.jsonl").open(encoding="utf8") as src:
            for v in map(json.loads,src):
                if v["bucket"]=="expanded" and v["family"]=="f5pair":
                    refs[v["id"],v["kind"]]=v["ref_text"]
        with table.open(encoding="utf8") as f:
            raw=list(map(json.loads,f))
        self.assertEqual(len(raw),812)
        for r in raw:
            original=refs[r["id"],r["kind"]]
            value=independent_boundary(original,r["transcript"],r["cropped"])
            self.assertEqual(value,tuple(r[k] for k in FIELDS))
            result=prefix(original,r["transcript"],r["cropped"])
            self.assertEqual(tuple(result[k] for k in FIELDS),value)

    def test_ties_and_fallback(self):
        # Use original text only. Even if the recognized text drops a word,
        # the intervention must never substitute that spelling into the prompt.
        with (DATA/"signals.jsonl").open(encoding="utf8") as source:
            sentence=next(r["ref_text"] for r in map(json.loads,source)
                          if r["bucket"]=="expanded" and r["family"]=="f5pair" and r["clipped_prompt"])
        self.assertEqual(prefix(sentence,"",True)["ref_text"],sentence)
        self.assertEqual(prefix(sentence,sentence.split()[0],False)["ref_text"],sentence)
        words=sentence.split()
        a,b=words[0],words[1]
        self.assertNotEqual(a.upper(),b.upper())
        # A transcript containing only word 2 costs one edit for both 1 and 2.
        self.assertEqual(prefix(sentence,b,True)["kept_words"],2)
        self.assertEqual(independent_boundary(sentence,b,True)[2],2)


class TestReference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta=json.loads((DATA/"summary.json").read_text(encoding="utf8"))
        with (DATA/"signals.jsonl").open(encoding="utf8") as f:
            cls.rows=list(map(json.loads,f))
        with (DATA/DETAIL).open(encoding="utf8") as f:
            cls.head=json.loads(next(f))
            cls.remainder=f.read()

    def test_counts_and_intervals(self):
        verify_reference(self.meta,self.rows,DATA,False)

    def test_rows_are_bound_to_original_recordings(self):
        first=self.head
        patches={"kept_words":first["kept_words"]+1,"base_sha256":first["prompt_sha256"],
            "target":first["target"]+" ","prompt_row":first["row"],"aligned_edits":first["aligned_edits"]+1,
            "aligned_alt_edits":first["aligned_alt_edits"]+1,"base_above":not first["base_above"],
            "aligned_file":first["prepared_file"],"seed":first["seed"]+1,
            "ref_text":first["ref_text"]+" ","prefix_cost":first["prefix_cost"]+1}
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            for field,value in patches.items():
                changed=dict(first,**{field:value})
                (dest/DETAIL).write_text(json.dumps(changed)+"\n"+self.remainder,encoding="utf8")
                with self.subTest(field=field),self.assertRaises(ValueError):
                    verify_reference(self.meta,self.rows,dest,False)

    def test_reject_missing_and_changed_summary(self):
        for field in ("observations","pairs","plan","interval"):
            m=copy.deepcopy(self.meta)
            v=m["reference"]
            if field=="plan":
                v["evidence"]["plan_sha256"]=self.head["prompt_sha256"]
            elif field=="interval":
                v["bands"][0]["low"]+=1
            else:
                v[field]-=1
            with self.subTest(field=field),self.assertRaises(ValueError):
                verify_reference(m,self.rows,DATA,False)
        missing=dict(self.meta,complete=True)
        del missing["reference"]
        with self.assertRaises(ValueError):
            verify_reference(missing,self.rows,DATA,False)


if __name__=="__main__":
    unittest.main()
