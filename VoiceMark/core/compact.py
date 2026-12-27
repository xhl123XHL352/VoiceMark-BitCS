"""Make a portable input set and verify every file against its enrollment manifest."""
from pathlib import Path
import sys, shutil, json
from vmkit.common import digest,dump,read_jsonl,write_jsonl,validate_manifest
def main():
    mode=sys.argv[1]
    base=Path('data') if mode=='verify' else Path(sys.argv[2])
    for name,origin in [('libri32.jsonl','libri32'),('vctk/test.jsonl','vctk12'),('vctk/support.jsonl',None)]:
        path=base/name
        if mode=='make':
            records=read_jsonl(Path('data')/name)
            ref={r['id']:r for r in json.loads((Path('runs')/origin/'protocol.json').read_text(encoding='utf8'))['manifest']} if origin else {}
            for r in records:
                audio=Path(r['audio'])
                d=digest(audio)
                if origin:assert d==ref[r['id']]['audio_sha256']
                if r.get('flac_sha256'):assert d==r['flac_sha256']
                r['audio']='flac/'+audio.name
                r['audio_sha256']=d
                out=path.parent/r['audio']
                out.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(audio,out)
            write_jsonl(path,records)
        rows=read_jsonl(path)
        expected={r['id']:r['audio_sha256'] for r in rows}
        assert all(r['audio_sha256']==expected[r['id']] for r in validate_manifest(path))
        print(name,len(rows),'verified')
    assert not set(x['id'] for x in read_jsonl(base/'vctk/test.jsonl'))&set(x['id'] for x in read_jsonl(base/'vctk/support.jsonl'))
if __name__=='__main__':main()
