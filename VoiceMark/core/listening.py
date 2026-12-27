"""Offline SMOS material, 40 pairs per listener. No simulated scores."""
from pathlib import Path
import json,random,base64,sys,hashlib,argparse,csv,statistics,math
from vmkit.common import dump,digest,read_jsonl
def read(f):return json.loads(f.read_text(encoding='utf8'))
def make(runs,out):
    out.mkdir(exist_ok=True,parents=True)
    keys=[];material=[];plan=[]
    methods=['AudioSeal','VoiceMark','SpeechTokenizer','EnCodec']
    for source,count in [('libri32',8),('vctk12',2)]:
        base=runs/source
        ctrl=runs/('quality_'+source)
        assert read(base/'completion.json')['results_sha256']==digest(base/'results.jsonl')
        assert read(ctrl/'complete.json')['sha256']==digest(ctrl/'measurements.jsonl')
        records={(r['id'],r['condition']):r for r in read_jsonl(base/'results.jsonl')}
        records2={(r['id'],r['method'],r['condition']):r for r in read_jsonl(ctrl/'measurements.jsonl')}
        ids=[r['id'] for r in read(base/'protocol.json')['manifest']]
        random.Random(2025).shuffle(ids)
        for uid in ids[:count]:
            def get(c):
                r=records[uid,c]
                assert digest(base/r['audio'])==r['audio_sha256']
                return base/r['audio']
            def get2(m,c):
                r=records2[uid,m,c]
                assert digest(ctrl/r['file'])==r['sha256']
                return ctrl/r['file']
            ref=get('original')
            files=[get2('AudioSeal','identity'),get('wm_identity'),get('codec_reconstruction'),get2('Original','encodec')]
            for name,p in zip(methods,files):
                key=hashlib.sha256((digest(ref)+digest(p)).encode()).hexdigest()[:18]
                keys.append(dict(key=key,id=uid,corpus=source,method=name,ref=digest(ref),wav=digest(p)))
                material.append([key,base64.b64encode(ref.read_bytes()).decode(),base64.b64encode(p.read_bytes()).decode()])
    assert len({r['key'] for r in keys})==40
    for i in range(1,16):
        order=list(range(40))
        random.Random(2679+i).shuffle(order)
        plan.append(order)
    tagged=list(zip(material,keys))
    random.Random(333).shuffle(tagged)
    material,keys=zip(*tagged)
    code=hashlib.sha256(json.dumps([keys,plan]).encode()).hexdigest()[:16]
    dump(out/'key.json',dict(code=code,stimuli=keys,order=plan))
    tpl=Path(__file__).with_name('listening.html').read_text(encoding='utf8')
    page=tpl.replace('/*MATERIAL*/',json.dumps([code,material,plan],separators=(',',':')))
    (out/'SMOS.html').write_text(page,encoding='utf8')
    print(code,len(keys),'pairs. 0 ratings collected by generator.')
def aggregate(out,responses):
    key=read(out/'key.json')
    refs={r['key']:r for r in key['stimuli']}
    data={}
    for f in sorted(responses.glob('SMOS-*.json')):
        file=read(f)
        assert key['code']==file['code']
        i=file['session']
        assert type(i)==int and 1<=i<=15 and i not in data
        ratings=file['ratings']
        assert set(ratings)==set(refs) and all(type(r)==int and 1<=r<=5 for r in ratings.values())
        data[i]=ratings
    if len(data)!=15:raise ValueError('Need 15 distinct completed sessions; found '+str(len(data)))
    values={}
    for method in sorted({r['method'] for r in refs.values()}):
        avgs=[statistics.mean(v[k] for k in v if refs[k]['method']==method) for v in data.values()]
        m=statistics.mean(avgs)
        half=statistics.stdev(avgs)/math.sqrt(15)*2.144787
        values[method]=dict(smos=m,listener_t95=[m-half,m+half],listeners=15,items_per_listener=10)
    dump(out/'ratings_summary.json',values)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=['make','collect'])
    ap.add_argument('--runs',type=Path,default=Path('runs'))
    ap.add_argument('--out',type=Path,default=Path('listening'))
    ap.add_argument('--responses',type=Path,default=Path('responses'))
    a=ap.parse_args()
    if a.action=='make':make(a.runs,a.out)
    else:aggregate(a.out,a.responses)
