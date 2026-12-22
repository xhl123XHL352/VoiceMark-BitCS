"""Prepare a clean, portable snapshot without machine-specific directory names."""
from pathlib import Path
import sys,json,shutil,hashlib,os,zipfile,csv,subprocess,tempfile
P=Path(__file__).resolve().parent
W=P.parent
OUT=P/'release'
INPUT=P/'data'
GUARD=P/'test_guard.py'
sys.path.insert(0,str(P))
from vmkit.common import digest,dump,read_jsonl,write_jsonl
from check_evidence import check
from results import report
from paper_grid import pilot_comparison,export_csv
def read(p):return json.loads(p.read_text(encoding='utf8'))
def cp(p,q):
    q.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(p,q)
def copytree(src,dest,allowed=None):
    for p in src.rglob('*'):
        if p.is_file() and '__pycache__' not in p.parts and '.pytest_cache' not in p.parts and (allowed is None or allowed(p)):cp(p,dest/p.relative_to(src))
def zipfolder(path,name):
    files=[p for p in sorted(path.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='SHA256SUMS']
    for p in files:
        if p.suffix.lower() in {'.json','.jsonl','.py','.txt','.md','.sh','.html','.csv'}:
            raw=p.read_bytes()
            if any(k and k in raw for k in (str(P).encode(),str(P).replace('\\','\\\\').encode(),P.as_posix().encode())):raise RuntimeError(p)
    sums=path/'SHA256SUMS'
    sums.write_text(''.join(digest(p)+'  '+p.relative_to(path).as_posix()+'\n' for p in files),encoding='utf8')
    files.append(sums)
    archive=OUT/(name+'.zip')
    tmp=archive.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        for p in files:z.write(p,'VoiceMark/'+p.relative_to(path).as_posix())
    with zipfile.ZipFile(tmp) as z:assert z.testzip() is None
    tmp.replace(archive)
    print(archive.name,len(files),archive.stat().st_size,flush=True)
def evidence(tmp):
    runs=P/'runs'
    dest=tmp/'runs'
    mapping={}
    included=['libri32','vctk12','edits8','quality_libri32','quality_vctk12','f5_8','f5_controls']
    summary=read(runs/'summary.json')
    if summary.get('scale'):
        for f in ['vctk.jsonl','libri.jsonl','manifest.json']:
            cp(P/'scale'/'data'/f,tmp/'scale'/'data'/f)
        for ds in ['vctk','libri']:
            f=P/'scale'/'direct'/ds/'protocol.json'
            if f.exists():cp(f,tmp/'scale'/'direct'/ds/'protocol.json')
    for k,tag in [('CosyVoice','cosy8'),('MaskGCT','mask8')]:
        if k in summary['extra']:included.append(tag)
        if tag[:-1] in summary['table']['VoiceMark']:included.append(tag[:-1]+'_controls')
    if summary['textchecks']:
        included.append('sentences/libri32')
        for name,key in [('F5-TTS','f5_8'),('CosyVoice','cosy8')]:
            if name in summary['textchecks']:included.append('sentences/'+key)
    def replace(obj):
        if isinstance(obj,list):return [replace(v) for v in obj]
        if isinstance(obj,dict):return {k:replace(v) for k,v in obj.items()}
        if isinstance(obj,str):
            if obj in mapping:return mapping[obj]
            s=obj.replace('\\','/')
            if '/LibriSpeech/test-clean/' in s or '/data/flac/' in s:return 'data/flac/'+s.split('/')[-1]
            if '/data/vctk/' in s:return 'data/vctk/flac/'+s.split('/')[-1]
            if '/runs/libri32/audio/' in s:return 'runs/libri32/audio/'+s.split('/runs/libri32/audio/')[-1]
            if '/runs/sentences/libri32/audio/' in s:return 'runs/sentences/libri32/audio/'+s.split('/runs/sentences/libri32/audio/')[-1]
        return obj
    for tag in included:
        src=runs/tag
        dst=dest/tag
        for p in src.rglob('*'):
            if not p.is_file() or 'cache' in p.parts:continue
            if p.suffix=='.wav' or p.parent.name=='candidates' or p.name in ['load_report.json','environment.json','decode_environment.json']:
                cp(p,dst/p.relative_to(src))
        for name in ('protocol.json','settings.json','measurements.jsonl','clones.jsonl','results.jsonl','completion.json','decode_completion.json','complete.json','synthesize.json','decode.json'):
            p=src/name
            if not p.exists():continue
            q=dst/name
            if name.endswith('.jsonl'):
                rows=read_jsonl(p)
                if replace(rows)==rows:cp(p,q)
                else:write_jsonl(q,replace(rows))
            else:
                r=read(p)
                if r==replace(r):cp(p,q)
                else:dump(q,replace(r))
            if digest(p)!=digest(q):mapping[digest(p)]=digest(q)
    for name in ('quality_all.json','vctk_quality.json','full_libri32.json','full_vctk12.json','frames.json','summary.json'):cp(runs/name,dest/name)
    for name in ('official_check.json','cosy8_frames.json','mask8_frames.json','figure3.json','clone_audit.json','scale_snapshot.json','scale_snapshot.jsonl','scale_snapshot.csv','gpu_check.json'):
        if (runs/name).exists():cp(runs/name,dest/name)
    if summary['textchecks']:
        cp(runs/'sentences/clone_audit.json',dest/'sentences/clone_audit.json')
        for tag in ('f5_8','cosy8'):
            if 'sentences/'+tag in included:
                f='sentences/'+tag+'_frames.json'
                cp(runs/f,dest/f)
    dump(tmp/'relocated_hashes.json',dict(note='SHA-256 of records before and after replacing local absolute paths with portable references and updating dependent digests. All WAV files are unchanged.',old_to_portable=mapping))
    for name in ('check_evidence.py','show.py','showcase.html','results.py','compare.py','listening.py','listening.html','SCALE.md','paper_report.py','paper_sources.py','report_plots.py','export_pdf.ps1','scale_report.py'):cp(P/name,tmp/name)
    copytree(P/'vmkit',tmp/'vmkit')
    copytree(P/'configs',tmp/'configs')
    cp(P/'paper_grid.py',tmp/'paper_grid.py')
    for k in ('semantic','first','full'):
        src=runs/('check_mapped_'+k+'.json')
        if src.exists():cp(src,dest/src.name)
    if {'cosy8','cosy_controls','mask8'}.issubset(included):
        export_csv(tmp/'paper_comparison.csv',pilot_comparison(tmp))
        cp(tmp/'paper_comparison.csv',OUT/'VoiceMark_Comparison.csv')
    report(dest,tmp/'REPORT.md')
    cp(tmp/'REPORT.md',OUT/'VoiceMark_Report.md')
    with (tmp/'predictions.csv').open('w',newline='',encoding='utf-8-sig') as file:
        cols=['run','id','method','condition','positive','watermark','prediction','bit_acc','message_exact','far_expected','far_optimistic','far_pessimistic','status','score','file','sha256']
        writer=csv.DictWriter(file,fieldnames=cols,extrasaction='ignore')
        writer.writeheader()
        for tag in included:
            if tag=='sentences/libri32':continue
            file=dest/tag/('measurements.jsonl' if (dest/tag/'measurements.jsonl').exists() else 'results.jsonl')
            for r in read_jsonl(file):
                fields=dict(r,run=tag,score=r.get('score',r.get('presence_score')),file='runs/'+tag+'/'+r.get('file',r.get('audio')),sha256=r.get('sha256',r.get('audio_sha256')))
                if fields.get('positive') is False:fields.pop('watermark',None)
                writer.writerow(fields)
    with (tmp/'quality.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['corpus','id','method','pesq','si_snr_db','stoi','original_sha256','output_sha256'])
        for tag in ['libri32','vctk12']:
            for r in read(dest/('full_'+tag+'.json'))['rows']:
                w.writerow([tag]+[r[k] for k in ['id','method','pesq','si_snr_db','stoi','original_sha256','output_sha256']])
    (tmp/'README.md').write_text("""# VoiceMark 实测证据
先阅读 REPORT.md。predictions.csv 为各子实验的展开记录，quality.csv 为 44 条语音 × 4 种方法的客观音质。不同子实验复用了同一组参考录音，不应把所有行当成独立样本。以 JSONL 中的字符串为准，以免表格软件吞掉二进制编号前面的 0。

在此目录用 Python 3.10 或更高版本运行以下命令，无需 GPU、模型或第三方依赖。

    python check_evidence.py
    python -B paper_grid.py pilot
    python show.py runs rebuilt.html
    python results.py runs rebuilt.md
    python listening.py make --out listening

另可在装好 python-docx 的环境中使用 python paper_report.py runs report.docx 重建本次 Word 文档。中文标题用黑体，正文用宋体，西文用 Times New Roman。报告引用图见 configs/paper_art，实测图见 configs/report_graphs。重画实测图可在装有 numpy 和 matplotlib 的环境中运行 python report_plots.py runs configs/report_graphs。扩展时长分析使用全部 2,000 条 VCTK 录音。两端复跑记录见 runs/gpu_check.json。

第一条会逐文件核对 SHA-256，按候选库重算比特错误和 FAR。第二条重新核查 8 条配对实验的分组和客观质量。后面三条可重新生成展示、报告和听评材料。paper_comparison.csv 按原论文表号列出原值与本次实测值，差值按本次减论文计算，ACC、FAR 用 0 至 1 的比例表示。空白原因见 status。模型输出已离线保存。匿名化时只改了本地绝对路径和引用这些文件的摘要，映射见 relocated_hashes.json，音频未变。数据来源与许可见 REPORT.md。本包供核查，重新运行模型请用独立的 AutoDL 包。
""",encoding='utf8')
    check(tmp)
    subprocess.run([sys.executable,'-B','show.py','runs',str(tmp/'_verify.html')],cwd=tmp,check=True,stdout=subprocess.DEVNULL)
    assert digest(tmp/'_verify.html')==digest(OUT/'VoiceMark.html')
    (tmp/'_verify.html').unlink()
    zipfolder(tmp,'VoiceMark_Evidence')
    check(tmp)
def code(tmp):
    cp(P/'SCALE.md',tmp/'SCALE.md')
    cp(P/'export_pdf.ps1',tmp/'export_pdf.ps1')
    copytree(P/'configs',tmp/'configs')
    copytree(P/'vmkit',tmp/'vmkit')
    copytree(P/'tests',tmp/'tests')
    for p in P.iterdir():
        if p.is_file() and (p.suffix in ('.py','.sh','.html') or p.name.startswith(('runtime-linux','observed-','requirements-core','GUIDE'))):cp(p,tmp/p.name)
    for manifest in ('libri32.jsonl','vctk/test.jsonl','vctk/support.jsonl'):
        src=INPUT/manifest
        cp(src,tmp/'data'/manifest)
        for row in read_jsonl(src):
            name=Path(row['audio'])
            if name.is_absolute() or '..' in name.parts or name.suffix!='.flac':
                raise ValueError('Use the compact FLAC manifests shipped with the AutoDL package')
            cp(src.parent/name,(tmp/'data'/manifest).parent/name)
    cp(GUARD,tmp/'test_guard.py')
    cp(P/'GUIDE.md',OUT/'VoiceMark_AutoDL.md')
    cp(OUT/'VoiceMark_Report.md',tmp/'LOCAL_RESULTS.md')
    subprocess.run([sys.executable,'-B','compact.py','verify'],cwd=tmp,check=True)
    zipfolder(tmp,'VoiceMark_AutoDL')
def build(actions):
    OUT.mkdir(parents=True,exist_ok=True)
    for action in actions:
        with tempfile.TemporaryDirectory(dir=OUT) as d:
            {'evidence':evidence,'code':code}[action](Path(d))
    files=sorted(p for p in OUT.rglob('*') if p.is_file() and (p.name.startswith('VoiceMark') or p.parent.name=='SMOS') and p.suffix not in ('.tmp','.part') and p.name!='VoiceMark_SHA256.txt')
    (OUT/'VoiceMark_SHA256.txt').write_text(''.join(digest(p)+'  '+p.relative_to(OUT).as_posix()+'\n' for p in files),encoding='utf8')


if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run with Python assertions enabled')
    if len(sys.argv)>1:OUT=Path(sys.argv[1]).resolve()
    OUT.mkdir(parents=True,exist_ok=True)
    subprocess.run([sys.executable,'-B','show.py','runs',str(OUT/'VoiceMark.html')],cwd=P,check=True)
    build(['evidence','code'])
