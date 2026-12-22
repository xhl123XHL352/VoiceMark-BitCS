"""Check a course submission using Python 3.10+ and no external library."""
from pathlib import Path
import csv, hashlib, json, sys
from collections import Counter
from scale_report import stats

def check(root):
    root=Path(root).resolve()
    for row in (root/'SHA256SUMS').read_text(encoding='utf8').splitlines():
        sha,rel=row.split('  ',1)
        p=(root/rel).resolve()
        assert p.is_relative_to(root) and hashlib.sha256(p.read_bytes()).hexdigest()==sha,rel
    data=root/'results'
    def load(name):return json.loads((data/name).read_text(encoding='utf8'))
    def rows(name):
        with (data/name).open(encoding='utf-8-sig',newline='') as fh:return list(csv.DictReader(fh))
    d=load('summary.json')
    from zipfile import ZipFile
    from xml.etree import ElementTree as ET
    if (root/'VoiceMark_Report.docx').exists():
        with ZipFile(root/'VoiceMark_Report.docx') as book:
            ns={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
            body=ET.fromstring(book.read('word/document.xml'))
            visible=''.join(node.text or '' for node in body.findall('.//w:t',ns))
            assert '水印恢复与来源归属' in visible and '73,093/73,600' in visible
            assert len(body.findall('.//w:drawing',ns))==17
            assert len(body.findall('.//w:bookmarkStart',ns))==10
            assert str(d['scale']['overall']['n'])+' 条直接检测记录' in visible
            images={hashlib.sha256(book.read(k)).hexdigest() for k in book.namelist() if k.startswith('word/media/')}
            for folder,n in [('paper_art',5),('report_graphs',12)]:
                files=list((root/'code/configs'/folder).glob('*.png'))
                assert len(files)==n and all(hashlib.sha256(f.read_bytes()).hexdigest() in images for f in files)
    checks=load('official_check.json')
    observed=rows('predictions.csv')
    comparison=rows('paper_comparison.csv')
    assert Counter(r['table'] for r in comparison)=={'1':72,'2':8,'3':28}
    assert len({(r['table'],r['experiment'],r['method'],r['metric'],r['corpus']) for r in comparison})==108
    for r in comparison:
        if not r['measured']:
            assert not r['delta'] and r['status']
        else:
            assert abs(float(r['measured'])-float(r['paper'])-float(r['delta']))<1e-7
        if r['metric']=='SMOS' or (r['table']=='2' and r['method']!='VoiceMark'):
            assert not r['measured']
        if r['table']=='1' and r['method']=='VoiceMark' and r['experiment'] in ('F5-TTS','CosyVoice','MaskGCT'):
            stats_by_model={'F5-TTS':d['clone'],**d['extra']}[r['experiment']]
            assert abs(float(r['measured'])-stats_by_model[{'ACC':'bit_acc','FAR':'far_expected'}[r['metric']]])<1e-8
    quality=rows('quality.csv')
    assert len(quality)==len(set((r['corpus'],r['id'],r['method']) for r in quality))==176
    for corpus,methods in d['qa'].items():
        for method,expected in methods.items():
            same=[x for x in quality if x['corpus']==corpus and x['method']==method]
            assert len(same)=={'libri32':32,'vctk12':12}[corpus]
            for key,target in zip(['pesq','si_snr_db','stoi'],expected):
                assert abs(sum(float(x[key]) for x in same)/len(same)-target)<1e-6
    for tag,title in [('f5_8','F5-TTS'),('mask8','MaskGCT'),('cosy8','CosyVoice')]:
        actual=[r for r in observed if r['run']==tag]
        assert len(actual)==16
        ref={(r['id'],str(r['positive'])):r for r in checks[tag]}
        assert len(ref)==len(set((r['id'],r['positive']) for r in actual))==16
        for r in actual:
            official=ref[r['id'],r['positive']]
            assert official['prediction']==r['prediction'] and official['sha256']==r['sha256']
            assert abs(official['score']-float(r['score']))<1e-4
        wm=[x for x in actual if x['positive']=='True']
        bits=[(int(x['watermark'],2)^int(x['prediction'],2)).bit_count() for x in wm]
        target=d['clone'] if tag=='f5_8' else d['extra'][title]
        assert len(wm)==8 and target['correct']==128-sum(bits) and target['exact']==bits.count(0)
        print(title,target['correct'],'/ 128 bits,',bits.count(0),'/ 8 exact')
    for tag,kind in [('clone_audit.json','upper'),('sentences/clone_audit.json','sentence')]:
        if kind not in d['audits']:continue
        audit=load(tag)
        assert audit['summary']==d['audits'][kind]
        for name,info in audit['summary'].items():
            title,prompt=name.split()
            sub=[r for r in audit['rows'].values() if r['tag']=={'F5-TTS':'f5_8','MaskGCT':'mask8','CosyVoice':'cosy8'}[title] and r['positive']==(prompt=='水印提示')]
            assert len(sub)==info['n']==8
            assert all(info[key]==sum(x[key] for x in sub) for key in ('edits','words'))
    if 'scale' in d:
        scale=[json.loads(s) for s in (data/'scale_snapshot.jsonl').read_text(encoding='utf8').splitlines()]
        assert len(scale)==len({r['id'] for r in scale})==len(rows('scale_snapshot.csv'))
        for r in scale:
            assert (int(r['watermark'],2)^int(r['prediction'],2)).bit_count()==r['bit_errors']
        assert stats(scale,4600)==d['scale']['overall']
        if d['scale']['overall']['complete']:
            proof=load('gpu_check.json')
            assert proof['cpu_protocol']['device']=='cpu' and proof['gpu_protocol']['device']=='cuda'
            for k in ('model','code','core','seed','policy'):
                assert proof['cpu_protocol'][k]==proof['gpu_protocol'][k]
            assert proof['gpu_protocol']['code']==hashlib.sha256((root/'code/scale_eval.py').read_bytes()).hexdigest()
            for path,sha in proof['gpu_protocol']['core'].items():
                assert hashlib.sha256((root/'code/vmkit'/path).read_bytes()).hexdigest()==sha
            for name,num in [('libri',2600),('vctk',2000)]:
                group=[x for x in scale if x['corpus']==name]
                assert len(group)==num and stats(group,num)==d['scale'][name]
            assert proof['libri']==d['scale']['libri']
            by_id={r['id']:r for r in scale}
            assert len({p['cpu']['id'] for p in proof['pairs']})==4
            for pair in proof['pairs']:
                cpu,gpu=pair['cpu'],pair['gpu']
                assert by_id[cpu['id']]==cpu
                assert all(cpu[k]==gpu[k] for k in ('id','input_sha256','original_sha256','watermark','prediction','clean_prediction','far_expected','message_exact'))
            print('CPU / GPU same-input checks passed')
        print('Direct extension',len(scale),'/ 4600')
    print('Verified SHA-256, official decoder records, quality, recognition and direct measurements.')
    print('Rows by experiment',dict(Counter(x['run'] for x in observed)))

if __name__=='__main__':
    if not __debug__:raise RuntimeError('Use Python without -O')
    check(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent.parent)
