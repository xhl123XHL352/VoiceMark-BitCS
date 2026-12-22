"""Build the Chinese course report from a verified VoiceMark evidence folder.
Use the shipped original-figure crops and Matplotlib visualizations, or rebuild
them with paper_sources.py and report_plots.py before running this program.
The interpretation is specific to this paired sample. Check it for other data.
"""
from pathlib import Path
import argparse,sys,json,statistics,collections,hashlib,os
from docx import Document
from docx.shared import Cm,Pt,RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.enum.text import WD_ALIGN_PARAGRAPH as A,WD_TAB_ALIGNMENT as TA,WD_TAB_LEADER as TL
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.style import WD_STYLE_TYPE
from vmkit.common import read_jsonl,digest,stable_seed
from scale_report import stats,validate
P=Path(__file__).resolve().parent
S,H,T='宋体','黑体','Times New Roman'
C,L,J,R=A.CENTER,A.LEFT,A.JUSTIFY,A.RIGHT
BLACK=RGBColor(0,0,0)
read=lambda p:json.loads(p.read_text(encoding='utf8'))
pct=lambda x:'—' if x is None else f'{100*x:.2f}%'
def el(tag,**attrs):
    x=OxmlElement('w:'+tag)
    for k,v in attrs.items():x.set(qn('w:'+k),str(v))
    return x
def runfmt(r,size=12,face=S,bold=False):
    r.font.name=T
    r.font.size=Pt(size)
    r.font.bold=bold
    r.font.color.rgb=BLACK
    rp=r._element.get_or_add_rPr()
    fonts=rp.rFonts
    for k in list(fonts.attrib):
        if 'theme' in k.lower():del fonts.attrib[k]
    for k,v in [('ascii',T),('hAnsi',T),('eastAsia',face),('cs',T)]:
        fonts.set(qn('w:'+k),v)
    rp.append(el('lang',val='en-US',eastAsia='zh-CN'))
    return r
def tx(p,t,sz=12,face=S,b=False):
    return runfmt(p.add_run(str(t)),sz,face,b)
def layout(p,align=J,ls=21,pre=0,post=3,indent=0,keep=False):
    p.alignment=align
    f=p.paragraph_format
    f.space_before=Pt(pre);f.space_after=Pt(post)
    f.first_line_indent=Pt(indent);f.line_spacing=Pt(ls)
    f.keep_together=True;f.keep_with_next=keep
    prop=p._p.get_or_add_pPr()
    prop.append(el('snapToGrid',val='0'))
    prop.append(el('autoSpaceDE',val='0'));prop.append(el('autoSpaceDN',val='0'))
    return p
def base(p,s,ls=14):
    p.style='Normal'
    return layout(p,s,ls,0,0)
def para(t,size=12,ls=21,post=4,pre=0,indent=24,align=J):
    p=layout(doc.add_paragraph(),align,ls,pre,post,indent)
    tx(p,t,size)
    return p
def note(t):
    p=layout(doc.add_paragraph(),J,16,3,6)
    tx(p,t,10.5);return p
def small(t):return para(t,11.5,20,4,0,23)
def head(t,lev=2,start=False,book=None):
    p=doc.add_paragraph(style='Heading '+str(lev))
    layout(p,C if lev==1 else L,30 if lev==1 else 24,0 if start else 6,10 if lev==1 else 5,0,True)
    if start:p.paragraph_format.page_break_before=True
    if book:
        p._p.append(el('bookmarkStart',id=book,name='sec'+str(book)))
    tx(p,t,18 if lev==1 else 14,H,True)
    if book:p._p.append(el('bookmarkEnd',id=book))
    return p
def chapter(label,num):return head(label,1,True,num)
def sub(t):return head(t,2)
def nextsub(t,n=None):return head(t,2,True,n)
def cap(t,top=False):
    p=layout(doc.add_paragraph(style='Caption'),C,16,5 if top else 3,4 if top else 7,0,top)
    tx(p,t,10.5);return p
def blank(p,lines=1):
    layout(p,C,lines,0,0);tx(p,'',1)
def tab(cols,widths):
    t=doc.add_table(rows=0,cols=len(cols))
    t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    for c,w in zip(t.columns,widths):c.width=Cm(w)
    pr=t._tbl.tblPr
    e=el('tblCellMar')
    for k,v in [('top',31),('bottom',31),('left',45),('right',45)]:
        e.append(el(k,w=v,type='dxa'))
    pr.append(e)
    return t
def table(title,cols,rows,widths,sz=10.5,lh=16,al=None,foot=None):
    if title:cap(title,True)
    t=tab(cols,widths)
    al=al or [L]+[C]*(len(cols)-1)
    for j,vals in enumerate([cols]+list(rows)):
        assert len(cols)==len(widths)==len(vals)
        tr=t.add_row()
        tr._tr.get_or_add_trPr().append(el('cantSplit'))
        if j==0:tr._tr.get_or_add_trPr().append(el('tblHeader',val=1))
        for k,(cell,val,w) in enumerate(zip(tr.cells,vals,widths)):
            cell.width=Cm(w);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            borders=el('tcBorders')
            if j==0:
                borders.append(el('top',sz=10,color='000000',val='single'))
                borders.append(el('bottom',sz=5,color='000000',val='single'))
            if j==len(rows):borders.append(el('bottom',sz=10,color='000000',val='single'))
            cell._tc.get_or_add_tcPr().append(borders)
            p=layout(cell.paragraphs[0],al[k],lh,0,0)
            tx(p,val,sz,H if not j else S,not j)
    if foot:note(foot)
    else:blank(doc.add_paragraph(),4)
    return t
def image_in(p,path,w,descr):
    p.alignment=C
    p.paragraph_format.space_before=Pt(2);p.paragraph_format.space_after=Pt(1)
    p.paragraph_format.keep_with_next=True
    p.paragraph_format.line_spacing=1.0
    p.paragraph_format.first_line_indent=Pt(0)
    p._p.get_or_add_pPr().append(el('snapToGrid',val=0))
    r=tx(p,'',2);sh=r.add_picture(str(path),width=Cm(w))
    sh._inline.docPr.set('descr',descr)
def fig(name,title,w=15.65,author=False):
    f=art if author else charts
    image_in(doc.add_paragraph(),f/(name+'.png'),w,title)
    cap(title)
def side(name,w,txt,box=6.6,left=True):
    widths=[box,15.96-box] if left else [15.96-box,box]
    t=tab(['',''],widths)
    row=t.add_row();row._tr.get_or_add_trPr().append(el('cantSplit'))
    for c,b in zip(row.cells,widths):c.width=Cm(b);c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
    a,b=(0,1) if left else (1,0)
    image_in(row.cells[a].paragraphs[0],art/(name+'.png'),w,txt[0])
    for i,text in enumerate(txt):
        p=row.cells[b].paragraphs[0] if i==0 else row.cells[b].add_paragraph()
        layout(p,J,19,0,4,0)
        tx(p,text,11.5)
    blank(doc.add_paragraph(),2)
def link(p,text,url,sz=10.5):
    node=el('hyperlink')
    node.set(qn('r:id'),p.part.relate_to(url,RT.HYPERLINK,is_external=True))
    r=tx(p,text,sz)
    r.underline=True
    node.append(r._r);p._p.append(node)
def initialize():
    global doc
    doc=Document()
    st=doc.styles
    for name,size,ft in [('Normal',12,S),('Heading 1',18,H),('Heading 2',14,H),('Heading 3',12,H),('Caption',10.5,S),('Header',9,S),('Footer',10.5,S)]:
        style=st[name]
        runfmt(style,size,ft,'Heading' in name);style.font.italic=False
        sp=style._element.get_or_add_pPr()
        for k in ('pBdr','tabs'):
            old=sp.find(qn('w:'+k))
            if old is not None:sp.remove(old)
    sec=doc.sections[0]
    sec.page_width=Cm(21);sec.page_height=Cm(29.7)
    sec.left_margin=Cm(2.55);sec.right_margin=Cm(2.45)
    sec.top_margin=Cm(2.42);sec.bottom_margin=Cm(2.35)
    sec.header_distance=Cm(1.28);sec.footer_distance=Cm(1.25)
    sec.different_first_page_header_footer=True
    h=base(sec.header.paragraphs[0],L,16)
    h.paragraph_format.tab_stops.add_tab_stop(Cm(15.95),TA.RIGHT)
    tx(h,'课程实验报告',9.5);tx(h,'\tVoiceMark 零样本语音克隆水印复现',9.5)
    bo=el('pBdr');bo.append(el('bottom',val='single',sz=5,color='000000',space=5));h._p.get_or_add_pPr().append(bo)
    f=base(sec.footer.paragraphs[0],C,15)
    tx(f,'—  ',10.5)
    field=el('fldSimple',instr='PAGE')
    rr=tx(f,'2',10.5);field.append(rr._r);f._p.append(field)
    tx(f,'  —',10.5)
    pr=doc.core_properties
    pr.title='VoiceMark 在零样本语音克隆中的水印恢复与来源归属'
    pr.subject='语音水印推理与评测复现实验'
    pr.author='';pr.last_modified_by='';pr.comments=''
    settings=doc.settings.element
    settings.append(el('doNotAutoCompressPictures'))
def cover():
    def line(t,sz,top,ls,bold=True,ft=H):
        p=layout(doc.add_paragraph(),C,ls,top,0)
        tx(p,t,sz,ft,bold)
    line('课 程 实 验 报 告',24,44,38)
    line('VoiceMark 在零样本语音克隆中的',22,63,37)
    line('水印恢复与来源归属',22,2,37)
    line('公开模型复现与录音来源核验实验',15,18,27,False,S)
    line('Interspeech 2025',14,4,23,False,S)
    blank(doc.add_paragraph(),65)
    t=tab(['',''],[3.35,7.95])
    for label,value in [('课程名称','语音识别与合成'),('课程选题','A021　VoiceMark'),('组　　长',os.getenv('VM_LEAD') or '________'),('组　　员',os.getenv('VM_MEMBER') or '________')]:
        tr=t.add_row()
        for i,(cl,w) in enumerate(zip(tr.cells,[3.35,7.95])):
            cl.width=Cm(w)
            pp=layout(cl.paragraphs[0],C,29,3,0)
            tx(pp,label if not i else value,14,H if not i else S)
            if i:
                b=el('tcBorders');b.append(el('bottom',val='single',sz=5,color='000000'))
                cl._tc.get_or_add_tcPr().append(b)
def contents():
    chapter('摘　要',1)
    para('一段语音写入水印后，若只改变采样率，原有语句和时间顺序仍然保留。零样本克隆却会根据另一段文字重新生成声音。本实验考察在原句被替换后，检测器还能否从新语音中读出原来的 16 位编号，并从 100 个候选中找回正确来源。')
    para('从 LibriSpeech 选取 32 位说话人的录音，其中前 8 位用于配对合成。使用同一组水印提示时，F5-TTS 和 MaskGCT 均正确恢复了全部 128 位。CosyVoice-300M 只恢复 64 位，8 条录音均未还原完整编号。将全大写转写改成句首大写并补句号后，CosyVoice 的词错误率由 104.55% 降至 8.33%，正确位数只增加了 2 位。朗读内容的改善没有带来相应的编号恢复。')
    para('在不经过克隆的 4,600 条录音中，检测器读对 73,093/73,600 位，准确率为 99.31%。若要求 16 位全部正确，恢复率降至 95.17%（4,378 条）。把平均分数达到 0.01 作为唯一判据时，所有水印录音都能通过，但另有 1,108 条无水印原音也会通过。')
    para('在每组 100 条的模拟登记库中，要求 16 位完全一致且仅有一条匹配后，原音误收从 1,082 条降至 0 条，正确归属也减少了 123 条。重新分组 30 次，误收每轮均减少。查错项目时，跨项目重号仍会导致误认。')
    k=layout(doc.add_paragraph(),L,21,4,7)
    tx(k,'关键词　',12,H,True);tx(k,'语音水印　零样本语音克隆　来源归属　语音质量',12)
    head('目　录',1)
    for name,no,bk in [('1　研究问题与复现范围',3,2),('2　VoiceMark 的嵌入与检测原理',4,3),('3　实验设计与评价指标',6,4),('4　原句检测与阈值分析',8,5),('5　零样本克隆实验',11,6),('6　音频编辑与重建质量',15,7),('7　录音登记库中的误报与来源核验',18,10),('8　结论与讨论',22,8),('参考文献与实验材料',23,9)]:
        q=layout(doc.add_paragraph(),L,20,0,1)
        q.paragraph_format.tab_stops.add_tab_stop(Cm(15.75),TA.RIGHT,TL.DOTS)
        hyper=el('hyperlink',anchor='sec'+str(bk))
        hyper.append(tx(q,name,12)._r);q._p.append(hyper)
        tx(q,'\t'+str(no),12)
def first():
    chapter('1　研究问题与复现范围',2)
    sub('1.1　零样本克隆中的水印传递')
    para('给一段有声书录音写入编号，再把它交给语音合成器，让同一个声音读出另一句话。如果新句子里也能读出原编号，水印就提供了一条追溯提示录音的线索。这个问题比给音频做一次压缩再检测更难。新句子的词、语速和停顿都可能改变，检测器无法逐段对照原来的波形。')
    fig('flow','图 1　两种克隆过程中的水印传递路径。引自文献 [1] 图 1。',12.25,True)
    para('图 1 中的蓝色箭头经过训练环节，模型有机会从训练语音中学习标记。红色箭头绕开了这一步。本实验沿红色路径进行，固定三种克隆器的参数，只向模型提供提示语音和文字，不额外提供水印编号。')
    sub('1.2　水印存在、编号恢复与来源归属')
    para('以说话人 4507 为例，提示音频长 6.17 秒，要求合成器朗读另一条录音的转写。检查结果时，先看程序是否认为新句中存在水印，再逐位核对编号，最后判断编号在候选库中排第几。前两步有可能给出看似矛盾的答案。')
    table('表 1　同一条水印提示在不同处理路径下的输出',['处理路径','平均存在分数','正确位数','编号完全一致'],[
        ['直接解码','0.907','14 / 16','否'],['F5-TTS 合成','0.818','16 / 16','是'],['CosyVoice 合成','0.880','8 / 16','否'],['MaskGCT 合成','0.843','16 / 16','是']],[5,4,3,4],foot='注　数据取自 4507-16021-0051。平均存在分数为检测器各帧输出的均值。')
    para('CosyVoice 的分数比 F5-TTS 更高，实际却多错了 8 位。下文沿用同一批提示，分别检验编号恢复、来源归属和朗读内容。原论文给出的结果仅作参照，实测值均来自公开权重在本次录音上的输出。')
def theory():
    chapter('2　VoiceMark 的嵌入与检测原理',3)
    sub('2.1　说话人相关特征的选择')
    para('克隆器接到新文本后需要更换语句，同时尽量维持提示者的音色。Li 等人据此选择承载说话人信息的潜在特征作为嵌入位置 [1]。图 2 左侧展示如何写入编号，中间是训练和推理时两条不同的处理路径，右侧负责读回编号。')
    fig('architecture','图 2　VoiceMark 的总体结构。引自文献 [1] 图 2，保留作者的模块和连线。',15.85,True)
    sub('2.2　从量化编码到语音重建')
    para('SpeechTokenizer 将语音编码为一串低维特征，再用八层残差向量量化器逐层表示 [3]。第一层主要携带语音内容，后面七层对前一层未能表示的部分继续量化。图中用黄色和橙色区分两类特征。将后七层称作说话人相关特征，并不意味着每层都只包含音色。')
    para('记八层量化特征为 z₁ 至 z₈。嵌入器保留第一层，只改动第二至第八层。解码器把第一层和修改后的七层相加，再将结果合成为带水印的波形。此时，原句即使没有经过克隆，也已经经历了一次有损重建。')
    para('因此，音质实验额外保存了一份只经 SpeechTokenizer 重建的音频。将它与原音比较，可以看到神经编解码本身带来的变化。再将它与同一句的水印版本配对，才便于分析加入嵌入器后又改变了多少。')
    nextsub('2.3　16 位编号如何进入嵌入器')
    para('论文图 2 以十六进制数 A3F7 为例。把二进制序列从左向右每 4 位分成一组，可得到 1010、0011、1111、0111，对应 A、3、F、7。这样，嵌入器只要处理四个符号，每个符号有 16 种可能取值。')
    fig('embedding','图 3　编号分组与交叉注意力。截取自文献 [1] 图 2 左侧的嵌入模块。',11.7,True)
    para('图 3 下方的查询向量来自说话人相关特征，左侧输入的键和值来自编号。交叉注意力让不同时间位置按各自的查询结果取用编号信息。论文给出的嵌入器为 4 层、单头、256 维的 Transformer 解码器。')
    sub('2.4　解码器输出两类信息')
    side('decoder',5.55,['检测时先重新编码待测语音。解码器结合四个分类标记和说话人相关特征，通过自注意力汇总全句信息。论文给出的结构为 8 层、单头、512 维的 Transformer 编码器。','图 4 上方的绿色方块对应四个符号。每组取概率最大的类别，再转回 4 位二进制数。橙色方块对应逐帧分数，描述某帧同时包含语音和水印的可能性。'],6.22)
    cap('图 4　编号分类与逐帧检测。截取自文献 [1] 图 2 右侧的解码模块。')
    sub('2.5　训练设计对推理的影响')
    para('论文在训练时对部分帧做遮蔽、局部乱序和原音替换，模拟克隆时提示内容被打断的情况。语音活动检测损失使静音和被替换的片段得到较低的目标分数。本次只加载公开模型进行推理，没有训练去掉这些设计的变体，因此不能单凭检测曲线判断某一项训练损失的贡献。')

def experiments():
    chapter('3　实验设计与评价指标',4)
    sub('3.1　样本选择与配对')
    para('主实验从 LibriSpeech 的 test-clean 子集 [4] 中选取 32 条英语录音，每位说话人取一条。筛选时保留 3 至 10 秒的完整句子，入选录音实际时长为 3.03 至 8.96 秒，中位数为 5.42 秒。另从 VCTK 0.92 [5] 的第一支话筒录音中选取 6 位说话人，每人两句，用于跨语料检查。')
    table('表 2　各组录音的来源与用途',['实验组','录音数','说话人数','处理与比较'],[
        ['LibriSpeech 原句','32','32','原音、无水印重建、水印原句'],
        ['VCTK 原句','12','6','相同三种条件及客观音质'],
        ['配对克隆','8','8','每种克隆器各合成 8 对新句'],
        ['编辑实验','8','8','每条录音用四种方法写入水印'],
        ['VCTK 扩展集','2,000','109','直接解码、阈值与时长分析'],
        ['LibriSpeech 扩展集','2,600','41','直接解码与阈值分析']],[4.45,1.85,2.6,7.1],10.5,16,[L,C,C,L],
        '注　克隆与编辑使用 LibriSpeech 小样本的前 8 条。两份扩展清单分别与 VCTK、LibriSpeech 小样本重合 1 条和 32 条，统计时不重复相加。')
    sub('3.2　同一说话人的两次合成')
    para('每条提示对应一条来自其他说话人的目标文本。先用原音合成新句，再用加水印的提示合成同一句话。两次运行的参考文字、目标文字、模型设置和随机种子相同。只把新合成的波形送入检测器，避免把提示中已知的水印带入评分。')
    table('表 3　克隆器及推理条件',['模型','输出采样率','版本与推理参数'],[
        ['F5-TTS Base [6]','24 kHz','1.1.4 版，1200000 检查点，32 步，CFG 为 2'],
        ['CosyVoice [7]','22.05 kHz','300M 模型，关闭文本前端，直接提供英文转写'],
        ['MaskGCT [8]','24 kHz','英语音素，语义扩散 25 步，声学前两层 25、10 步']],[3.9,2.9,9.2],10,16,[L,C,L])
    sub('3.3　运行环境与输出核验')
    para('主实验与 VCTK 扩展集使用 Windows 下的 PyTorch 2.5.1 CPU 版。LibriSpeech 扩展集使用 Linux、NVIDIA A800 和 PyTorch 2.7.1。PESQ 与 STOI 在 Linux 下计算。固定随机种子 2025，按录音编号生成载荷与候选。检测前统一为 16 kHz 单声道，写入 PCM16 后读回并核对文件摘要。')
    nextsub('3.4　比特准确率、整串恢复与错误归属')
    para('设一组有 n 条水印录音，每个编号有 L 位。第 i 条的真实编号与解码编号之间有 dᵢ 位不同，这个差异数就是汉明距离。比特准确率 ACC 衡量全部位中读对的比例。整串恢复率则要求一条录音的所有位都正确。')
    eq=layout(doc.add_paragraph(),L,22,4,7)
    eq.paragraph_format.tab_stops.add_tab_stop(Cm(8),TA.CENTER)
    eq.paragraph_format.tab_stops.add_tab_stop(Cm(15.9),TA.RIGHT)
    tx(eq,'\tACC = 1 − (d₁ + d₂ + … + dₙ) / (n × L)\t（1）',12)
    para('论文的错误归属率 FAR 用于回答另一个问题。给每条语音建立含 100 个编号的候选库，真实编号占 1 个，其余 99 个随机抽取且互不相同。比较解码值与每个候选的汉明距离，选择距离最小者。真实编号即使有个别位读错，也有可能仍然排在第一位。')
    sub('3.5　候选编号并列时的计分方法')
    para('论文没有说明并列时如何选择。本实验给所有最近候选相同的入选概率。如果真实编号与另外 k − 1 个候选并列，记该条的期望归属错误为 1 − 1/k。真实编号未进入最近集合时记 1。最后对所有录音取平均。')
    fig('distances','图 5　录音 2094-142345-0048 经 EnCodec 处理后，100 个候选的距离分布。',14.8)
    table('表 4　同一录音的解码值与两个最近候选',['项目','按四位分组的编号','距解码值的位数'],[
        ['实际解码值','1100　0111　1110　1010','0'],
        ['候选 1，真实编号','1100　0111　1011　1010','2'],
        ['候选 40，干扰编号','1100　0110　1010　1010','2']],[5.2,6.4,4.4])
    para('这条录音的 ACC 为 14/16，整串恢复失败，期望归属错误为 0.5。另外 7 条均能唯一找到真实编号，所以这一组的 FAR 为 0.5/8，即 6.25%。若总选列表中的第一个候选，真实编号固定排在首位就会使结果偏高。')
def direct():
    chapter('4　原句检测与阈值分析',5)
    sub('4.1　两组原始语音的编号恢复率')
    para('LibriSpeech 的 32 条录音共读对 510/512 位。全部错误集中在首条录音 4507-16021-0051。解码器把开头四位 1011 读成了 1110，后面十二位全部正确。VCTK 小样本中的 12 个编号均完整恢复。')
    fig('presence','图 6　44 条原句在三种条件下的检测分数。绿、红虚线对应 0.01 与 0.50。',15.3)
    para('图中每个点是一条录音，纵向轻微错开以显示重叠。LibriSpeech 的水印原句分数介于 0.551 和 0.981 之间，VCTK 则为 0.343 至 0.684。两组在编号恢复上相差不到一个百分点，存在分数却落在不同的区间。')
    table('表 5　按分数阈值统计的通过条数',['语料','输入条件','总数','≥ 0.01','≥ 0.10','≥ 0.50'],threshold_rows,[3.6,3.6,2.2,2.2,2.2,2.2],10.5,15.6,[L,L,C,C,C,C],
        '注　0.01 来自作者在线示例中的第一道判断。本表只对平均分数设置阈值，没有运行示例后续的整套验证流程。')
    para('阈值取 0.01 时，32 条未写入水印的 LibriSpeech 原音中有 15 条通过。若把阈值提高到 0.50，原音误报降为零，却会漏掉 8 条已正确解码的 VCTK 语音。后续计算 ACC 和 FAR 时保留所有带水印样本，不按分数筛选。')
    nextsub('4.2　扩展样本中的检测分数与录音时长')
    para('将 VCTK 扩展到 109 位说话人的 2,000 条录音，直接解码共错 69 位，ACC 为 99.78%。其中 1,971 条整串正确，在 100 个候选中归属错误的期望比例为 0.50%。')
    fig('duration','图 7　左图为阈值与通过比例的关系，右图固定阈值为 0.50，按录音时长分组。',15.8)
    para('把阈值从 0.01 提高到 0.10，原音中通过的录音从 179 条减至 59 条，水印原句仍全部通过。阈值再提高至 0.50，原音全部低于阈值，水印原句也只剩 586 条通过。')
    table('表 6　固定阈值 0.50 时的分组结果',['时长区间（秒）','录音数','通过数','通过比例','整串正确数','错位总数'],duration_rows,[3.8,2.2,2.2,2.5,2.85,2.45],10.5,16,foot='注　分组依据原始录音时长，区间含左端点、不含右端点。整串正确数与错位总数均使用该组全部录音计算。')
    sub('4.3　短录音的低分与漏检')
    para('不足 2 秒的 95 条录音里，只有 9 条达到 0.50，却有 94 条读对了全部 16 位。即使时长达到 4 秒，也只有 51.5% 通过。先按分数筛选，再核对编号，会漏掉许多可正确解码的短句。')
    para('录音长短还可能与说话人、静音占比相关。若要估计时长本身的作用，应对同一条语音改变截取长度，并用独立验证集选择阈值。')
    nextsub('4.4　两种语料的完整编号恢复率')
    para('LibriSpeech 扩展集取自 test-clean 的 2,513 句和 test-other 的 87 句。每句只写入一次水印，随即解码。表 7 的分母包括全部录音，即使存在分数很低，也保留该句的预测结果。')
    table('表 7　两份扩展清单的直接检测结果',['语料','录音数','正确位数','ACC','整串正确','恢复率','FAR'],full_rows,[3,1.65,3.25,1.95,2.25,1.95,1.95],10,16,[L,C,C,C,C,C,C],
        '注　整串恢复要求 16 位完全一致。FAR 表示在 100 个候选中归属错误的期望比例，并列时均匀选择。合计行按录音条数加权。')
    para('全部 507 个错误位分散在 222 条录音里，其中 51 条只错一位。只错一位的编号对 ACC 贡献了 15 个正确位，按整串计分却和完全读错一样，都算一次失败。')
    sub('4.5　原音误报在说话人之间的差异')
    fig('speakers','图 8　阈值为 0.01 时的原音通过率。右图各点表示一位说话人，按通过率从低到高排列。',15.65)
    para('在 41 位 LibriSpeech 说话人中，有 6 人没有一条原音通过，另有 3 人每条都通过。以说话人 8455 为例，71 条原音全部达到 0.01，阈值提高至 0.50 后仍有 36 条通过。这样的集中现象会让少数说话人明显影响小样本的结果。')
    para('若只看全体原音，1,108/4,600 条达到 0.01。这个比例描述单一分数门槛造成的误报，表 7 的 FAR 则以已写入编号的语音为对象。实际选取阈值时，应先将验证集和测试集的说话人分开，再分别统计误报和漏检。')
def clone():
    chapter('5　零样本克隆实验',6)
    sub('5.1　三种克隆器与论文结果的对照')
    para('表 8 每行对应 8 条水印克隆，另有 8 条原音克隆作对照。三种模型共生成 48 条语音。原音提示没有真实编号，计算 ACC 和 FAR 时只统计带水印的 24 条。')
    fig('clone','图 9　论文表 1 与本次实测的比较。左图为 ACC，右图为 FAR。',15.9)
    table('表 8　固定提示和目标句后，三种克隆器的水印恢复结果',['克隆器','正确位数','整串正确','实测 ACC','论文 ACC','实测 FAR','论文 FAR'],clone_rows,[3,2.4,2.15,2.15,2.15,2.1,2.05],10,16,foot='注　论文列来自文献 [1] 表 1。每组的 128 位来自 8 条录音，同一条中的各位共享一次生成过程。')
    sub('5.2　整串成功率的样本不确定性')
    para('F5-TTS 和 MaskGCT 的 8 条语音均完整恢复编号。即使把每位说话人视为一次独立的二项试验，8 次全部成功对应的整串成功率 Wilson 95% 区间仍约为 67.56% 至 100%。区间描述每条录音完整成功的概率，不能拿它与论文的逐位 ACC 直接比较。')
    para('CosyVoice 组只恢复 64/128 位，较论文低 46.4 个百分点。8 条录音都有错位，最少错 6 位，最多错 12 位。没有一条能从 100 个候选中找回真实编号。这个差距分布在所有提示上，删除某一条异常录音也无法解释它。')
    para('另一个细节是说话人 4507 的提示本身读错两位，但 F5-TTS 和 MaskGCT 的合成结果都读对了。这说明原句误码与合成后误码没有简单的逐位对应关系。')
    nextsub('5.3　CosyVoice 误码的对照实验')
    para('对三种克隆器的原音组和水印组共 48 个文件，全部用作者公开的 decode_for_ui 接口重新解码。两个实现给出的编号逐条相同。至少在这批文件中，评测程序读取位序的方式没有造成结果分歧。')
    sub('5.3.1　单独检查采样率转换')
    para('CosyVoice 的输出采样率为 22.05 kHz。为检验这一环节，把 8 条带水印的提示单独转换为 22.05 kHz 的 PCM16 文件，再沿作者的读取路径转回 16 kHz。最终读对 126 位，和未转换时相同。这一操作没有重现 64 位的结果，但它也没有覆盖合成器内部的特征提取和重建。')
    fig('errors','图 10　CosyVoice 在两种文本输入下的错位分布。着色格代表错误位，行末标出错位数。',15.9)
    sub('5.3.2　改变文本输入后的逐位比较')
    para('进一步保持参考录音、编号、目标词和合成种子不变，只将提示文本和目标文本改成句首大写并补上句号。图 10 左右两图按原清单的说话人顺序排列。两轮中，4507、2094、8555 和 1995 各少错一位，2300 多错两位，另外三人的错位数相同。')
    table('表 9　说话人 1995 的两次 CosyVoice 合成',['条件','16 位编号','错误位数','整串判定'],[
        ['写入的真实值','1000　0100　0101　1100','—','—'],['首轮解码','1011　1011　1010　1001','12','错误'],['调整后解码','1011　1010　1010　0100','11','错误']],[4.3,6.55,2.6,2.55])
    para('调整后总计读对 66/128 位，8 条中仍没有一条完全正确。说话人 1995 的两条录音只相差一个正确位，但自动转写与目标句之间的差距已明显缩小，见表 10。')
    nextsub('5.4　朗读内容与编号恢复是否同步')
    para('首轮合成沿用 LibriSpeech 原始转写，文字全部大写，句末没有标点。为核实编号完全正确的语音是否也读对了目标句，使用 Whisper base.en [9] 对原音提示组、水印提示组及补充实验的全部输出做英文转写。')
    table('表 10　说话人 1995 的目标句和自动转写节选',['记录','文本'],[
        ['目标句','I am afraid there are no signs here said he.'],
        ['F5-TTS 首轮',"I am Afriath’s TR on Osajian S4G."],
        ['F5-TTS 调整后','I am afraid there are no signs here said he.'],
        ['CosyVoice 首轮','I am of ride a rear end, no sense creep.'],
        ['CosyVoice 调整后','I’m afraid there are no signs here,” said he.']],[4.2,11.8],11,16,[L,L],
        '注　表中使用带水印提示。保留自动转写中的词形和标点，目标句按调整后的格式显示。录音编号为 1995-1836-0000。')
    para('对参考文字和识别结果统一大小写，去掉撇号和标点。将替换、插入和删除次数相加，除以 8 个目标句的总词数 132，得到词错误率 WER。由于插入次数可以多于参考词数，WER 有可能超过 100%。自动转写也会出错，计数包含合成与识别两个环节的影响。')
    fig('words','图 11　带水印提示组按说话人统计的词编辑次数，横轴为说话人编号。',14.9)
    para('F5-TTS 水印组的词编辑总数由 143 降到 2，水印始终是 128 位全部正确。CosyVoice 从 138 降到 11，编号仍有 62 位错误。两种模型的朗读都改善了，水印表现却各自接近首轮水平。大小写和句号同时变化，无法分离两者的贡献。')
    nextsub('5.5　合成前后的说话人相似度')
    para('用 CosyVoice 前端采用的 CAMPPlus 提取说话人向量，逐一计算合成语音与 8 条原始提示的余弦相似度。若得分最高者是对应的提示者，记一次最近匹配正确。')
    table('表 11　水印克隆的文本与说话人特征',['克隆器','文本输入','词错误率','本人均值','其余人均值','最近匹配'],aud_rows,[3.3,2.3,2.6,2.4,2.8,2.6],10.5,15.6,foot='注　本人均值针对对应的原始提示，其余人均值取每条合成语音与另外七条提示的相似度再求平均。CAMPPlus 与 CosyVoice 共享技术来源，不能替代独立听评。')
    para('调整文本后，CosyVoice 的 8 条新句都与对应提示最相似，水印却没有一条完整恢复。由此可见，合成语音仍保留足以区分这 8 位说话人的特征，但这些信息不足以还原编号。')
    sub('5.6　同一批提示中的基线比较')
    table('表 12　四种水印方案的克隆结果',['克隆器','水印方法','返回载荷','正确位数','整串正确','FAR'],base_rows,[3.15,3.05,2.35,2.65,2.35,2.45],10.5,13.5 if usemask else 15,
        foot='注　Timbre 的公开模型仅接受 10 位，取相同编号的前 10 位。WavMark 未返回载荷时，整串记失败，比特和 FAR 留空。'+('' if usemask else '本版只列出已完成四种方法对照的克隆器。'))
    para('Timbre 在 F5-TTS 上读对 77/80 位，明显高于原文的 53.9%。10 位编号只有 1,024 种取值，16 位则有 65,536 种。候选数同为 100 时，两者的候选密度差别很大。表 12 同时给出位数和归属结果，避免仅按百分比排序。')

def editing():
    chapter('6　音频编辑与重建质量',7)
    sub('6.1　常见音频编辑对水印的影响')
    para('编辑实验保留原句内容。8 条提示各有四种水印版本，分别在图 12 所列的 10 种条件下测试，共得到 320 条记录。另保留 8 条未加水印的 EnCodec 重建用于音质比较。')
    fig('edits','图 12　四种水印方案在十种条件下的 ACC。末列短横线表示未解出载荷。',14.65)
    table('表 13　按论文表 1 的条件汇总 VoiceMark 结果',['编辑方式','正确位数','实测 ACC','论文 ACC','实测 FAR','论文 FAR'],edit_rows,[3.6,2.75,2.4,2.4,2.4,2.45],10.5,15.7,foot='注　振幅组包含 1.2 倍和 0.8 倍，滤波组包含 5 kHz 低通、500 Hz 高通及 300 至 8,000 Hz 带通。组内各条件等权。同一录音多次处理不会增加独立说话人数。')
    para('重采样先从 16 kHz 转为 32 kHz 再转回。白噪声标准差为 0.001，MP3 使用 FFmpeg 的 128 kbps 设置。EnCodec 使用 24 kHz 单声道模型，目标码率为 6 kbps。参数参照 AudioCraft 实现，编解码后端及落盘量化与论文可能有差异。')
    para('经 EnCodec 处理后，VoiceMark 的 8 个错位分布在 5 条录音中。虽然 ACC 达到 93.75%，高于同组 AudioSeal 的 64.06%，但若要求编号逐位一致，实际只有 3/8 条符合要求。')
    nextsub('6.2　从无水印重建中分离音质变化')
    para('客观音质的参考信号必须与待测信号朗读同一句话。把原音与各方法输出按共同长度截齐，在 16 kHz 下计算宽带 PESQ、去均值的尺度不变信噪比 SI-SNR 和非扩展版 STOI。32 条 LibriSpeech 和 12 条 VCTK 各有四种输出，共形成 176 对记录。')
    table('表 14　两组原句的客观音质均值',['语料','处理方法','PESQ','SI-SNR（dB）','STOI'],qrows,[3.3,4.6,2.3,3.4,2.4],10.5,15.5,foot='注　每行先对每条语音分别计算，再在同一语料内取算术平均。SpeechTokenizer 一行仅做无水印重建。')
    fig('quality','图 13　逐句差值为 VoiceMark 减无水印重建。每个点代表一句，黑短线为组内均值。',15.75)
    para('44 条录音的 PESQ 和 STOI 差值全部为负。LibriSpeech 的 PESQ 平均降低 0.509，VCTK 降低 0.435。STOI 的平均降幅分别为 0.0119 和 0.0095。从图 13 可以看出，这两个均值的下降并非由几条极端样本单独造成。')
    para('SI-SNR 却有 32 条上升、12 条下降。它比较波形在允许整体缩放后的残差，与感知质量和可懂度的计算依据不同。只报告这一项容易得出相反的印象。论文表 3 给出 VoiceMark 的 PESQ 为 2.20，落在本次两组均值之间，但这不足以说明两次实验的语料与质量分布一致。')
    nextsub('6.3　同一句语音的梅尔频谱')
    side('spectrogram',7.1,['论文用五幅频谱比较原音及四种加水印方法，图顶色带表示逐帧水印分数。红框是作者在示例中标出的局部差异。','本次选择清单第一条 4507-16021-0051。五路信号均截取前 98,720 个采样点，共 6.17 秒。各图共用一个能量基准，避免单独拉伸颜色掩盖强弱差异。'],7.65)
    cap('图 14　论文中的频谱示例。引自文献 [1] 图 3，红框和色带为原图标记。')
    fig('mel','图 15　本次实测的五路梅尔频谱。横轴为时间，每行的频率自下而上升高。',14.85)
    para('图 15 采用 80 个梅尔频带、25 ms 窗长和 10 ms 帧移。颜色覆盖五路信号共同峰值以下 80 dB 的范围。原音在若干停顿处能量较低，重建后这些位置的背景颜色发生变化。录音和作者示例不同，不能把两个图中横向位置相同的区域当作同一个音节。')
    para('用同一 VoiceMark 检测器读图 15 的五路信号，平均分数依次为 0.077、0.052、0.283、0.422 和 0.907。最高分对应 VoiceMark，但它还有两位读错。频谱能帮助定位差异，单凭颜色不能判断这些差异是否可听，也不能证明编号正确。')
def applied():
    chapter('7　录音登记库中的误报与来源核验',10)
    sub('7.1　未加水印的录音为什么会过线')
    para('设想一家配音工作室按项目登记参考音，收到一段待审语音时，先判断是否需要人工核对来源。把无水印原音送去核查会增加工作量，把它归给某个配音演员还会造成误指。论文的候选归属实验把真编号放在候选库里 [1]。工作室还会收到没有登记水印的录音，系统必须能回答“没有可靠匹配”。')
    small('例如 LibriSpeech 的 8455-210777-0039。原音没有写入编号，分数却达到 0.828，光靠 0.50 门槛会放行。它读出的编号与同组最近记录相差 3 位。反过来，VCTK 的 p308_391 写入了水印，分数只有 0.120，16 位却全部读对。两个例子分别取自高分原音与低分匹配样本，用来说明已有分布中的边界情况。')
    sub('7.2　固定音频和解码器，只改变判定规则')
    small('使用第 4 章的 4,600 对原音及水印音，每对来自同一条录音。冻结模型输出，逐条重放决策。0.01 取自公开演示程序 app.py 的检测门槛 [2]，0.50 是本组设置的对照值。各语料内原音与水印音的分母相同。')
    fig('gate','图 16　两套语料中原音与水印音的通过率。圆点标出门槛为 0.50 时的读数。',15.45)
    table('表 15　整句分数筛查的误收与漏检（条）',['语料','每类样本','误收 0.01','误收 0.50','漏检 0.50','漏检但全对'],[
        ['LibriSpeech','2,600','929','92','201','196'],['VCTK','2,000','179','0','1,414','1,399'],['合计','4,600','1,108','92','1,615','1,595']],[3.26,2.23,2.53,2.51,2.49,2.98],10.4,15)
    small('0.01 时两套语料都没有漏检，但误收涉及 150 位说话人中的 92 位。把门槛提高到 0.50 后，漏掉的 1,615 条中有 1,595 条编号其实完全正确。VCTK 的落差更大。门槛调高减少了误报，同时也丢掉了大量可用的编号。')

    nextsub('7.3　增加登记表核对，允许系统拒绝归属')
    para('原音也会得到一串 16 位的预测。分数只反映整句检测响应，无法判断这串数字能否匹配某一条登记记录。')
    small('先重放作者程序的完整判据 [2]。对分数达到 0.01 的录音，将读数与预设编号各分成四段，每段 4 位。对应段转为整数后取差的绝对值，四段相加。最小值小于 10 就返回首个最近编号。沿用其 10 个预设编号，误收 483 条原音，其中 LibriSpeech 占 416 条、VCTK 占 67 条。只接收唯一全匹配后剩 1 条。两次共用同一批负样本，这个实验不估计水印召回率。')
    small('再按两套语料的清单顺序，每 100 条建一张表，共 46 张。表中保存实际写入的编号，保留重号。原音和水印音查询同一表，决策不使用正确行号。表 16 的第三行沿用作者判据，只替换候选表。')
    small('本组保留 0.01 门槛，再统计相差的位数。严格规则要求唯一全匹配，放宽规则允许相差一位，仍要求最近记录唯一。其余转人工复核。')
    fig('decision','图 17　两个分数门槛与两种核对规则的代价。两幅图横轴刻度不同。',15.1)
    table('表 16　从有无水印到来源核验的对照结果（条）',['判据','误收原音','水印通过','正确来源','错误来源','拒绝水印'],[
        ['分数 ≥ 0.01','1,108','4,600','—','—','0'],['分数 ≥ 0.50','92','2,985','—','—','1,615'],
        ['作者匹配规则','1,082','4,600','4,491','109','0'],
        ['唯一全匹配','0','4,368','4,368','0','232'],['容许错 1 位','21','4,424','4,417','7','176']],[3.55,2.49,2.49,2.49,2.49,2.49],10.5,15,foot='注　前两行仅筛查有无水印，不判来源。后三行水印通过数为正确来源与错误来源之和。')
    small('同一批登记表上，严格规则把水印音的错误归属从 109 条降至 0 条，正确归属也减少了 123 条。拒绝的 232 条中，222 条有错位，另 10 条虽读对但同组有重号。放宽一位可多认对 49 条，同时新增 21 条原音误收和 7 条错误归属。')

    nextsub('7.4　更换登记表与克隆器后，改进还能保留吗')
    small('原音误收能下降，是因为固定分组中 1,108 条过线的原音都无法在本组精确匹配。它们与最近编号相差 1 位、2 位和至少 3 位的分别有 22、198 和 888 条。把其中 1 位的近邻也接收，就会放进 21 条原音，剩下 1 条因并列被拒绝。')
    small('为检查这个结果是否碰巧来自某次分组，在各语料内用种子 2025 至 2054 分别重排清单，再按 100 条建表。原音、水印音和登记编号始终成对移动。以下报告 30 次计数的范围，不把重复分组视为更多独立样本。')
    table('表 17　重新分组 30 次的最小值和最大值（条）',['判据','误收原音','正确来源','错误来源','拒绝水印'],[
        ['唯一全匹配','0–6','4,364–4,377','0–2','223–236'],['容许错 1 位','17–37','4,415–4,427','2–9','166–181']],[3.8,2.62,3.76,2.85,2.97],10.5,16)
    small('16 位编号只有 65,536 种可能，换库后会有偶然匹配。因此，固定分组的零误收不能推广到任意登记库。表 17 假定已知所属项目。第 7.7 节另测查错项目的后果，未做全库检索。')
    table('表 18　8 条登记提示下的克隆结果。每个模型另有 8 条无水印提示作对照',['克隆条件','无水印过线','核对后误收','水印过线','核对后认对'],[
        ['F5-TTS','3 / 8','0 / 8','8 / 8','8 / 8'],['MaskGCT','4 / 8','0 / 8','8 / 8','8 / 8'],['CosyVoice','2 / 8','0 / 8','8 / 8','0 / 8'],['CosyVoice 调整句式','3 / 8','0 / 8','8 / 8','0 / 8']],[4.8,2.8,2.8,2.55,3.05],10.4,15,foot='注　过线取 0.01。此表只查 8 个编号，采用唯一全匹配。句式组是同一批提示的补充对照。')
    small('对说话人 1995，CosyVoice 的新句得分 0.706，只读对 4 位。调整文本后得分 0.651，仍只对 5 位。两次都被拒绝。这一改动能降低误指风险，却不能修复克隆中已丢失的编号。')
    sub('7.5　把判据用于新录音')
    small('在演示的“上传录音”页输入 WAV 和 16 位编号，服务写入后保存为 PCM16，再从文件回读。也可只检测一段未知录音。填写 VoiceMark 登记表后，只有通过严格规则才显示匹配行号。')
    small('用同一段 5 秒样音和编号 1000010001011100 测试接口。VoiceMark、AudioSeal 和 WavMark 的写入回读、独立检测均为 16/16。这里只验证流程可运行，模型间性能差异见第 5、6 章。')

    nextsub('7.6　分开检验近似匹配与并列处理')
    small('回到第 18 页的无水印录音 8455-210777-0039。它的分数为 0.828，读数分成四段后为（2，10，7，1）。在 LibriSpeech 第 14 张表中，第 65 行录音 8230-279154-0004 的编号为（3，10，6，5）。两者有 3 位不同，但四段数值的绝对差之和为 1 + 0 + 1 + 4 = 6，小于 10。公开演示的规则会返回这条记录，严格规则则拒绝归属。')
    small('保持模型输出、0.01 门槛和 46 张登记表不变。我们分别改变允许的距离和并列时的处理方式，观察哪一步减少了误认。距离为零表示 16 位完全一致。')
    table('表 19　固定分组下两项判定条件的独立作用（条）',
          ['距离条件','并列时','误收原音','正确归属','错误归属','转复核'],ablation_rows,
          [3.12,2.54,2.65,2.65,2.61,2.43],10.5,16,
          foot='注　误收原音的分母为 4,600 条无水印录音。后三列合计为 4,600 条带水印录音。')
    small('只拒绝并列，仍有 836 条原音被认领。要求完全一致后，固定分组中原音误收降至 0，但同一编号可能对应多条录音。遇到重号仍选首行，会把 5 条水印音归错。再要求编号唯一，系统把 10 条重号录音交给人工复核，其中 5 条原本认对，另 5 条原本认错。')
    sub('7.7　查错项目时还能否识别来源')
    small('若工作人员选错项目，正确记录就不在候选表中。我们让每条水印音查询同语料的下一张登记表，末表回到首表。录音互不重叠，编号允许重复。此时任何自动认领都记为误认。再按第 7.4 节的 30 个种子重排，每轮用同一组表比较两种规则。')
    table('表 20　30 次配对重排的计数范围（每行各用 4,600 条录音）',
          ['查询条件与指标','公开演示规则','唯一全匹配','逐轮减少量'],paired_rows,
          [6.1,3.35,3.05,3.5],10.5,16,
          foot='注　最后一列先在同一轮内相减，再取 30 轮的范围。前三行减少是收益，末行减少是代价。')
    small('按最初的固定顺序查错项目，误认由 4,519 条降至 10 条。这 10 条的水印均读对了，却与其他项目的编号恰好相同。30 次重排后仍有 2 至 11 条误认。因此，核验前应先确认项目范围。若无法确定登记表，单凭 16 位编号不足以证明录音归属。')
    note('复核路径　运行 python -B code/paired_rules.py。逐轮结果见 results/registry/paired_seeds.csv，案例和差值见同目录的 paired_rules.json。')

def ending():
    chapter('8　结论与讨论',8)
    sub('8.1　克隆器之间的差异')
    para('在相同的 8 条提示上，F5-TTS 与 MaskGCT 合成的新句均保留了完整的 VoiceMark 编号。CosyVoice-300M 产生了不同结果，128 位中只读对 64 位。由于三者共用相同的提示和目标句，提示的选择本身不足以解释模型间的差异。')
    para('原论文报告三种克隆器的 ACC 均超过 95% [1]。本次观察到的差异使这一结论无法在当前配置下重现。即使两种克隆器在 8 条录音中均未出现错误，也没有足够样本估计它们在更大语料上的稳定性。')
    sub('8.2　对失败样本的解释')
    para('对说话人 1995，首轮 CosyVoice 合成的句子在 10 个目标词上发生 8 次词编辑。调整文本后只剩 2 次，编号却仍错 11 位。对于这条录音，朗读是否接近目标句并不能解释编号是否恢复。对其余录音的逐位分析也给出了相近的观察。')
    para('作者解码接口复核和采样率往返试验排查了两个具体环节。仍需对照的因素包括克隆器检查点、文本前端和提示预处理。下一步可对同一批提示只改变其中一项设置，再比较输出编号与说话人相似度。直接更换语料和模型版本会使变化难以归因。')
    small('表 19 分开检验了两步改动。精确匹配减少近似编号误收，拒绝并列避免按行序认领。表 20 表明，查错项目时即使编号读对也会撞号。来源核验仍需项目记录和人工复核。')
    sub('8.3　实验范围和证据限制')
    table('表 21　论文主要实验与本次完成范围',['原论文内容','本次可核验的材料'],[
        ['表 1　克隆与编辑','VoiceMark 三种克隆器、四种水印的音频编辑及已完成的基线对照。采用独立样本，未按作者原清单全量评测。'],
        ['表 2　训练消融','仅有完整模型的 CosyVoice 结果。未获得三种消融权重，本次没有重新训练。'],
        ['表 3　客观与主观质量','保存 176 对客观指标。已准备随机听评材料，尚无 15 名听众的有效评分，SMOS 留空。'],
        ['图 3　频谱示例','保存五路同句录音及绘图参数。使用本次独立选取的语音。']],[4.9,11.1],10.5,16,[L,L])
    para('本实验使用作者公开仓库 [2] 的 a22fdf3 版本。检查点的 epoch 字段为 46，论文写明训练 30 轮。两者的对应关系尚不清楚，无法确认这份权重与论文表格使用的权重完全相同。本文结论限于公开模型的推理与评测。')
def refs():
    chapter('参考文献与实验材料',9)
    entries=[
    ('LI H, WU Z, XIE X, et al. VoiceMark: Zero-Shot Voice Cloning-Resistant Watermarking Approach Leveraging Speaker-Specific Latents [C]//Interspeech 2025. 2025: 5108–5112. ','DOI 10.21437/Interspeech.2025-575','https://www.isca-archive.org/interspeech_2025/li25g_interspeech.pdf'),
    ('LI H. VoiceMark: Public inference code and checkpoint [CP/OL]. Hugging Face Spaces. ','Revision a22fdf3','https://huggingface.co/spaces/haiyunli/VoiceMark/tree/a22fdf3a853d75ef0b7ca0096c90a5cd8ffef274'),
    ('ZHANG X, ZHANG D, LI S, et al. SpeechTokenizer: Unified Speech Tokenizer for Speech Large Language Models [EB/OL]. 2023. ','arXiv:2308.16692','https://arxiv.org/abs/2308.16692'),
    ('PANAYOTOV V, CHEN G, POVEY D, et al. LibriSpeech: An ASR Corpus Based on Public Domain Audio Books [C]//ICASSP. 2015. ','OpenSLR 12','https://www.openslr.org/12/'),
    ('YAMAGISHI J, VEAUX C, MACDONALD K. CSTR VCTK Corpus, version 0.92 [DS/OL]. University of Edinburgh, 2019. ','Edinburgh DataShare','https://datashare.ed.ac.uk/handle/10283/3443'),
    ('CHEN Y, NIU Z, MA Z, et al. F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching [EB/OL]. 2024. ','arXiv:2410.06885','https://arxiv.org/abs/2410.06885'),
    ('DU Z, CHEN Q, ZHANG S, et al. CosyVoice: A Scalable Multilingual Zero-shot Text-to-speech Synthesizer Based on Supervised Semantic Tokens [EB/OL]. 2024. ','arXiv:2407.05407','https://arxiv.org/abs/2407.05407'),
    ('WANG Y, ZHAN H, LIU L, et al. MaskGCT: Zero-Shot Text-to-Speech with Masked Generative Codec Transformer [C]//ICLR. 2025. ','Amphion MaskGCT','https://huggingface.co/amphion/MaskGCT'),
    ('RADFORD A, KIM J W, XU T, et al. Robust Speech Recognition via Large-Scale Weak Supervision [C]//ICML. 2023. ','Whisper','https://github.com/openai/whisper')]
    for j,(text,label,url) in enumerate(entries,1):
        p=layout(doc.add_paragraph(),L,15.2,0,4,-22)
        p.paragraph_format.left_indent=Pt(22)
        tx(p,'['+str(j)+']   '+text,10.5)
        link(p,label,url)
    p=layout(doc.add_paragraph(),L,16,3,7)
    tx(p,'基线代码与编辑实现　',10.5,H)
    for lab,url in [('AudioSeal','https://github.com/facebookresearch/audioseal'),('Timbre','https://github.com/TimbreWatermarking/TimbreWatermarking'),('WavMark','https://github.com/wavmark/wavmark'),('AudioCraft','https://github.com/facebookresearch/audiocraft')]:
        link(p,lab,url);tx(p,'　',10.5)
    sub('实验材料索引')
    table(None,['提交包内的文件','用途'],[
        ['results/predictions.csv','按录音、条件和方法核对真实编号与预测值'],
        ['results/paper_comparison.csv','按原论文表号查找论文值、实测值和缺项说明'],
        ['results/quality.csv','核对 44 条原句和四种方法的配对音质指标'],
        ['results/scale_snapshot.csv','核对扩展样本编号、错位数及原音分数'],
        ['results/registry/','复核第 7 章逐条判定、规则对照与错项目实验'],['code/live.py、README.md','启动网页推理，按指南复核实验']],[7.1,8.9],10.5,15.5,[L,L])
    n=d['scale']['overall']
    note('两份清单共含 '+str(n['n'])+' 条直接检测记录。扩展集逐句保存原音和水印音频的摘要、检测分数及预测编号。扩展集的音源与抽样见 code/SCALE.md。')
    note('设备核验见 results/gpu_check.json。取 4 条 VCTK 录音在 A800 上复跑，原音与带水印语音的解码编号都与 CPU 一致。分数存在浮点差异，未将复跑结果重复计入表 7。')
    note('图 1 至图 4 及图 14 取自文献 [1]，其中图 3 和图 4 为局部放大。其余图均用 Matplotlib 绘制。LibriSpeech 与 VCTK 按 CC BY 4.0 署名，录音经过重采样、重建、加水印或合成处理。')
def make(runs,dest):
    global ablation_rows,paired_rows
    proof=read(runs.parent/'registry/paired_rules.json')
    assert proof['repeats']==30 and proof['banks']==46 and proof['pairs']==4600
    assert proof['fixed_outside_strict_same_code']==10
    assert proof['case']['candidate_id']=='8230-279154-0004' and proof['case']['group_deltas']==[1,0,1,4]
    assert proof['lower_error_counts']==dict(clean_fp=30,wrong=30,outside_fp=30)
    assert proof['ranges']['unique_exact_correct'][1]<proof['ranges']['original_correct'][0]
    ablation_rows=[]
    for key,cond,tie,expected in [
        ('original','小于 10','取首行',[1082,4491,109,0,4519]),
        ('no_ties','小于 10','转复核',[836,4476,75,49,3501]),
        ('exact_first','等于 0','取首行',[0,4373,5,222,10]),
        ('unique_exact','等于 0','转复核',[0,4368,0,232,10])]:
        n=[proof['fixed'][key][k] for k in ('clean_fp','correct','wrong','defer','outside_fp')]
        assert n==expected
        ablation_rows.append([cond,tie]+[f'{v:,}' for v in n[:4]])
    def limits(rule,metric):
        lo,hi=proof['ranges'][rule+'_'+metric]
        return f'{lo:,}–{hi:,}'
    import csv
    with (runs.parent/'registry/paired_seeds.csv').open(encoding='utf-8-sig') as fp:
        paired=list(csv.DictReader(fp))
    assert [int(r['seed']) for r in paired]==list(range(2025,2055))
    def reduction(k):
        delta=[int(r['original_'+k])-int(r['unique_exact_'+k]) for r in paired]
        assert min(delta)>0
        return f'{min(delta):,}–{max(delta):,}'
    paired_rows=[[label,limits('original',k),limits('unique_exact',k),reduction(k)] for label,k in [
        ('本项目无水印原音误收','clean_fp'),
        ('本项目水印音归错记录','wrong'),
        ('跨项目水印音误认','outside_fp'),
        ('本项目水印音正确归属','correct')]]
    app=read(runs.parent/'registry/app_rules.json')['all']
    assert (app['neg_public10'],app['neg_exact10'],app['clean_fp'],app['marked_ok'],app['marked_wrong'])==(483,1,1082,4491,109)
    replay=read(runs.parent/'registry/summary.json')
    assert replay['primary']['metrics']['exact']==dict(ok=4368,miss=232,wrong=0,fp=0)
    assert replay['primary']['metrics']['one']==dict(ok=4417,miss=176,wrong=7,fp=21)
    assert replay['shuffle_min_median_max']['one_miss']==[166,173.0,181]
    assert all(x['detect']['correct']==x['embed']['correct']==16 for x in read(runs.parent/'live_check.json')['runs'].values())
    global art,charts,d,full_rows,threshold_rows,duration_rows,clone_rows,base_rows,edit_rows,qrows,aud_rows,usemask
    art=P/'configs/paper_art';charts=P/'configs/report_graphs'
    d=read(runs/'summary.json')
    paper=read(P/'configs/paper_targets.json')['table1']['VoiceMark']
    assert d['final'] and d['n']==8 and d['base']['n']==32 and d['vctk']['n']==12
    assert d['base']['correct']==510 and d['textchecks']['CosyVoice']['correct']==66
    check=read(runs/'official_check.json')
    assert sum(i['correct'] for i in check['resample22050'])==126
    for k in ('f5_8','cosy8','mask8'):
        a=read_jsonl(runs/k/'results.jsonl')
        b={(u['id'],u['positive']):u for u in check[k]}
        assert len(a)==len(b)==16
        assert all(x['prediction']==b[x['id'],x['positive']]['prediction'] and x['audio_sha256']==b[x['id'],x['positive']]['sha256'] for x in a)
    rr=read_jsonl(runs/'scale_snapshot.jsonl')
    assert stats(rr,4600)==d['scale']['overall']
    v=rr[:2000];libri=rr[2000:]
    assert len(v)==2000 and len(libri)==2600
    full_rows=[]
    for key,name,g,tag,n_overlap in [('vctk','VCTK',v,'vctk12',1),('libri','LibriSpeech',libri,'libri32',32),('overall','合计',rr,None,None)]:
        if tag:
            idx=read_jsonl(runs.parent/'scale/data'/(key+'.jsonl'))
            assert len(g)==len(idx)
            for i,x in enumerate(g):
                assert x['corpus']==key
                validate(idx[i],x,i)
            overlap=set(x['input_sha256']for x in g)&set(x['audio_sha256']for x in read(runs/(tag+'/protocol.json'))['manifest'])
            assert len(overlap)==n_overlap
        z=stats(g,len(g)); assert z==d['scale'][key]
        full_rows.append([name,format(len(g),','),f"{z['correct']:,}/{16*len(g):,}",pct(z['bit_acc']),format(z['exact'],','),pct(z['exact']/len(g)),pct(z['far_expected'])])
    assert [sum(x['clean_score']>=t for x in v)for t in (.01,.1,.5)]==[179,59,0]
    assert [sum(x['score']>=t for x in v)for t in (.01,.1,.5)]==[2000,2000,586]
    assert sum(x['bit_errors']==1 for x in rr)==51
    assert sum(x['bit_errors'] for x in rr)==507 and sum(x['message_exact'] for x in rr)==4378
    assert sum(x['clean_score']>=.01 for x in rr)==1108 and all(x['score']>=.01 for x in rr)
    groups=[[r['clean_score'] for r in libri if r['speaker']==speaker] for speaker in set(r['speaker']for r in libri)]
    assert sum(max(g)<.01 for g in groups)==6 and sum(min(g)>=.01 for g in groups)==3
    ex=[r for r in libri if r['speaker']=='8455']
    assert len(ex)==71 and min(x['clean_score'] for x in ex)>=.01 and sum(x['clean_score']>=.5 for x in ex)==36
    proof=read(runs/'gpu_check.json')
    assert len(proof['pairs'])==4 and proof['libri']==d['scale']['libri']
    meta=read_jsonl(runs.parent/'scale/data/vctk.jsonl')
    duration_rows=[]
    for label,lo,hi in [('不足 2',0,2),('2 至 3',2,3),('3 至 4',3,4),('4 及以上',4,100),('合计',0,100)]:
        g=[x for x,y in zip(v,meta) if lo<=y['duration']<hi]
        passed=sum(x['score']>=.5 for x in g)
        duration_rows.append([label,f'{len(g):,}',passed,f'{passed/len(g):.1%}',f"{sum(x['message_exact'] for x in g):,}",sum(x['bit_errors']for x in g)])
    assert duration_rows[-1][-2:]==['1,971',69]
    threshold_rows=[]
    for k,label in [('libri32','LibriSpeech'),('vctk12','VCTK')]:
        for cond,name in [('original','原音'),('codec_reconstruction','无水印重建'),('wm_identity','水印原句')]:
            records=[x['presence_score']for x in read_jsonl(runs/k/'results.jsonl') if x['condition']==cond]
            threshold_rows.append([label,name,len(records)]+[sum(x>=t for x in records) for t in (.01,.1,.5)])
    clone_rows=[];base_rows=[];edit_rows=[];qrows=[];aud_rows=[]
    tabledata=d['table'];usemask='mask' in tabledata['VoiceMark']
    for name,tag,count in [('F5-TTS','f5',128),('CosyVoice','cosy',64),('MaskGCT','mask',128)]:
        z=d['clone'] if tag=='f5' else d['extra'][name]
        a,b=paper[name]
        assert z['correct']==count
        clone_rows.append([name,str(count)+'/128',str(z['exact'])+'/8',pct(z['bit_acc']),pct(a),pct(z['far_expected']),pct(b)])
        for key,text in [('upper','原格式'),('sentence','调整后')]:
            v=d['audits'][key].get(name+' 水印提示')
            if v:
                assert v['words']==132
                aud_rows.append([name,text,pct(v['edits']/v['words']),f"{v['cosine']:.3f}",f"{v['others']:.3f}",str(v['top1'])+'/8'])
        if tag not in tabledata['VoiceMark']:continue
        for m in ('VoiceMark','AudioSeal','Timbre','WavMark'):
            a=tabledata[m][tag]
            pair=str(a['correct'])+'/'+str(a['bits']) if a['decoded']==8 else '—'
            base_rows.append([name,m,str(a['decoded'])+'/8',pair,str(a['exact'])+'/8',pct(a['far_expected'])])
    for nm,key,terms in [('未编辑','identity',['identity']),('重采样','resample',['resample']),('振幅','amplitude',['boost','duck']),('滤波','filter',['high','low','band']),('白噪声','white',['white']),('MP3','mp3',['mp3']),('EnCodec','encodec',['encodec'])]:
        v=[tabledata['VoiceMark'][key1] for key1 in terms]
        a,b=paper.get(key,(None,None))
        edit_rows.append([nm,str(sum(x['correct']for x in v))+'/'+str(sum(x['bits']for x in v)),pct(statistics.mean(x['bit_acc']for x in v)),pct(a),pct(statistics.mean(x['far_expected']for x in v)),pct(b)])
    for k,nm in [('libri32','LibriSpeech'),('vctk12','VCTK')]:
        pts=read(runs/('full_'+k+'.json'))['rows']
        for name in ('AudioSeal','EnCodec','SpeechTokenizer','VoiceMark'):
            numbers=d['qa'][k][name]
            for metric,z in zip(['pesq','si_snr_db','stoi'],numbers):
                assert abs(statistics.mean(x[metric] for x in pts if x['method']==name)-z)<1e-6
            qrows.append([nm,name]+[f'{z:.3f}'for z in numbers])
    assert len(qrows)==8 and len(base_rows) in (8,12)
    initialize();cover();contents();first();theory();experiments();direct();clone();editing();applied();ending();refs()
    dest.parent.mkdir(exist_ok=True,parents=True)
    doc.core_properties.author='VoiceMark A021'
    doc.save(dest)
    print(dest,len(doc.inline_shapes),'images,',len(doc.tables),'tables incl. layout,',len(base_rows),'baseline rows')
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Enable Python assertions')
    p=argparse.ArgumentParser()
    p.add_argument('runs',type=Path);p.add_argument('docx',type=Path)
    a=p.parse_args();make(a.runs,a.docx)
