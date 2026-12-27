"""Negative checks on temporary copies of measured English transcripts and paired exports."""
import copy,csv,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from lab.verify_second import verify_second
from lab.verify import check_format_pairs
from studio.catalog import Catalog
DATA=ROOT/"data"

class TestEnglishComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (DATA/"signals.jsonl").open(encoding="utf8") as lines:
            cls.rows=[v for v in map(json.loads,lines) if v["bucket"]=="suite" and "alt_asr" in v]
        source=json.loads((DATA/"summary.json").read_text(encoding="utf8"))["second_asr"]
        cls.summary={"complete":False,"second_asr":dict(source,arms={"suite":source["arms"]["suite"]},
            observations=len(cls.rows),groups=[r for r in source["groups"] if r["arm"]=="suite"])}
        cache=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cache.cleanup)
        cls.folder=Path(cache.name)
        for name in ["second-transcripts.csv","second-asr.csv"]:
            with (DATA/name).open(encoding="utf-8-sig",newline="") as src,(cls.folder/name).open("w",encoding="utf-8-sig",newline="") as dst:
                reader=csv.DictReader(src)
                w=csv.DictWriter(dst,fieldnames=reader.fieldnames)
                w.writeheader()
                w.writerows(row for row in reader if row["arm"]=="suite")

    def test_unchanged(self):
        self.assertEqual(len(self.rows),80)
        verify_second(self.summary,self.rows,self.folder,False)

    def test_modified_row_is_rejected(self):
        first=self.rows[0]
        changed={"alt_same":not first["alt_same"],"alt_edits":first["alt_edits"]+1,
                 "alt_asr":first["alt_asr"]+" ","asr":first["asr"]+" ",
                 "sha256":next(r["sha256"] for r in self.rows if r["sha256"]!=first["sha256"]),
                 "alt_item":self.rows[1]["alt_item"],"alt_duration":first["alt_duration"]+1}
        for key,value in changed.items():
            copy_of_rows=[dict(first,**{key:value}),*self.rows[1:]]
            with self.subTest(field=key),self.assertRaises(ValueError):
                verify_second(self.summary,copy_of_rows,self.folder,False)

    def test_modified_summary_is_rejected(self):
        for k in ["main_edits","second_edits","same","main_exact","second_above","example"]:
            summary=copy.deepcopy(self.summary)
            summary["second_asr"]["groups"][0][k]+=1
            with self.subTest(field=k),self.assertRaises(ValueError):
                verify_second(summary,self.rows,self.folder,False)

    def test_disagreement_filter(self):
        rows=Catalog.search(SimpleNamespace(rows=self.rows),{"show":"asr_disagree"})
        n=sum(t["n"]-t["same"] for t in self.summary["second_asr"]["groups"])
        self.assertEqual(len(rows),n)
        self.assertTrue(0<n<len(self.rows))
        self.assertTrue(all(v["alt_same"] is False for v in rows))
        self.assertEqual(Catalog.search(SimpleNamespace(rows=self.rows),{"show":"upper_disagree"}),[])

class TestPairExport(unittest.TestCase):
    def test_both_passes_are_exported(self):
        meta=json.loads((DATA/"summary.json").read_text(encoding="utf8"))
        with (DATA/"signals.jsonl").open(encoding="utf8") as f:
            rows=[v for v in map(json.loads,f) if "upper_wave" in v]
        self.assertEqual(len(rows),2190)
        check_format_pairs(meta,rows,DATA,False)
        with tempfile.TemporaryDirectory() as temp:
            target=Path(temp)/"f5-text-pairs.csv"
            with (DATA/target.name).open(encoding="utf-8-sig",newline="") as src,target.open("w",encoding="utf-8-sig",newline="") as dst:
                reader=csv.DictReader(src)
                expected={p+"alt_"+k for p in ("upper_","") for k in ("asr","edits","words","same","duration","item")}
                self.assertTrue(expected<=set(reader.fieldnames))
                keep=[k for k in reader.fieldnames if k!="upper_alt_asr"]
                writer=csv.DictWriter(dst,fieldnames=keep,extrasaction="ignore")
                writer.writeheader()
                writer.writerows(reader)
            with self.assertRaises(ValueError):
                check_format_pairs(meta,rows,Path(temp),False)

if __name__=="__main__":unittest.main()
