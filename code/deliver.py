"""Build and test the short, self-contained class submission from the release archives."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import sys,hashlib,json,tempfile,shutil,subprocess
from vmkit.common import digest
def build(out):
    out=Path(out).resolve()
    zipname=out/'VoiceMark_Submission.zip'
    tmp=out/'VoiceMark_Submission.tmp'
    with tempfile.TemporaryDirectory(dir=out) as d:
        root=Path(d)/'A021_VoiceMark'
        root.mkdir()
        for part in ('VoiceMark_Report.pdf','VoiceMark_Report.docx','VoiceMark_Report.md','VoiceMark.html'):
            shutil.copyfile(out/part,root/part)
        with ZipFile(out/'VoiceMark_AutoDL.zip') as src, ZipFile(out/'VoiceMark_Evidence.zip') as ev:
            assert not src.testzip() and not ev.testzip()
            assert ev.read('VoiceMark/REPORT.md')==src.read('VoiceMark/LOCAL_RESULTS.md')==(root/'VoiceMark_Report.md').read_bytes()
            def copy(z,name,target):
                assert target.resolve().is_relative_to(root)
                target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(z.read(name))
            for name in src.namelist():
                assert name.startswith('VoiceMark/')
                copy(src,name,root/'code'/name[10:])
            for part in ['predictions.csv','quality.csv','paper_comparison.csv','runs/summary.json','runs/clone_audit.json','runs/sentences/clone_audit.json','runs/official_check.json','runs/scale_snapshot.jsonl','runs/scale_snapshot.csv','runs/scale_snapshot.json','runs/figure3.json','runs/gpu_check.json']:
                key='VoiceMark/'+part
                if key in ev.namelist():copy(ev,key,root/'results'/part.removeprefix('runs/'))
        summary=json.loads((root/'results/summary.json').read_text(encoding='utf8'))
        scope=summary.get('scale',{}).get('overall',{}).get('n',0)
        brief='、'.join(name+' '+str(v['correct'])+'/128 位' for name,v in [('F5-TTS',summary['clone']),('CosyVoice',summary['extra']['CosyVoice']),('MaskGCT',summary['extra']['MaskGCT'])])
        note=f"""# A021　VoiceMark 零样本语音克隆水印复现

本次工作使用公开权重，在独立抽样上复现推理与评测。先解压完整文件夹。

1. **阅读报告**　打开 [19 页课程报告](VoiceMark_Report.pdf)。[Word 稿](VoiceMark_Report.docx) 可填写课程和个人信息。[补充表格](VoiceMark_Report.md) 列出各项指标。原图出处见报告图注，实测图位于 [code/configs/report_graphs](code/configs/report_graphs/)，按 [实验说明](code/GUIDE.md) 可以从独立证据包重新绘图。
2. **现场演示**　用 Chrome 或 Edge 打开 [VoiceMark.html](VoiceMark.html)。按 F 全屏，用左右键换页。在试听页选同一个说话人，用 1 至 4 切换原音、带水印原音、普通克隆与水印克隆，空格播放。先听 F5-TTS 句式组，再切回首轮 F5-TTS 和 CosyVoice。展开转写，核对朗读与编号是否都正确。演示内嵌实测录音，无需服务器。
3. **检查数字**　[预测表](results/predictions.csv) 包含编辑、原音与克隆的逐条记录。[客观质量表](results/quality.csv) 有 176 行。用文本格式导入编号列以保留前导零。文件列定位到另附证据包中的 WAV。用 Python 3.10 或以上在本目录执行 `python -B code/check_submission.py`，仅需标准库。
4. **重跑实验**　进入 [code](code/)，按 [分阶段说明](code/GUIDE.md) 运行。00 至 02 可先核对直接检测。共享 GPU 的空闲检查见 GUIDE.md。首次推理需联网获取指定版本的外部程序及模型。扩展语料获取方法见 [SCALE.md](code/SCALE.md)。

## 结果与边界

[论文与实测逐项对照](results/paper_comparison.csv) 按表号列出论文值、实测值和差值。delta 为实测减论文，ACC 和 FAR 均按 0 至 1 的比例表示。表 1 的幅度、滤波分别对 2、3 种条件等权平均。表 2 的 VoiceMark 复用表 1 的 CosyVoice 结果。表 3 按语料分别报告。空白的原因见 status。原始编号、部分模型版本与评测细节存在差异，不能将差值全部归因于水印方法。

每种克隆器均使用相同 8 位说话人。主实验水印克隆共 24 条，另有 24 条无水印提示的负对照。实际恢复为{brief}。自动转写和句式复跑独立报告，未据此剔除任何主实验样本。

扩展集直接检测本版纳入 {scope:,} / 4,600 条，其中 2,000 条 VCTK 在 CPU 上运行，2,600 条 LibriSpeech 在 NVIDIA A800 上运行。逐句结果见 results/scale_snapshot.csv，跨设备核验见 results/gpu_check.json。扩展清单独立构建，原始测试编号未公开。论文中的重训练消融和 15 人主观评分未复现。课堂实验采用作者权重，作者公开的推理代码和第三方依赖按固定版本下载。未收录第三方权重及私人凭据。

若需对每条音频离线重算指标，请另取 VoiceMark_Evidence.zip。若要重跑完整扩展语料，可用 VoiceMark_Data4600.zip。两者都不影响本包的演示和数字核查。重跑记录与本次结果分开保存。

[论文](https://www.isca-archive.org/interspeech_2025/li25g_interspeech.pdf) · [作者资源](https://huggingface.co/spaces/haiyunli/VoiceMark/tree/a22fdf3a853d75ef0b7ca0096c90a5cd8ffef274)。LibriSpeech © Vassil Panayotov 和 VCTK © Junichi Yamagishi、Christophe Veaux、Kirsten MacDonald，按 CC BY 4.0 署名。数据包含重采样、加水印与合成输出，仅供研究和课堂核验。
"""
        (root/'README.md').write_text(note,encoding='utf8')
        files=sorted(p for p in root.rglob('*') if p.is_file())
        sums=root/'SHA256SUMS'
        sums.write_text(''.join(digest(p)+'  '+p.relative_to(root).as_posix()+'\n' for p in files),encoding='utf8')
        subprocess.run([sys.executable,'-B','code/check_submission.py'],cwd=root,check=True)
        with ZipFile(tmp,'w',compression=ZIP_DEFLATED,compresslevel=5) as z:
            for p in [*files,sums]:z.write(p,p.relative_to(root.parent).as_posix())
        with ZipFile(tmp) as z:assert not z.testzip()
        tmp.replace(zipname)
    files=sorted(p for p in out.rglob('*') if p.is_file() and (p.name.startswith('VoiceMark') or p.parent.name=='SMOS') and p.name!='VoiceMark_SHA256.txt' and p.suffix not in {'.tmp','.part'})
    sha=out/'VoiceMark_SHA256.txt'
    sha.write_text(''.join(digest(p)+'  '+p.relative_to(out).as_posix()+'\n' for p in files),encoding='utf8')
    print(zipname.name,zipname.stat().st_size,digest(zipname))
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Use Python without -O')
    build(Path(sys.argv[1]) if len(sys.argv)>1 else Path('release'))
