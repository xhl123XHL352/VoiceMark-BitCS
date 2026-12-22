"""Generate an evidence-based Chinese report from saved runs and the verified presentation summary."""
import json,sys,csv,statistics,math
from pathlib import Path
from vmkit.common import read_jsonl,digest
def read(path):return json.loads(path.read_text(encoding='utf8'))
def fmt(x):return '—' if x is None else f'{100*x:.2f}%'
def wilson(k,n):
    z=1.95996398454
    m=(k+z*z/2)/(n+z*z)
    d=z*math.sqrt(k*(n-k)/n+z*z/4)/(n+z*z)
    return f'{fmt(max(0,m-d))} 至 {fmt(min(1,m+d))}'
def report(runs,dest):
    d=read(runs/'summary.json')
    assert d['final']
    b=d['base'];c=d['clone'];v=d['vctk'];tab=d['table'];n=d['n']
    lines=[]
    def add(x=''):lines.append(x)
    def table(head,data):
        add()
        for line in [head,['---']*len(head),*data]:add('| '+' | '.join(map(str,line))+' |')
        add()
    def row(name,x):
        return [name,x['n'],x['decoded'],str(x['correct'])+'/'+str(x['bits']) if x['bits'] else '—',fmt(x['bit_acc']),str(x['exact'])+'/'+str(x['n']),fmt(x['far_expected'])]
    h=['条件','条数','解出编号','正确位 / 返回位','ACC','整串正确','FAR']
    add('# VoiceMark 能否追踪换文本的克隆语音？')
    add()
    add('**复现范围**　使用作者公开权重，在独立抽取的英语短句上复跑推理与评测。执行设备、原始清单和论文差异详见随附实验记录。')
    add()
    add(f"在 {b['n']} 条 LibriSpeech 原句上，VoiceMark 恢复 {b['correct']}/{b['bits']} 位。取预定清单前 {n} 位说话人做 F5 配对合成，水印克隆的整串恢复为 {c['exact']}/{n}。把一位说话人的一条克隆视为一个二项试验，整串成功率的 Wilson 95% 区间为 {wilson(c['exact'],n)}。该区间只描述小样本的不确定性，不能外推到全部克隆器。")
    add()
    add('## 1　换文本后的结果')
    by_model=[row('LibriSpeech 直接解码',b),row('VCTK 直接解码',v)]
    for tag,name in [('f5','F5-TTS'),('cosy','CosyVoice'),('mask','MaskGCT')]:
        if tag in tab['VoiceMark']:
            by_model.extend(row(name+' · '+m,tab[m][tag]) for m in tab)
        elif name in d['extra']:
            by_model.append(row(name+' · VoiceMark',d['extra'][name]))
    table(h,by_model)
    add('原音和带水印提示使用相同的目标句与成对随机种子。只在合成的新句上解码，未将提示音频拼在前面。AudioSeal 与 VoiceMark 使用 16 位。WavMark 使用 16 位有效载荷和固定同步位，未返回载荷时整串计错，ACC 和 FAR 不填。Timbre 公布的模型使用 10 位，本次取编号前 10 位。不同长度的整串和归属结果不作同口径排名。')
    add()
    add('论文表 1 中，VoiceMark 在 CosyVoice、F5-TTS、MaskGCT 上的 ACC 分别为 96.4%、97.9%、95.7%，FAR 分别为 11.2%、7.0%、14.1%。这几个数来自作者。独立实测见上表。Timbre 在本次 F5 上的恢复率高于论文列值，不能据此推断原因或确认原文的全部排序。')
    add()
    if 'CosyVoice' in d['extra'] and d['extra']['CosyVoice']['bit_acc']<.8:
        add('**关键反例**　CosyVoice-300M 在这批水印克隆上只恢复 '+fmt(d['extra']['CosyVoice']['bit_acc'])+' 的比特，未复现原文的高恢复率。模型版本、数据、文本预处理和公开检查点的差异都可能影响表现。实测无法确定具体原因。')
        add()
    if (runs/'official_check.json').exists():
        check=read(runs/'official_check.json')
        add('**交叉核验**　用作者原始 infer.py 中的 decode_for_ui 重读 '+str(sum(len(z) for k,z in check.items() if k!='resample22050'))+' 条克隆文件，编号逐条一致。另把 8 条带水印原句转换为 22.05 kHz PCM16，再按官方路径读回 16 kHz，共恢复 '+str(sum(z['correct'] for z in check['resample22050']))+'/128 位。'+('单独的采样率转换没有再现 CosyVoice 的下降。' if 'CosyVoice' in d['extra'] and d['extra']['CosyVoice']['bit_acc']<.8 else ''))
        add()
    if d.get('audits'):
        add('### 合成内容与说话人特征核对')
        add('这项补充检查在看到首轮结果后加入，保留全部样本。输入 LibriSpeech 原转写时为全大写、无句末标点。目标句只表示要求模型朗读的内容。水印恢复率不能证明读对了这句话。')
        audit_rows=[]
        for mode,entries in d['audits'].items():
            for name,x in entries.items():
                audit_rows.append(['原格式' if mode=='upper' else '句式',name,str(x['edits'])+'/'+str(x['words']),fmt(x['edits']/x['words']),format(x['cosine'],'.3f'),format(x['others'],'.3f'),str(x['top1'])+'/'+str(x['n'])])
        table(['文本','模型与输入','编辑次数 / 目标词数','WER','本人相似度','其他人均值','最近提示正确数'],audit_rows)
        add('使用 [Whisper base.en](https://github.com/openai/whisper) 本地转写，固定英语和温度 0，忽略大小写、撇号和标点。WER 为所有替换、删除、插入次数之和除以总词数。重复插入可使其超过 100%，合成器和识别器都可能产生错误。用 [CosyVoice 前端](https://github.com/FunAudioLLM/CosyVoice/blob/06becc8476ae40d1cb9afe8143e7311e650a301c/cosyvoice/cli/frontend.py) 用到的 CAMPPlus 与八条原音计算余弦相似度。该特征提取器与 CosyVoice 有关联，不能充当独立身份认证或人工 SMOS。')
        add()
        if d['textchecks']:
            add('**探索性复跑**　把参考和目标文本转为句首大写并补上句号，单词、音频、编号、候选和配对种子不变。两项格式变化合并施加，无法单独归因。结果未替换首轮数据。')
            table(h,[row(k+' · 句式 · VoiceMark',x) for k,x in d['textchecks'].items()])
            if 'CosyVoice' in d['textchecks']:
                y=d['textchecks']['CosyVoice']
                z=[d['audits'][key]['CosyVoice 水印提示'] for key in ('upper','sentence')]
                add('同一批 CosyVoice 水印提示的 WER 从 '+fmt(z[0]['edits']/z[0]['words'])+' 变为 '+fmt(z[1]['edits']/z[1]['words'])+'。水印从 '+str(d['extra']['CosyVoice']['correct'])+'/128 位变为 '+str(y['correct'])+'/128 位，补充组完整恢复 '+str(y['exact'])+'/8 条。朗读内容与水印归属需要分别核对。')
                add()
    add('## 2　检测分数与归属必须分开解释')
    add('每个样本用 1 个真实编号和 99 个互异候选，汉明距离最小者胜出。若真实编号并列最小，错误概率按 1 − 1/并列数处理。每个样本固定候选库。比特准确率对所有带水印样本计算，不按检测分数筛选。负对照没有编号真值。')
    sets={'LibriSpeech 原音':d['scores'][0],'LibriSpeech 重建':d['scores'][2],'LibriSpeech 含水印':d['scores'][1],'VCTK 原音':v['scores'][0],
          'VCTK 重建':v['scores'][2],'VCTK 含水印':v['scores'][1],
          'F5 原音克隆':[x['tracks'][2]['score'] for x in d['pairs']],'F5 水印克隆':[x['tracks'][3]['score'] for x in d['pairs']]}
    for k,x in d['extra'].items():
        sets[k+' 原音克隆']=x['scores'][0];sets[k+' 水印克隆']=x['scores'][1]
    table(['分数达到阈值的条数','样本量','≥ 0.01','≥ 0.10','≥ 0.50'],[[k,len(s)]+[sum(r>=t for r in s) for t in (.01,.1,.5)] for k,s in sets.items()])
    add('仅使用帧分数的均值。0.01 取自演示页的第一道判断，未复用其完整验证流程。表内多阈值用于观察分布，不作为测试集上优化过的生产阈值。')
    add()
    add('## 3　按相同提示比较编辑方式')
    edits={'无编辑':['identity'],'EnCodec':['encodec'],'重采样':['resample'],'振幅平均':['boost','duck'],'滤波平均':['low','high','band'],'白噪声':['white'],'MP3':['mp3']}
    def cell(m,keys):
        g=[tab[m][k] for k in keys]
        if any(t['bit_acc'] is None for t in g):return '未全部解出'
        return ' / '.join(fmt(statistics.mean(t[name] for t in g)) for name in ['bit_acc','far_expected'])
    table(['ACC / FAR']+list(tab),[[k]+[cell(m,keys) for m in tab] for k,keys in edits.items()])
    add('每一子条件有 8 条。EnCodec 使用 24 kHz 和 6 kbps。重采样为 16→32→16 kHz。振幅取 1.2 倍和 0.8 倍的平均，滤波取 5 kHz 低通、500 Hz 高通、300–8000 Hz 带通平均。白噪声标准差 0.001，MP3 为 FFmpeg 128 kbps。参考 AudioCraft 实现，保存为 PCM16 再读取。与原实验的编码后端和中间量化可能有差别。')
    add()
    add('## 4　音质代价')
    for lab,name in [('libri32','LibriSpeech · 32 条'),('vctk12','VCTK · 12 条')]:
        add('### '+name)
        table(['方法','PESQ WB','SI-SNR / dB','STOI'],[[k]+[f'{num:.4f}' for num in z] for k,z in d['qa'][lab].items()])
    add('在 16 kHz、同文本的参考和处理语音上按共同长度计算。SI-SNR 先减去均值。STOI 使用非扩展版本。PESQ 和 STOI 使用 Linux 环境。EnCodec 结果和作者表 3 差异较大，带宽、实现和样本集都有可能影响结果，当前实验不能隔离各因素。未把克隆续读与提示语音计算逐样点音质。')
    add()
    fig=d['figure3']
    add('## 5　图 3 的同句频谱对照')
    add('从固定顺序选择第一条 '+fig['id']+'，将五路音频截到共同长度 '+str(fig['samples'])+' 个采样点，按 16 kHz、80 个 Mel 频带、25 ms 窗长、10 ms 帧移绘图。五幅谱图共用最高能量以下 80 dB 的色标。图顶色带为同一个 VoiceMark 检测器在各路音频上输出的分数。')
    table(['输入','VoiceMark 平均存在分数'],[[k,format(x['score'],'.6f')] for k,x in fig['panels'].items()])
    add('试听页的原音与水印语音可用于对照。频谱页的滑块联动五条音频的相对时间，读数取对应的检测帧。单个样本的图形不足以验证水印不可感知或检测与语音活动精确对齐。')
    add()
    if d.get('scale'):
        add('### 直接检测扩展集')
        s=d['scale']
        table(['独立抽样','已测 / 计划','已测说话人','正确位数','ACC','整串正确','FAR'],[[k,str(x['n'])+'/'+str(x['total']),x['speakers'],str(x['correct'])+'/'+str(16*x['n']),fmt(x['bit_acc']),x['exact'],fmt(x['far_expected'])] for k,x in s.items()])
        add('扩展清单来自 109 位 VCTK 说话人和 41 位 LibriSpeech 说话人，共 4,600 条。只纳入已校验的直接嵌入与解码。'+('全量已完成。' if s['overall']['complete'] else '此表是阶段快照，未处理录音没有计入分母。')+'样本与小样本实验可能重叠，不能合并计数。抽样方法见 SCALE.md。')
        add()
        if (runs/'gpu_check.json').is_file() and s['overall']['complete']:
            add('扩展集中的 2,000 条 VCTK 在 CPU 上运行，2,600 条 LibriSpeech 使用 NVIDIA A800。另取 4 条 VCTK 复跑，两端原音及水印语音的解码编号均一致，未重复计数。阈值取 0.01 时，VCTK 与 LibriSpeech 各有 179 条和 929 条原音通过。这是单一分数阈值的结果，与带水印候选库的错误归属率分开计算。')
            add()
    add('## 6　版本、数据与证据边界')
    add('- 作者 Space 固定在 a22fdf3。公开检查点 epoch 字段为 46，论文写训练 30 轮，二者的对应关系未能确认。嵌入器和检测器从公开文件加载，冻结的 SpeechTokenizer 另行加载。')
    add('- 随机种子 2025。LibriSpeech test-clean 取 3–10 秒整句，按说话人轮流抽取。VCTK 0.92 从固定镜像首个分片的六个行组抽取完整 mic1 文件，6 位说话人各 2 条。无法排除与作者训练数据重叠。')
    add('- 论文测试集为 2,000 条 VCTK 加 2,600 条 LibriSpeech，共 150 位说话人。精确清单、原训练代码、变体检查点和听评原始记录未在所查作者 Space 中找到。当前只有子集复现，不支持声称严格对齐全文。')
    add('- 本次评测没有从零重训，没有表 2 的训练消融结果。公开权重不支持把一次推理时的开关解释为重新训练消融。另附 40 组盲听材料，尚无 15 人的有效打分。')
    add('- F5-TTS Base 使用 1.1.4 接口、1200000 检查点、Vocos、32 步、CFG 2、速度 1，明确提供英文转写。试听文本为合成目标，真实朗读内容须另行核对。')
    if 'CosyVoice' in d['extra'] :add('- CosyVoice-300M 采用原版 22.05 kHz 模型，关闭文本前端，输入固定英语文本。')
    if 'MaskGCT' in d['extra']:add('- MaskGCT 使用英语音素前端、独立 W2V-BERT、分阶段推理及每阶段相同的成对随机种子。语义扩散 25 步，声学扩散为 25、10、其余层各 1 步。')
    add()
    add('## 7　现场演示顺序')
    add('打开 VoiceMark.html，先听样本 01 的 A 与 B，再切换到 C 和 D。B 有两位读错，D 全部读对。这个个案不能说明克隆普遍提高准确率。接着到检测页滑动阈值，查看无水印克隆也可能得到高分。最后打开鲁棒性页，点 EnCodec，再切换到整串计数，说明比特、整串、归属三个口径。')
    add()
    add('## 来源与署名')
    add('[Li 等，Interspeech 2025](https://www.isca-archive.org/interspeech_2025/li25g_interspeech.pdf) · [作者代码和权重](https://huggingface.co/spaces/haiyunli/VoiceMark/tree/a22fdf3a853d75ef0b7ca0096c90a5cd8ffef274) · [AudioCraft](https://github.com/facebookresearch/audiocraft/blob/896ec7c47f5e5d1e5aa1e4b260c4405328bf009d/audiocraft/utils/audio_effects.py) · [AudioSeal](https://github.com/facebookresearch/audioseal) · [Timbre](https://github.com/TimbreWatermarking/TimbreWatermarking) · [WavMark](https://github.com/wavmark/wavmark) · [F5-TTS](https://github.com/SWivid/F5-TTS) · [CosyVoice](https://github.com/FunAudioLLM/CosyVoice) · [MaskGCT](https://huggingface.co/amphion/MaskGCT)')
    add()
    add('[LibriSpeech](https://www.openslr.org/12/) © 2014 Vassil Panayotov。 [VCTK 0.92](https://datashare.ed.ac.uk/handle/10283/3443) © 2019 Christophe Veaux、Junichi Yamagishi、Kirsten MacDonald，通过 [thelarryproject 镜像](https://huggingface.co/datasets/thelarryproject/vctk) 取样。两者按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名。已进行采样率转换、水印嵌入、编辑或语音合成。仅作为课程研究材料。')
    dest.write_text('\n'.join(lines)+'\n',encoding='utf8')
    print(dest)
if __name__=='__main__':report(Path(sys.argv[1]),Path(sys.argv[2]))
