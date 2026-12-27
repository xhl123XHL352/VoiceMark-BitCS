"""Bind search results to actual main observations, rather than labels or filenames."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from studio.catalog import Catalog
from studio.provenance import lookup


class TestFileLookup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat=Catalog()

    def test_assigned_values(self):
        from collections import Counter,defaultdict
        src=self.cat.assignments()
        self.assertEqual(len(src),4600)
        for field in ("id","row","clean_row","source_sha256","clean_sha256","sha256"):
            self.assertEqual(len({r[field] for r in src}),len(src),field)
        groups=defaultdict(list)
        for row in src:
            groups[row["truth"]].append(row)
            clean=self.cat.rows[row["clean_row"]-1]
            self.assertEqual((clean["id"],clean["kind"],clean["sha256"]),(row["id"],"clean",row["clean_sha256"]))
        self.assertEqual(len(groups),self.cat.summary["direct"]["all"]["unique_ids"])
        self.assertEqual(Counter(map(len,groups.values())),{1:4299,2:146,3:3})
        self.assertEqual(sum(len({(v["corpus"],v["speaker"]) for v in sample})>1 for sample in groups.values()),148)
        for sample in groups.values():
            if len(sample)<3:continue
            for v in sample:
                for key in ("sha256","clean_sha256"):
                    p=self.cat.compact[v[key]]
                    self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),v[key])

    def test_truth_only_is_distinct_from_any_match(self):
        def rows(query):return [r["row"] for r in self.cat.search({"bucket":"direct","q":query})]
        self.assertEqual(rows("wm=1100101000110011"),[1398,4080,5140])
        self.assertIn(76,rows("1011011010000110"))
        self.assertEqual(rows("wm=1011011010000110"),[5148])
        self.assertFalse(rows("wm="))
        self.assertFalse(rows("wm=10"))

    def test_conflicting_readings(self):
        data=(ROOT/"samples/libri.wav").read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        result=lookup(self.cat,digest.upper())
        self.assertEqual(result["sha256"],digest)
        self.assertEqual(result["verified_bytes"],len(data))
        self.assertIn("libri",result["samples"])
        a,b=result["observations"]
        self.assertEqual([a["row"],b["row"]],[3753,16704])
        self.assertEqual([a["detector"],b["detector"]],["VoiceMark","VoiceMark"])
        self.assertTrue(max(a["score"],b["score"])<.01)
        self.assertEqual([k for k,(x,y) in enumerate(zip(a["pred"],b["pred"]),1) if x!=y],[13,14,16])
        self.assertTrue(result["extra"] and result["links"])
        for link in result["links"]:
            self.assertEqual(self.cat.rows[link["row"]-1][link["field"]],digest)

    def test_metadata_is_not_audio(self):
        r=self.cat.rows[0]
        isolated=SimpleNamespace(rows=[r],examples=[],auxiliary={},listen=lambda _:None)
        result=lookup(isolated,r["sha256"])
        self.assertTrue(result["found"])
        self.assertIsNone(result["verified_bytes"])
        source=lookup(isolated,r["source_sha256"])
        self.assertTrue(source["found"])
        self.assertFalse(source["observations"])
        self.assertEqual([v["field"] for v in source["links"]],["source_sha256"])

    def test_no_partial_match(self):
        data=(ROOT/"samples/libri.wav").read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        self.assertFalse(lookup(self.cat,hashlib.sha256(data[:-1]).hexdigest())["found"])
        for value in [digest[:32],digest+" ",digest+"0","?",digest[:-1]+"X"]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                lookup(self.cat,value)

    def test_index_covers_every_registered_audio_hash(self):
        primary={v["sha256"] for v in self.cat.rows}
        upper={v["upper_wave"] for v in self.cat.rows if "upper_wave" in v}
        examples={v["sha256"] for v in self.cat.examples}
        files={h for h,group in self.cat.auxiliary.items() if any(v["file"] is not None for v in group)}
        self.assertEqual(set(self.cat.by_hash),primary|upper|examples|files)
        if self.cat.summary["complete"]:
            self.assertEqual(sum(len(v)for v in self.cat.reference.values()),812)


if __name__=="__main__":
    unittest.main()
