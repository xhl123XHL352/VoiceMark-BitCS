"""Ship the independent sample, not any model. Only FLAC and immutable manifests."""
from vmkit.common import digest
import sys,json,zipfile
from pathlib import Path
def main():
    root=Path('scale/data')
    dest=Path(sys.argv[1])
    raw=[root/f for f in ['libri.jsonl','vctk.jsonl','manifest.json']]
    info=json.loads(raw[-1].read_text())
    for key in ['libri','vctk']:
        assert info[key]['sha256']==digest(root/(key+'.jsonl'))
        rows=[json.loads(s) for s in (root/(key+'.jsonl')).read_text(encoding='utf8').splitlines()]
        assert len(rows)==info[key]['samples']
        for r in rows:
            file=root/r['audio']
            assert digest(file)==r['audio_sha256']
            raw.append(file)
    assert len(raw)==4603 and len(set(raw))==len(raw)
    tmp=dest.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_STORED) as z:
        z.write('SCALE.md','VoiceMark/SCALE.md')
        for p in raw:z.write(p,'VoiceMark/'+p.as_posix())
    with zipfile.ZipFile(tmp) as z:assert z.testzip() is None
    tmp.replace(dest)
    print(dest,dest.stat().st_size,digest(dest),flush=True)
if __name__=='__main__':main()
