"""VoiceMark local speech watermarking, detection, robustness and cloning."""
from pathlib import Path
import argparse,json,base64,sys,os,time,hashlib

ROOT=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/"core")]
from studio.environment import ASSETS,setup
from studio.decision import LABELS,validate_bits

def parse_cli():
    cli=argparse.ArgumentParser(description="VoiceMark · 本地语音水印工作台")
    sub=cli.add_subparsers(dest="action",required=True)
    def infer(name,desc):
        p=sub.add_parser(name,help=desc)
        p.add_argument("--device",choices=["cpu","cuda","auto"],default="auto")
        p.add_argument("--threads",type=int,choices=range(1,17),default=3,metavar="1..16")
        return p
    web=infer("serve","启动仅本机可见的前端和 HTTP 接口")
    web.add_argument("--port",type=int,default=7860,help="默认 7860，端口 0 表示自动分配")
    web.add_argument("--open",action="store_true",help="加载模型后自动打开浏览器")
    web.add_argument("--ready-file",type=Path,help=argparse.SUPPRESS)
    for name,desc in [("embed","写入并独立读回"),("detect","检测新录音"),("edit","处理后重读"),("layers","对照标准与自选层写入"),("pair","同一句语音做原音、未登记、已登记三路归属实验"),("clone","用带水印参考音合成新句并检测")]:
        p=infer(name,desc)
        p.add_argument("input",type=Path)
        p.add_argument("--bits",required=name in ("embed","clone","pair","layers"),help="保留前导零的 16 位二进制编号")
        p.add_argument("--out",type=Path,required=name!="detect",help="全新文件夹。只检测时可省略，结果写入终端。")
        if name=="edit":p.add_argument("--effect",required=True,help="如 opus24、resample8k、gain05、noise30db")
        if name=="layers":p.add_argument("--levels",required=True,help="按第 1 到 8 层顺序输入八位 0 或 1，标准为 01111111")
        if name=="pair":
            p.add_argument("--unknown",required=True,help="一个未登记的 16 位编号")
            p.add_argument("--effect",choices=["identity","opus24"],default="identity")
        if name=="clone":
            p.add_argument("--ref",required=True,help="参考音准确转写")
            p.add_argument("--target",required=True,help="新句")
            p.add_argument("--case-mode",choices=["auto","verbatim"],default="auto",help="是否整理全大写英文句子")
            p.add_argument("--audit",choices=["auto","en","zh","off"],default="auto",help="本地自动语音复核")
    infer("doctor","验证权重并用内置样例实测一次")
    sub.add_parser("weights",help="从固定版本下载缺少的核心模型并校验")
    v=sub.add_parser("verify",help="只读核验文件及推导统计")
    v.add_argument("--full",action="store_true",help="额外读取完整数据、每条音频和所有文件")
    return cli.parse_args()

def main():
    a=parse_cli()
    if not __debug__:raise SystemExit("请勿使用 -O 关闭完整性检查。")
    if a.action=="weights":
        from vmkit.assets import download_group
        download_group(ASSETS)
        print("核心资源已校验。")
        return
    if a.action=="verify":
        from lab.verify import verify
        verify(full=a.full)
        return
    from vmkit.assets import verify_group
    try:verify_group(ASSETS)
    except RuntimeError as e:raise SystemExit("核心权重缺失或版本不符。请解压核心权重包或执行 python run.py weights。\n"+str(e))
    if getattr(a,"out",None) is not None and a.out.exists():
        raise SystemExit("为保留现有结果，请指定尚不存在的 --out 文件夹。")
    if hasattr(a,"bits") and a.bits is not None:validate_bits(a.bits)
    if hasattr(a,"input") and (not a.input.is_file() or a.input.stat().st_size>24*1024*1024):
        raise ValueError("输入须为不超过 24 MiB 的本地音频。")
    if a.action=="layers" and (len(a.levels)!=8 or set(a.levels)-set("01")):
        raise ValueError("分层开关需为 8 位 0 或 1。")
    device=setup(a.device,a.threads)
    if a.action=="serve":
        from studio.server import serve
        if not 0<=a.port<=65535:raise ValueError("端口不在有效范围内。")
        serve(device,a.threads,a.port,a.open,a.ready_file)
        return
    from studio.engine import Engine,lite,clone_enabled
    engine=Engine(device,a.threads)
    if a.action=="doctor":
        t=engine.run("embed",(ROOT/"samples/libri.wav").read_bytes(),{"bits":LABELS["VoiceMark"]})
        marked=t["tracks"][1]
        u=engine.run("detect",base64.b64decode(marked["audio"]),{},include=False)["tracks"][0]
        assert u["prediction"]==marked["prediction"] and u["sha256"]==marked["sha256"]
        passed=u["prediction"]==t["payload"] and u["gate"]
        print(json.dumps(dict(ok=passed,**engine.about,clone=clone_enabled(),smoke=dict(score=u["score"],
              prediction=u["prediction"],expected=t["payload"],equal=u["prediction"]==t["payload"],gate=u["gate"])),
              ensure_ascii=False,indent=2))
        if not passed:raise SystemExit(3)
        return
    if a.action=="layers":
        from studio.layers import run as run_layers
        res=run_layers(engine,a.input.read_bytes(),dict(bits=a.bits,levels=a.levels))
    else:
        from studio.live import run as run_live
        res=run_live(engine,a.action,a.input.read_bytes(),vars(a))
    obj=lite(res)
    if a.out is not None:
        a.out.mkdir(parents=True)
        for t in res["tracks"]:
            b=base64.b64decode(t["audio"])
            assert hashlib.sha256(b).hexdigest()==t["sha256"]
            (a.out/(t["kind"]+".wav")).write_bytes(b)
        (a.out/"receipt.json").write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf8")
    if a.action=="layers":
        print(json.dumps(dict(id=obj["id"],action="layers",levels=a.levels,elapsed=obj["elapsed"],
              reference=obj["intervention"]["reference"],tracks=[
            {k:t[k] for k in ("kind","prediction","score","check","sha256") if k in t} for t in obj["tracks"]]),
              ensure_ascii=False,indent=2))
        return
    if a.action=="pair":
        print(json.dumps(dict(id=obj["id"],elapsed=obj["elapsed"],tracks=[
            {k:t[k] for k in ("kind","prediction","score","outcomes","sha256")} for t in obj["tracks"]]),
              ensure_ascii=False,indent=2))
        return
    if a.action=="clone":
        print(json.dumps(dict(clone=obj["clone"],speech=obj["speech"]),ensure_ascii=False,indent=2))
    result=obj["tracks"][-1]
    print(json.dumps(dict(id=obj["id"],action=obj["action"],elapsed=obj["elapsed"],
                    **{k:v for k,v in result.items() if k!="frame_scores"}),ensure_ascii=False,indent=2))
if __name__=="__main__":
    try:main()
    except (ValueError,FileNotFoundError,RuntimeError,FileExistsError) as e:
        print(str(e),file=sys.stderr)
        raise SystemExit(2)
