"""A separate text sensitivity run: same reference WAV, payload, target words and seed."""
from pathlib import Path
from vmkit.common import dump,digest,read_jsonl,write_jsonl
import shutil,json,argparse,re
def read(p):return json.loads(p.read_text(encoding='utf8'))
def norm(t):
    s=t.strip().lower()
    return s[:1].upper()+s[1:]+('.' if s[-1] not in '.?!' else '')
def main():
    arg=argparse.ArgumentParser()
    arg.add_argument('--runs',type=Path,default=Path('runs'))
    runs=arg.parse_args().runs
    b=runs/'libri32'
    out=runs/'sentences'/'libri32'
    m=read(b/'protocol.json')
    done=read(b/'completion.json')
    assert done['protocol_sha256']==digest(b/'protocol.json') and done['results_sha256']==digest(b/'results.jsonl')
    m['manifest']=m['manifest'][:8]
    ids=set()
    for x in m['manifest']:
        ids.add(x['id'])
        for k in ('ref_text','target_text'):
            old=x[k]
            x[k]=norm(old)
            assert re.findall('[A-Z]+',old.upper())==re.findall('[A-Z]+',x[k].upper())
    assert len(ids)==8
    m.update(source=done,text_policy='sentence case and terminal period, both reference and target',adapter=digest(__file__))
    if (out/'protocol.json').exists():assert read(out/'protocol.json')==m
    else:dump(out/'protocol.json',m)
    rows=[r for r in read_jsonl(b/'results.jsonl') if r['id'] in ids]
    def copy(p):
        (out/p).parent.mkdir(exist_ok=True,parents=True)
        if not (out/p).exists():shutil.copyfile(b/p,out/p)
        assert digest(b/p)==digest(out/p)
    for r in rows:
        assert digest(b/r['audio'])==r['audio_sha256']
        copy(r['audio'])
    for uid in ids:copy('candidates/'+uid+'.json')
    write_jsonl(out/'results.jsonl',rows)
    dump(out/'completion.json',dict(complete=True,samples=len(ids),rows=len(rows),protocol_sha256=digest(out/'protocol.json'),results_sha256=digest(out/'results.jsonl')))
if __name__=='__main__':main()
