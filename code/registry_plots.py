"""Build additional figures directly from the saved registration study."""
from pathlib import Path
import argparse,csv,json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.ticker import PercentFormatter
from collections import Counter

def figures(res, out):
    fonts={f.name for f in fm.fontManager.ttflist}
    font=next((f for f in ['SimSun','Microsoft YaHei','Noto Sans CJK SC','Source Han Sans SC','SimHei'] if f in fonts),None)
    if not font:raise RuntimeError('Chinese fonts missing. Install SimSun or Noto Sans CJK SC.')
    plt.rcParams.update({'font.family':['Times New Roman' if 'Times New Roman' in fonts else 'DejaVu Serif',font],'font.size':11,'axes.unicode_minus':False,'axes.spines.right':False,'axes.spines.top':False,'axes.axisbelow':True})
    out.mkdir(parents=True,exist_ok=True)
    r=list(csv.DictReader((res/'pairs.csv').open(encoding='utf-8-sig')))
    s=json.loads((res/'summary.json').read_text(encoding='utf8'))
    assert len(r)==4600
    fig,ax=plt.subplots(1,2,figsize=(7.55,2.86),layout='constrained')
    for i,(key,title) in enumerate([('libri','LibriSpeech'),('vctk','VCTK')]):
        q=[z for z in r if z['corpus']==key];n=len(q)
        for name,field,col in [('原音通过率','clean_score','#ff7f0e'),('水印通过率','score','#1f77b4')]:
            x=[k/100 for k in range(101)]
            scores=[float(t[field]) for t in q]
            y=[sum(j>=v for j in scores)/n for v in x]
            ax[i].plot(x,y,color=col,lw=2,label=name)
            ax[i].scatter([.5],[y[50]],color=col,zorder=5,s=26)
        ax[i].axvline(.5,color='#66717f',ls='--',lw=1)
        ax[i].set_title(title+'   (n = '+f'{n:,}'+')',fontsize=12)
        ax[i].set_xlim(0,1);ax[i].set_ylim(-.025,1.055)
        ax[i].yaxis.set_major_formatter(PercentFormatter(1,0))
        ax[i].grid(axis='y',color='#dddddd',lw=.6)
        ax[i].set_xlabel('整句分数门槛')
    ax[1].legend(frameon=False,fontsize=9.7,loc='upper right')
    fig.savefig(out/'gate.png',dpi=300);plt.close(fig)
    fig,ax=plt.subplots(1,2,figsize=(7.55,2.72),layout='constrained')
    labels=['0.01','0.50','唯一全匹配','容错 1 位']
    for i,(metric,title,lim,col) in enumerate([('fp','误收原音（条）',1390,'#ff7f0e'),('miss','拒绝水印音（条）',1980,'#1f77b4')]):
        a=ax[i]
        vals=[s['primary']['metrics'][k][metric] for k in ['score01','score50','exact','one']]
        bars=a.barh(range(4),vals,color=col,height=.55)
        a.set_yticks(range(4),labels,fontsize=10.6)
        a.set_xlim(0,lim);a.invert_yaxis();a.set_title(title,fontsize=12)
        a.set_xticks([0,500,1000] if i==0 else [0,500,1000,1500]);a.grid(axis='x',color='#dddddd',lw=.7)
        a.bar_label(bars,labels=[f'{v:,}'for v in vals],padding=4,fontsize=11)
    fig.savefig(out/'decision.png',dpi=300);plt.close(fig)
if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser()
    parser.add_argument('--data',type=Path,default=root/'results/registry')
    parser.add_argument('--out',type=Path,default=root/'rebuilt/figures')
    a=parser.parse_args()
    figures(a.data,a.out)
