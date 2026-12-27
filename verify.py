"""Verify the submitted inference and evaluation results with Python 3.10+ only."""
import base64, csv, json, sys, hashlib, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CODE = ROOT / 'code'
RESULTS = ROOT / 'results'
RUNS = RESULTS / 'runs'
sys.path.insert(0, str(CODE))
from scale_report import validate, stats, read, read_jsonl, digest
from vmkit.assets import verify

def run_course_script(name, *args):
    # The isolated portable Python supplied with the workbench uses its own ._pth.
    loader = ("import sys,runpy;from pathlib import Path;"
              "sys.path.insert(0,str(Path.cwd()));sys.argv=sys.argv[1:];"
              "runpy.run_path(sys.argv[0],run_name='__main__')")
    subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', loader, name, *args],
                   cwd=CODE, check=True)


def verify_files():
    for line in (ROOT/'SHA256SUMS').read_text(encoding='utf8').splitlines():
        sha, name = line.split('  ', 1)
        path = (ROOT/name).resolve()
        assert path.is_relative_to(ROOT) and digest(path) == sha, name
    model = CODE/'assets/voicemark'
    for item in read(CODE/'configs/assets.lock.json')['voicemark']['files']:
        if not item['path'].endswith(('.pt', '.pth')):
            assert verify(model/item['path'],item), item['path']
    run_course_script('compact.py', 'verify')

def verify_scale():
    report = read(RESULTS/'summary.json')
    assert report == read(RUNS/'summary.json')
    for path in ('scale_snapshot.csv','scale_snapshot.jsonl','scale_snapshot.json','gpu_check.json',
                 'clone_audit.json','official_check.json','figure3.json','sentences/clone_audit.json'):
        assert digest(RESULTS/path)==digest(RUNS/path), path
    samples = read_jsonl(RESULTS/'scale_snapshot.jsonl')
    assert len(samples)==len(set(x['id'] for x in samples))==4600
    meta = RESULTS/'scale/data'
    summary = read(meta/'manifest.json')
    for corpus,total in [('vctk',2000),('libri',2600)]:
        f=meta/(corpus+'.jsonl')
        assert digest(f)==summary[corpus]['sha256']
        original=read_jsonl(f)
        observations=[row for row in samples if row['corpus']==corpus]
        assert len(original)==len(observations)==total
        for i,(x,y) in enumerate(zip(original,observations)):
            validate(x,y,i)
        assert stats(observations,total)==report['scale'][corpus]
    with (RESULTS/'scale_snapshot.csv').open(encoding='utf-8-sig',newline='') as f:
        for a,b in zip(csv.DictReader(f),samples,strict=True):
            assert set(a)==set(b) and all(a[k]==str(v) for k,v in b.items()),b['id']
    s=stats(samples,4600)
    assert s==report['scale']['overall']
    print(f"Direct: {s['correct']:,}/{16*s['n']:,} bits ({s['bit_acc']:.2%}), "
          f"{s['exact']:,}/{s['n']:,} exact ({s['exact']/s['n']:.2%}), expected FAR {s['far_expected']:.2%}.")
    print(f"Clean utterances scoring at least 0.01: {s['clean_001']}/{s['n']}.")
    return report

def verify_demo(path,report):
    text=path.read_text(encoding='utf8')
    template=(CODE/'showcase.html').read_text(encoding='utf8')
    before,after=template.split('/*__PAYLOAD__*/')
    assert text.startswith(before) and text.endswith(after)
    panel=text.split("const modal=$('plusBox'), R=",1)[1].split(', methods=',1)[0]
    assert json.loads(panel)==read(RESULTS/'registry/summary.json')
    assert json.loads(text.split('const publicRules=',1)[1].split(';',1)[0])==read(RESULTS/'registry/app_rules.json')
    d=json.loads(text[len(before):-len(after)])
    for k in ('base','scale','clone','extra','textchecks','table','qa','audits'):
        assert d[k]==report[k], k
    tracks=[track for pair in d['pairs']for track in pair['tracks']]
    tracks.extend(x for group in d['alternate'].values()for pair in group for x in pair)
    first=d['pairs'][0]['id']
    q=read(RUNS/'quality_all.json')['rows']
    for label,audio in d['listen'].items():
        expected=next(x['output_sha256'] for x in q if x['method']==label and x['id']==first)
        tracks.append(dict(sha256=expected,wav=audio))
    with (RESULTS/'predictions.csv').open(encoding='utf-8-sig',newline='') as f:
        hashes={x['sha256']for x in csv.DictReader(f)}
    for t in tracks:
        wav=base64.b64decode(t['wav'],validate=True)
        assert wav[:4]==b'RIFF' and wav[8:12]==b'WAVE'
        assert hashlib.sha256(wav).hexdigest()==t['sha256'] and t['sha256'] in hashes
    print('Demo verified:',len(tracks),'embedded tracks and matching result tables.')

def main():
    if not __debug__:raise SystemExit('Run without -O')
    if len(sys.argv)>2:raise SystemExit('Usage: python -B verify.py [path/to/02_VoiceMark_Demo.html]')
    import tempfile
    from registry_eval import emit
    from app_rules import save
    from paired_rules import save as check_paired
    verify_files()
    with tempfile.TemporaryDirectory() as temp:
        x=emit(Path(temp),RESULTS)
        v=save(RESULTS,Path(temp))
        paired=check_paired(Path(temp),RESULTS)
        assert paired["lower_error_counts"]=={"clean_fp":30,"wrong":30,"outside_fp":30}
        assert paired["fixed_outside_strict_same_code"]==10
        print("Paired rules: 4 conditions, 30 shared seeds and out-of-project checks verified.")
        assert v["all"]["neg_public10"]==483 and v["all"]["neg_exact10"]==1
        for name in ['summary.json','pairs.csv','shuffles.csv','clones.csv','app_rules.json','app_rules.csv','paired_rules.json','paired_seeds.csv']:
            assert digest(Path(temp)/name)==digest(RESULTS/'registry'/name),name
        assert x['primary']['metrics']['exact']['ok']==4368
        assert x['primary']['metrics']['one']['wrong']==7
        assert x['shuffle_min_median_max']['exact_fp']==[0,1.0,6]
        print('Registry: 4600 pairs, 30 regroupings, 64 clone checks verified.')
    live=read(RESULTS/'live_check.json')
    assert live['input_sha256']==digest(CODE/'assets/voicemark/audios/1.wav')
    assert set(live['runs'])=={'VoiceMark','WavMark','AudioSeal'}
    for m,y in live['runs'].items():
        assert y['embed']['bits']==y['detect']['bits']=='1000010001011100'
        assert y['embed']['correct']==y['detect']['correct']==16
    print('Saved inference records: 3/3 methods verified. See smoke_live.py to rerun.')
    report=verify_scale()
    run_course_script('check_submission.py', str(ROOT))
    demo=Path(sys.argv[1]) if len(sys.argv)==2 else ROOT/'02_VoiceMark_Demo.html'
    if len(sys.argv)==2 or demo.exists():
        verify_demo(demo,report)
    else:
        print('No external Demo requested. Pass its HTML path to also check audio.')
    print('PASS')

if __name__=='__main__':main()
