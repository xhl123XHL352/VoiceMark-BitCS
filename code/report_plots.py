"""Rebuild report plots directly from paired results. Python 3.10+, matplotlib 3.9, numpy 1.26."""
from pathlib import Path
import os,json,base64,sys
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt, font_manager as fm
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.ticker import MultipleLocator
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.font_manager import FontProperties
from statistics import mean
from vmkit.common import read_jsonl
P=Path(__file__).resolve().parent
for key,f in [('VM_LATIN','times.ttf'),('VM_SONG','simsun.ttc')]:
    font=Path(os.environ.get(key,'C:/Windows/Fonts/'+f))
    if font.is_file():fm.fontManager.addfont(str(font))
    if key=='VM_LATIN':latin=FontProperties(fname=str(font)).get_name() if font.exists() else 'DejaVu Serif'
    else:cn=FontProperties(fname=str(font)).get_name() if font.exists() else 'Noto Sans CJK SC'
plt.rcParams.update({'font.family':[latin,cn],'font.size':11.5,'axes.labelsize':11.5,'axes.titlesize':12,'xtick.labelsize':10.8,'ytick.labelsize':10.8,'legend.fontsize':10.5,'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':.72,'axes.axisbelow':True,'axes.unicode_minus':False,'axes.labelcolor':'k','text.color':'k','legend.frameon':False,'savefig.facecolor':'white'})
B,O,G,R,V,BR,PK,GY,OL,CY=plt.get_cmap('tab10').colors
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def plots(root,out):
    out.mkdir(exist_ok=True,parents=True)
    def save(name):
        plt.savefig(out/(name+'.png'),dpi=330,bbox_inches='tight',pad_inches=.05)
        plt.close()
    data=read(root/'summary.json')
    def rows(k):return read_jsonl(root/k/'results.jsonl')
    def pos(k):return [v for v in rows(k) if v['positive']]
    ref=pos('libri32')[:8]
    speakers=[r['speaker'] for r in ref]
    ids=[r['id'] for r in ref]
    def grid(ax,xy='y'):
        ax.grid(axis=xy,linewidth=.6,color='#d8d8d8',linestyle='--')
    # Compare the actual distribution of distances for a two-way tie.
    uid='2094-142345-0048'
    ed=read_jsonl(root/'edits8/measurements.jsonl')
    rec=next(x for x in ed if x['id']==uid and x['method']=='VoiceMark' and x['condition']=='encodec')
    can=read(root/'libri32/candidates'/(uid+'.json'))
    d=[(int(rec['prediction'],2)^int(k,2)).bit_count() for k in can]
    assert d[0]==d[39]==min(d)==2 and d.count(2)==2
    h=np.bincount(d,minlength=17)
    fig,ax=plt.subplots(figsize=(7.05,2.28))
    ax.bar(range(17),h,color=[O if j==2 else B for j in range(17)],width=.74)
    for j,n in enumerate(h):
        if n:ax.text(j,n+.38,str(n),ha='center',va='bottom',size=10.5)
    ax.annotate('2 个最近候选',xy=(2,3.8),xytext=(3.1,max(h)*.63),arrowprops=dict(arrowstyle='->',lw=.85),ha='center')
    ax.set(xticks=range(17),xlabel='与解码结果的汉明距离（位）',ylabel='候选数',ylim=(0,max(h)+3.6),xlim=(-.65,16.65))
    grid(ax);save('distances')
    fig,ax=plt.subplots(figsize=(7.1,2.94))
    rng=np.random.default_rng(2025)
    labels=[]
    for j,corpus in enumerate(['libri32','vctk12']):
        for k,(cond,label,color,marker) in enumerate(zip(['original','codec_reconstruction','wm_identity'],['原音','无水印重建','水印原句'],[GY,O,B],['o','^','s'])):
            vals=[r['presence_score']for r in rows(corpus)if r['condition']==cond]
            y=5-j*3-k
            ax.scatter(vals,y+rng.uniform(-.16,.16,len(vals)),c=[color],s=17,marker=marker,edgecolors='k',linewidths=.25,alpha=.88)
            labels.append(['LibriSpeech','VCTK'][j]+'  '+label)
    ax.axhline(2.5,lw=.72,color='black')
    for t,c in [(.01,G),(.5,R)]:ax.axvline(t,ls='--',color=c,lw=1.1)
    ax.set(yticks=range(6),yticklabels=labels[::-1],ylim=(-.5,5.5),xlim=(-.025,1.025),xlabel='平均存在分数',xticks=np.arange(0,1.01,.1))
    ax.tick_params(axis='y',length=0,pad=7);grid(ax,'x');save('presence')
    # Fixed analytical subset. Subsequent automatic snapshots need not change the sample for the duration analysis.
    scale=read_jsonl(root/'scale_snapshot.jsonl')
    meta=read_jsonl(root.parent/'scale/data/vctk.jsonl')
    sub=scale[:2000]
    assert len(sub)==2000 and all(x['id']==y['id'] and x['input_sha256']==y['audio_sha256'] for x,y in zip(sub,meta))
    d=np.array([x['duration']for x in meta[:2000]])
    clean=np.array([x['clean_score'] for x in sub])
    wm=np.array([x['score'] for x in sub])
    assert sum(wm>=.5)==586 and sum(clean>=.01)==179 and sum(x['message_exact']for x in sub)==1971
    fig,(ax,z)=plt.subplots(1,2,figsize=(7.25,2.76),gridspec_kw={'width_ratios':[1.04,1]})
    fig.subplots_adjust(wspace=.4)
    for values,label,color,style in [(wm,'水印原句',B,'-'),(clean,'原音',O,'--')]:
        x=np.unique(np.r_[np.linspace(0,1,400),.01,.5])
        ax.plot(x,[(values>=i).mean()*100 for i in x],style,lw=1.75,color=color,label=label)
    ax.axvline(.5,lw=.8,color=GY,ls=':')
    ax.plot([.5],[np.mean(wm>=.5)*100],'o',color=B,ms=4)
    ax.text(.53,31,'29.3%',fontsize=10)
    ax.set(ylim=(-3,105),xlim=(0,1),xlabel='判定阈值',ylabel='通过比例（%）')
    ax.legend(loc='upper right',handlelength=1.5,borderpad=.1);grid(ax)
    ps=[]
    for a,b in [(0,2),(2,3),(3,4),(4,100)]:
        yy=wm[(d>=a)&(d<b)]
        ps.append(100*np.mean(yy>=.5))
    assert [round(x,1)for x in ps]==[9.5,15.2,33.6,51.5]
    z.bar(range(4),ps,.65,color=B)
    for i,v in enumerate(ps):z.text(i,v+1.4,f'{v:.1f}%',ha='center',fontsize=10)
    z.set(xticks=range(4),xticklabels=['< 2','2–3','3–4','≥ 4'],ylim=(0,60),xlabel='录音时长（s）',ylabel='水印原句通过比例（%）')
    grid(z);save('duration')
    # Direct detection across corpora. Each point is an entire speaker.
    fig,(ax,z)=plt.subplots(1,2,figsize=(7.45,2.63),gridspec_kw={'width_ratios':[.82,1.36]})
    fig.subplots_adjust(wspace=.33)
    for i,(part,name,color,count) in enumerate([(sub,'VCTK',B,109),(scale[2000:],'LibriSpeech',O,41)]):
        avg=100*np.mean([x['clean_score']>=.01 for x in part])
        assert round(avg,2)==[8.95,35.73][i]
        ax.bar(i,avg,.59,color=color)
        ax.text(i,avg+1.8,f'{avg:.2f}%',ha='center',fontsize=11)
        rates=sorted(100*np.mean([x['clean_score']>=.01 for x in part if x['speaker']==who]) for who in set(x['speaker']for x in part))
        assert len(rates)==count
        z.plot(np.linspace(0,100,count),rates,marker=['o','^'][i],ms=[3.5,4][i],lw=1,color=color,label=f'{name}（{count} 人）')
    ax.set(xticks=[0,1],xticklabels=['VCTK','LibriSpeech'],ylim=(0,46),xlim=(-.65,1.65),ylabel='原音通过率（%）')
    z.set(xlim=(-2,102),ylim=(-4,105),xlabel='说话人排序百分位（%）',yticks=[0,25,50,75,100])
    z.legend(loc='upper left',handlelength=1.2,borderpad=.15)
    grid(ax);grid(z);save('speakers')
    # Model comparison reported as two separate proportions.
    fig,axes=plt.subplots(1,2,figsize=(7.4,2.72))
    fig.subplots_adjust(wspace=.31)
    names=['F5-TTS','CosyVoice','MaskGCT']
    pm=read(P/'configs/paper_targets.json')['table1']['VoiceMark']
    vals=[data['clone'],data['extra']['CosyVoice'],data['extra']['MaskGCT']]
    for j,(ax,key,title)in enumerate(zip(axes,['bit_acc','far_expected'],['比特准确率 ACC（%）','错误归属率 FAR（%）'])):
        for a,y,label,c in [(-.19,[100*pm[n][j]for n in names],'论文表 1',B),(.19,[100*t[key]for t in vals],'本次实测',O)]:
            x=np.arange(3)+a
            ax.bar(x,y,.36,color=c,label=label)
            for i,v in zip(x,y):ax.text(i,v+2,f'{v:g}',ha='center',va='bottom',fontsize=10)
        ax.set(xticks=range(3),xticklabels=names,ylim=(0,116),yticks=range(0,101,20),ylabel=title)
        grid(ax)
    fig.legend(*axes[0].get_legend_handles_labels(),loc='upper center',ncol=2,bbox_to_anchor=(.51,1.06))
    save('clone')
    # Integer error locations, with all eight prompts retained in original order.
    fig,axes=plt.subplots(1,2,figsize=(7.56,2.58),sharey=True)
    fig.subplots_adjust(wspace=.12)
    for ax,tag,title,color in zip(axes,['cosy8','sentences/cosy8'],['原转写输入','调整大小写和句号后'],[B,O]):
        byid={v['id']:v for v in pos(tag)}
        a=np.array([[int(i!=j)for i,j in zip(byid[u]['prediction'],byid[u]['watermark'])]for u in ids])
        ax.imshow(a,aspect='auto',cmap=ListedColormap(['#f1f1f1',color]),vmin=0,vmax=1)
        ax.set(yticks=range(8),yticklabels=speakers,xticks=[0,3,7,11,15],xticklabels=[1,4,8,12,16],xlabel='编号中的位次',title=title)
        ax.set_xticks(np.arange(-.5,16),minor=True);ax.set_yticks(np.arange(-.5,8),minor=True)
        ax.tick_params(which='minor',length=0);ax.tick_params(axis='y',length=0)
        ax.grid(which='minor',lw=.9,color='white',zorder=10);ax.set_axisbelow(False)
        for i in range(8):ax.text(16,i,str(a[i].sum()),va='center',ha='left',fontsize=10)
    axes[0].set_ylabel('说话人编号')
    save('errors')
    fig,axes=plt.subplots(1,2,figsize=(7.35,2.64))
    fig.subplots_adjust(wspace=.32)
    for ax,tag,model in zip(axes,['f5_8','cosy8'],names[:2]):
        for idx,p in enumerate(['','sentences/']):
            obs=read(root/p/'clone_audit.json')['rows']
            y=[obs[tag+'_'+u+'_1']['edits']for u in ids]
            ax.bar(np.arange(8)-.18+.36*idx,y,.36,color=(B,O)[idx],label=('原转写','调整后')[idx])
        ax.set(xticks=range(8),xticklabels=speakers,ylim=(0,32),ylabel='单句编辑次数',title=model)
        ax.tick_params(axis='x',rotation=47,labelsize=9.5);grid(ax)
    fig.legend(*axes[0].get_legend_handles_labels(),ncol=2,loc='upper center',bbox_to_anchor=(.52,1.17))
    save('words')
    fig,ax=plt.subplots(figsize=(7.28,2.8))
    tests=['identity','resample','boost','duck','low','high','band','white','mp3','encodec']
    methods=['VoiceMark','AudioSeal','Timbre','WavMark']
    for j,m in enumerate(methods):
        y=[data['table'][m][k]['bit_acc'] for k in tests]
        for i,v in enumerate(y):
            if v is None:ax.text(i+.27,52,'—',ha='center')
            else:ax.bar(i+.18*(j-1.5),100*v,.175,color=[B,O,G,R][j],label=m if i==0 else '')
    ax.set(xticks=range(10),xticklabels=['原样','重采样','增幅','降幅','低通','高通','带通','白噪声','MP3','EnCodec'],ylim=(0,106),ylabel='比特准确率（%）',xlim=(-.55,9.59))
    ax.tick_params(axis='x',labelsize=10);ax.legend(ncol=4,bbox_to_anchor=(.5,1.01),loc='lower center',handlelength=1.2,columnspacing=1.3)
    grid(ax);save('edits')
    fig,axes=plt.subplots(1,3,figsize=(7.64,2.67))
    fig.subplots_adjust(wspace=.32)
    for j,metric in enumerate(['pesq','si_snr_db','stoi']):
        ax=axes[j]
        for k,file in enumerate(['full_libri32','full_vctk12']):
            by={(v['id'],v['method']):v[metric]for v in read(root/(file+'.json'))['rows']}
            a=np.array([x-by[u,'SpeechTokenizer'] for (u,m),x in by.items() if m=='VoiceMark'])
            if j!=1:assert (a<0).all()
            ax.scatter(k+rng.uniform(-.13,.13,len(a)),a,marker=['o','^'][k],s=16,c=[[B,O][k]],alpha=.82,edgecolor='k',linewidth=.2)
            ax.plot([k-.24,k+.24],[a.mean()]*2,c='k',lw=1.5)
        ax.set(title=['PESQ','SI-SNR（dB）','STOI'][j],xlim=(-.47,1.47),xticks=[0,1],xticklabels=['Libri','VCTK'])
        ax.axhline(0,ls='--',lw=.9,c=GY)
        ax.tick_params(labelsize=10);grid(ax)
        if j==2:ax.yaxis.set_major_locator(MultipleLocator(.005))
    save('quality')
    # Replot the stored Mel energies on their shared reference, no normalization by method.
    q=read(root/'figure3.json')
    fig,axes=plt.subplots(5,1,figsize=(7.22,3.62),sharex=True)
    fig.subplots_adjust(hspace=.2,right=.88)
    for ax,(k,x) in zip(axes,q['panels'].items()):
        spec=np.frombuffer(base64.b64decode(x['mel']),dtype=np.uint8).reshape(q['mel_bins'],-1).astype(float)*80/255-80
        im=ax.imshow(spec,extent=[0,q['seconds'],0,80],origin='lower',aspect='auto',vmin=-80,vmax=0,cmap='magma',interpolation='nearest')
        ax.set(yticks=[],ylabel='原音' if k=='Original' else k)
        ax.yaxis.label.set(rotation=0,ha='right',va='center',fontsize=11)
        ax.tick_params(axis='x',length=0)
    ax.set(xlabel='时间（s）')
    cax=fig.add_axes([.905,.12,.016,.76])
    fig.colorbar(im,cax=cax,ticks=[-80,-60,-40,-20,0],label='相对能量（dB）')
    save('mel')
    print('Charts checked:',len(list(out.glob('*.png'))))
if __name__=='__main__':
    plots(Path(sys.argv[1]),Path(sys.argv[2]))
