"""Public Space decision replay: equal inputs, with and without rejection."""
from pathlib import Path
import json,csv,ast
from collections import Counter
HERE=Path(__file__).resolve().parent
def chunks(x):
    return tuple(int(x[i:i+4],2) for i in range(0,16,4))
def distance(u,v):
    return abs(u[0]-v[0])+abs(u[1]-v[1])+abs(u[2]-v[2])+abs(u[3]-v[3])
def evaluate(folder):
    public=HERE/'assets'/'voicemark'
    src=(public/'app.py').read_text('utf8')
    assert 'if detect_prob < 1e-2:' in src and 'if min_distance < 10:' in src
    assert 'if distance < min_distance:' in src and 'hamming_distance(decoded_id, id_bin, base=16)' in src
    marks=next(ast.literal_eval(node.value) for node in ast.parse(src).body if isinstance(node,ast.Assign) and getattr(node.targets[0],'id',None)=='watermarks')
    bank10=list(map(chunks,marks.values()))
    assert len(set(bank10))==10
    rows=[json.loads(l) for l in (folder/'scale_snapshot.jsonl').read_text('utf8').splitlines()]
    assert len(rows)==4600
    results={}; all_rows=[]
    for name in ['libri','vctk']:
        subset=[r for r in rows if r['corpus']==name]
        total=Counter()
        for i,r in enumerate(subset):
            idx=i%100
            if not idx:bank=[chunks(t['watermark']) for t in subset[i:i+100]]
            v=chunks(r['clean_prediction'])
            near=min(distance(v,u)for u in bank10)
            ok=r['clean_score']>=.01
            total['neg_score']+=ok
            total['neg_public10']+=int(ok and near<10)
            total['neg_exact10']+=int(ok and near==0)
            record={'corpus':name,'id':r['id'],'bank':i//100+1,'distance_public10':near,'accepted_public10':int(ok and near<10)}
            for pos in [False,True]:
                field='' if pos else 'clean_'
                key='marked' if pos else 'clean'
                x=chunks(r[field+'prediction'])
                dd=[distance(x,u)for u in bank];best=min(dd);win=dd.index(best)
                status='reject'
                if r[field+'score']>=.01 and best<10:
                    status='fp' if not pos else ('ok' if win==idx else 'wrong')
                total[key+'_'+status]+=1
                record.update({key+'_distance100':best,key+'_decision100':status,key+'_nearest_row100':win+1})
            all_rows.append(record)
        results[name]=dict(total)
    results['all']=dict(Counter(results['libri'])+Counter(results['vctk']))
    for k in set(results['libri'])|set(results['vctk']):results['all'].setdefault(k,0)
    return results,all_rows
def save(folder,out):
    results,all_rows=evaluate(folder)
    (out/'app_rules.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n',encoding='utf8',newline='\n')
    with (out/'app_rules.csv').open('w',encoding='utf-8-sig',newline='') as fh:
        w=csv.DictWriter(fh,fieldnames=list(all_rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(all_rows)
    return results
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--data',type=Path,default=HERE.parent/'results')
    ap.add_argument('--out',type=Path,default=HERE.parent/'rebuilt/registry')
    a=ap.parse_args(); a.out.mkdir(exist_ok=True,parents=True)
    print(save(a.data,a.out))
