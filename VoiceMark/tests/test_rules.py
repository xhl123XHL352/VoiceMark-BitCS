"""Offline regression tests. No neural outputs here are experimental results."""
from pathlib import Path
import ast,math,unittest,sys,random,itertools,hashlib,json
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from studio.decision import validate_bits,LABELS,WORDS,SEPARATION,RADIUS,bits_apart,by_group,votes,evaluate,distances
from lab.verify import generated_candidates,independent_match,candidate_loss
from vmkit.common import stable_seed
from vmkit.assets import verify,locked_assets
from lab.statistics_vm import cluster_delta

def original_namespace():
    source=ROOT/"core/assets/voicemark"
    lock=locked_assets()["files"]
    def tree(name):
        p=source/name
        if not verify(p,next(v for v in lock if v["path"]==name)):raise RuntimeError("Unverified upstream function")
        return ast.parse(p.read_text(encoding="utf8"))
    app=tree("app.py")
    core=tree("infer.py")
    selected=next(n for n in app.body if isinstance(n,ast.Assign) and getattr(n.targets[0],"id",None)=="watermarks")
    distance=next(n for n in core.body if isinstance(n,ast.FunctionDef) and n.name=="hamming_distance")
    ui=next(n for n in ast.walk(app) if isinstance(n,ast.FunctionDef) and n.name=="decode_watermark")
    # Extract these three components only. Neither the original server nor its model loader starts here.
    class Boundary:
        @staticmethod
        def decode_for_ui(value):return value
    ns={"solver":Boundary}
    exec(compile(ast.Module(body=[selected,distance,ui],type_ignores=[]),"<pinned local functions>","exec"),ns)
    return ns

class TestRule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.original=original_namespace()
    def test_original_labels(self):
        self.assertEqual(list(self.original["watermarks"].items()),list(LABELS.items()))
    def test_gate_and_numeric_limits(self):
        x=WORDS[0]
        self.assertTrue(all(p is None for p in votes(math.nextafter(.01,0.),x).values()))
        self.assertEqual(votes(.01,x)["demo"],x)
        self.assertEqual(votes(.01,x)["bit2"],x)
        self.assertIsNone(votes(.49,x)["score50"])
        for s in [float("nan"),float("inf"),-.01,1.1]:
            with self.assertRaises(ValueError):votes(s,x)
    def test_validate(self):
        for bad in [None,7,b"0"*16,"0"*15,"1"*17,"0"*15+"x","1"*16+"\n","0"*4+" "+"0"*12]:
            with self.assertRaises(ValueError):validate_bits(bad)
    def test_not_a_hamming_distance(self):
        a="0111"+"0"*12;b="1000"+"0"*12
        self.assertEqual(by_group(a,b),1)
        self.assertEqual(bits_apart(a,b),4)
        self.assertEqual(self.original["hamming_distance"](a,b,base=16),1)
    def test_reference_ui(self):
        # Include boundary scores plus inputs on the distance/tie boundaries.
        cases=list(WORDS)+[format(i,"016b") for i in range(0,65536,127)]
        found={}
        for i in range(65536):
            x=f"{i:016b}"
            d,_,t,h,_,l=distances(x)
            for test,ok in [("d9",d==9),("d10",d==10),("tie",t>1 and d<10),("bits",l>1),("h3",h==3)]:
                if ok:found.setdefault(test,x)
            if len(found)==5:break
        self.assertEqual(len(found),5)
        self.assertIsNone(votes(.1,found["d10"])["demo"])
        self.assertIsNotNone(votes(.1,found["d9"])["demo"])
        self.assertIsNone(votes(.1,found["tie"])["no_ties"])
        self.assertIsNone(votes(.1,found["bits"])["nearest"])
        self.assertIsNone(votes(.1,found["h3"])["bit2"])
        for s in [0.,.009,.01,.5,1.]:
            for x in cases+list(found.values()):
                r=self.original["decode_watermark"]((s,x))
                self.assertIn(r,(*LABELS,"No matching watermark found"))
                self.assertEqual(LABELS.get(r),votes(s,x)["demo"])
                self.assertEqual(independent_match(x,s)[0],votes(s,x))
    def test_all_disjoint_balls(self):
        self.assertEqual((SEPARATION,RADIUS),(5,2))
        accepted=set()
        for w in WORDS:
            for size in range(3):
                for bitset in itertools.combinations(range(16),size):
                    x=format(int(w,2)^sum(1<<j for j in bitset),"016b")
                    self.assertNotIn(x,accepted)
                    self.assertEqual(votes(.01,x)["bit2"],w)
                    accepted.add(x)
        self.assertEqual(len(accepted),10*(1+16+120))
    def test_decoding_is_independent_of_truth(self):
        for v in WORDS:
            for truth in WORDS:
                result=evaluate(.6,v,truth)
                obj=result.pop("check")
                self.assertEqual(obj["exact"],v==truth)
                self.assertEqual(result,evaluate(.6,v))
    def test_line_numbers_from_left(self):
        x=evaluate(.6,"1110"+"0"*12,"1011"+"0"*12)
        self.assertEqual(x["check"]["errors"],[2,4])
    def test_codebank(self):
        for uid in ["4507-16021-0051","1995-1836-0000","p281_319"]:
            for width,suffix in ((10,":tm"),(16,":bank")):
                x=int(WORDS[0][:width],2)
                selected=random.Random(stable_seed(2025,uid+suffix)).sample([i for i in range(1<<width) if i!=x],99)
                self.assertEqual([x]+selected,generated_candidates(uid,WORDS[0][:width]))
                self.assertEqual(candidate_loss(uid,WORDS[0][:width],WORDS[0][:width]),0)
    def test_no_speaker_intervals_when_missing_ids(self):
        self.assertIsNone(cluster_delta([({"speaker":None},{})],"unknown","wrong"))

class TestLabels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from studio import registry
        cls.registry=registry
        cls.ten=[dict(name=k,bits=b) for k,b in LABELS.items()]
        cls.hundred=json.loads((ROOT/"samples/registry100.json").read_text(encoding="utf8"))

    def test_geometry(self):
        for labels,size,d,r,n in [(self.ten,10,5,2,1370),(self.hundred,100,5,1,1700),(self.ten[:1],1,None,3,697)]:
            config=self.registry.describe(self.registry.prepare(labels))
            self.assertEqual((config["n"],config["minimum"],config["radius"],config["strings"]),(size,d,r,n))
            close=set()
            for v in labels:
                for w in range(r+1):
                    for pos in itertools.combinations(range(16),w):
                        code=int(v["bits"],2)^sum(1<<b for b in pos)
                        self.assertNotIn(code,close)
                        close.add(code)
            self.assertEqual(len(close),n)
            self.assertLessEqual(n/65536,config["budget"])

    def test_adjacent_codes_and_threshold(self):
        regs=[dict(name="甲",bits=f"{0:016b}"),dict(name="乙",bits=f"{17:016b}")]
        obs=[dict(pred=f"{n:016b}",score=s) for n,s in [(1,.01),(0,.01),(17,.009),(4,1.)]]
        response=self.registry.inspect(regs,obs)
        self.assertEqual(response["settings"]["radius"],0)
        self.assertEqual([x["reason"] for x in response["results"]],["tie","accepted","low","far"])
        self.assertEqual([x["labels"]["adaptive"] for x in response["results"]],[None,"甲",None,None])
        self.assertEqual(response["results"][0]["labels"]["demo"],"甲")
        self.assertEqual(self.registry.inspect(regs[::-1],obs)["results"][0]["labels"]["demo"],"乙")

    def test_consistency_with_real_loopback(self):
        for name in ("cpu","cuda"):
            for path in ("blind","clean","write"):
                receipt=json.loads((ROOT/f"validation/loopback-{name}/{path}.json").read_text(encoding="utf8"))
                tracks=receipt["tracks"]
                readings=[dict(pred=v["prediction"],score=v["score"]) for v in tracks]
                tested=self.registry.inspect(self.ten,readings)["results"]
                self.assertEqual(len(tested),len(tracks))
                for old,new in zip(tracks,tested):
                    for key,rule in [("demo","demo"),("improved","adaptive")]:
                        self.assertEqual(old[key]["bits"],new["votes"][rule])
                        self.assertEqual(old[key]["name"],new["labels"][rule])
                    self.assertEqual(old["improved"]["distance"],new["bit_distance"])
                    self.assertEqual(old["improved"]["ties"],new["bit_ties"])

    def test_invalid_registry(self):
        a=self.ten[0]
        for labels in [None,[],[1],[a,a],self.hundred+[a],
                       [{**a,"extra":4}],[{**a,"name":" X"}],[{**a,"name":"a\nb"}],
                       [{**a,"name":"x"*41}],[{**a,"bits":"0"*17}],
                       [a,{**a,"name":"B"}],[a,{**self.ten[1],"name":a["name"].upper()}]]:
            with self.assertRaises(ValueError):self.registry.prepare(labels)
        item=dict(pred=WORDS[0],score=.1)
        for readings in [None,[],[item]*7,[{**item,"truth":WORDS[1]}],[{**item,"pred":0}],[a],
                         *[[{**item,"score":s}] for s in ("0.0",True,None,1.5,-1,float("inf"),float("nan"))]]:
            with self.assertRaises(ValueError):self.registry.inspect(self.ten,readings)

class TestTensorOrder(unittest.TestCase):
    def test_roundtrip(self):
        try:
            import torch
            from studio.replica import class_ids,unpack
        except ModuleNotFoundError as e:self.skipTest(str(e))
        self.assertEqual(class_ids(f"{0x845c:016b}"),[1,2,10,3])
        nums=torch.arange(65536)
        combos=(nums[:,None]>>torch.tensor([12,8,4,0]))&15
        out=unpack(combos)
        recovered=(out.reshape(-1,4,4)*torch.tensor([1,2,4,8])).sum(-1)
        self.assertTrue(torch.equal(combos,recovered))
        for code in WORDS:
            self.assertEqual("".join(str(b) for b in unpack(torch.tensor([class_ids(code)]))[0].tolist()),code)
if __name__=="__main__":
    unittest.main(verbosity=2)
