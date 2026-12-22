"""Replay the registration test from paired predictions. Standard library only."""
import csv, json, random, statistics, argparse
from pathlib import Path
from collections import Counter,defaultdict
BASE=Path(__file__).resolve().parent.parent/'results'
RULES=('score01','score50','exact','one')
def decide(score, pred, codes, radius=0, threshold=.01):
    """Return index only when a single nearest entry passes both tests."""
    if score is not None and score<threshold:
        return None
    v=int(pred,2)
    dist=[(v^int(z,2)).bit_count() for z in codes]
    best=min(dist)
    if best<=radius and dist.count(best)==1:
        return dist.index(best)
    return None

def classify(row,words,ix):
    a={}
    for src,col in [('neg','clean_'),('pos','')]:
        s=row[col+'score']
        pred=row[col+'prediction']
        num=int(pred,2)
        d=[(num^w).bit_count() for w in words]
        low=min(d)
        win=d.index(low) if d.count(low)==1 else -1
        # A score gate alone indicates presence and cannot assign a source.
        for name,keep in zip(RULES,[s>=.01,s>=.5,s>=.01 and low==0 and win>=0,s>=.01 and low<=1 and win>=0]):
            val='reject'
            if keep:
                if src=='neg':val='false_accept'
                elif name.startswith('score'):val='pass'
                else:val='correct' if win==ix else 'wrong'
            a[name+'_'+src]=val
        a[src+'_min_distance']=low
        a[src+'_ties']=d.count(low)
        a[src+'_winner']=win
    return a

def run(data,seed=None,store=False):
    total={k:dict(ok=0,wrong=0,miss=0,fp=0) for k in RULES}
    lines=[];cases=Counter();people=set()
    rng=random.Random(seed)
    for key,rows in data.items():
        rows=list(rows)
        if seed is not None:rng.shuffle(rows)
        assert len(rows)%100==0
        for start in range(0,len(rows),100):
            group=rows[start:start+100]
            bank=[int(x['watermark'],2) for x in group]
            for i,x in enumerate(group):
                v=classify(x,bank,i)
                for rule,m in total.items():
                    m['fp']+=int(v[rule+'_neg']=='false_accept')
                    m[{'correct':'ok','wrong':'wrong','reject':'miss','pass':'ok'}[v[rule+'_pos']]]+=1
                if x['clean_score']>=.01:people.add((key,x['speaker']))
                if v['exact_pos']=='reject':
                    cases['bit_errors' if x['bit_errors'] else 'collision']+=1
                if x['score']<.5 and not x['bit_errors']:cases['low_exact']+=1
                if store:
                    for pref in ('neg','pos'):
                        j=v.pop(pref+'_winner')
                        v[pref+'_nearest_id']=group[j]['id'] if j>=0 else ''
                    lines.append(dict(corpus=key,bank=start//100+1,position=i,id=x['id'],speaker=x['speaker'],
                         bits=x['watermark'],clean_prediction=x['clean_prediction'],clean_score=x['clean_score'],
                         prediction=x['prediction'],score=x['score'],**v))
    return dict(metrics=total,diagnostics=dict(cases),fp_speakers=len(people)),lines

def make(input_path=BASE, repeats=30):
    data=defaultdict(list)
    for line in (input_path/'scale_snapshot.jsonl').read_text('utf8').splitlines():
        a=json.loads(line);data[a['corpus']].append(a)
    assert {k:len(v) for k,v in data.items()}=={'vctk':2000,'libri':2600}
    assert all([a['index'] for a in rows]==list(range(len(rows))) for rows in data.values())
    main,lines=run(data,store=True)
    by={k:run({k:v})[0] for k,v in data.items()}
    trials=[]
    for seed in range(2025,2025+repeats):
        r,_=run(data,seed)
        trials.append(dict(seed=seed,**{n+'_'+metric:r['metrics'][n][metric] for n in ('exact','one') for metric in ('fp','ok','wrong','miss')}))
    summary={k:[min(t[k] for t in trials),statistics.median(t[k] for t in trials),max(t[k] for t in trials)] for k in trials[0] if k!='seed'}
    by_id={r['id']:r for r in lines}
    case=by_id['8455-210777-0039']
    low=min((t for t in lines if t['exact_pos']=='correct'),key=lambda t:t['score'])
    raw=list(csv.DictReader((input_path/'predictions.csv').open(encoding='utf-8-sig')))
    take=[r for r in raw if r['run']=='libri32' and r['condition']=='wm_identity'][:8]
    ids=[r['id'] for r in take]
    marks=[r['watermark'] for r in take]
    assert len(set(marks))==len(set(ids))==8
    # A different 8-entry bank for the small clone robustness check.
    cc=[];clone={}
    for engine in ('f5_8','cosy8','mask8','sentences/cosy8'):
        sample=[x for x in raw if x['run']==engine]
        assert len(sample)==16 and set(x['id'] for x in sample)==set(ids)
        for r in sample:
            pos=r['positive']=='True'
            j=decide(float(r['score']),r['prediction'],marks)
            assert not pos or r['watermark']==marks[ids.index(r['id'])]
            status=('reject' if j is None else ('false_accept' if not pos else 'correct' if ids[j]==r['id'] else 'wrong'))
            cc.append(dict(engine=engine,id=r['id'],positive=pos,score=r['score'],prediction=r['prediction'],accepted_id=ids[j] if j is not None else '',decision=status))
        a=cc[-16:]
        clone[engine]=dict(correct=sum(v['decision']=='correct' for v in a),wrong=sum(v['decision']=='wrong' for v in a),
                           fp=sum(v['decision']=='false_accept' for v in a),pass01=sum(float(v['score'])>=.01 and v['positive'] for v in a),
                           pass01clean=sum(float(v['score'])>=.01 and not v['positive'] for v in a))
    return dict(primary=main,corpora=by,case_high=case,case_low=low,replicates=repeats,shuffle_min_median_max=summary,clones=clone),lines,trials,cc

def emit(dest,input_path=BASE):
    dest.mkdir(exist_ok=True,parents=True)
    result,rows,trials,cc=make(input_path)
    (dest/'summary.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf8',newline='\n')
    for name,lines in [('pairs',rows),('shuffles',trials),('clones',cc)]:
        with (dest/(name+'.csv')).open('w',newline='',encoding='utf-8-sig') as f:
            w=csv.DictWriter(f,fieldnames=list(lines[0]),lineterminator='\n');w.writeheader();w.writerows(lines)
    return result
if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--out',type=Path,default=BASE.parent/'rebuilt'/'registry')
    arg.add_argument('--data',type=Path,default=BASE)
    ns=arg.parse_args()
    print(json.dumps(emit(ns.out,ns.data),indent=2))
