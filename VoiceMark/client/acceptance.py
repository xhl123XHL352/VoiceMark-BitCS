"""One-shot, loopback-only acceptance. Stop the writer, then decode the WAV in a new process."""
from pathlib import Path
import argparse,contextlib,datetime as dt,io,json,subprocess,sys,tempfile,time,uuid,urllib.parse
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from client.check import DEFAULT,BITS,read,save,stamp,require,sha,run,verify
from studio.decision import validate_bits,evaluate

def digest(p):return sha(p.read_bytes())
def made(folder,r):
    require(r["id"] and r["action"]=="detect" and r["elapsed"]>0 and
            len(r["tracks"])==1 and "payload" not in r,"新进程检测")
    t=r["tracks"][0]
    require("check" not in t and r["source"]["sha256"]==t["sha256"]==digest(folder/"tested.wav"),"独立 WAV")
    frames=t["frame_scores"]
    require(frames and all(0<=s<=1 for s in frames) and abs(t["score"]-sum(frames)/len(frames))<=2e-6,"帧分数")
    expected=evaluate(t["score"],t["prediction"])
    require(all(t[k]==v for k,v in expected.items()),"决策结果")
    return t

def child(cmd,**kwargs):
    flags=subprocess.CREATE_NO_WINDOW if sys.platform=="win32" else 0
    return subprocess.Popen([sys.executable,"-B","-u","-X","utf8",str(ROOT/"run.py"),*cmd],
                            cwd=ROOT,stdin=subprocess.DEVNULL,creationflags=flags,**kwargs)

def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)

def get_port(proc,ready):
    begin=time.monotonic()
    while time.monotonic()-begin<300:
        if proc.poll() is not None:raise RuntimeError("模型服务未启动，请检查核心权重和运行环境。")
        if ready.is_file():
            try:info=read(ready)
            except (json.JSONDecodeError,PermissionError):
                time.sleep(.1)
                continue
            addr=urllib.parse.urlsplit(info["url"])
            require(addr.scheme=="http" and addr.hostname=="127.0.0.1" and addr.port and info["pid"]==proc.pid,"本机服务")
            return addr.port
        time.sleep(.25)
    raise RuntimeError("等待模型服务超时。")

def flags_for_wav(device):
    return ["detect","http/write-marked.wav","--device",device,"--out","recheck"]

def test(folder,source,bits,device):
    validate_bits(bits)
    require(source.is_file() and 0<source.stat().st_size<=24*1024*1024,"输入文件")
    if any((d/"FROZEN.json").exists() for d in (folder,*folder.parents)):
        raise ValueError("请使用 runs 下的新目录。")
    if folder.exists():raise ValueError("实测目录已存在。为保留原文件，请指定新目录或省略 --out。")
    folder.mkdir(parents=True,exist_ok=False)
    print("本次运行目录",folder,flush=True)
    start=stamp()
    print("1/3　加载本机模型，写入编号后另存 WAV。随后分别盲检写入音和原音，验证错误编号返回 400。",flush=True)
    with tempfile.TemporaryDirectory(prefix="voicemark-local-") as tmp:
        ready=Path(tmp)/"service.json"
        manager=child(["serve","--port","0","--device",device,"--ready-file",str(ready)],stdout=subprocess.DEVNULL)
        try:
            port=get_port(manager,ready)
            with contextlib.redirect_stdout(io.StringIO()):status=run(folder/"http",source,bits,port)
        finally:stop(manager)
    closed=stamp()
    print("2/3　刚才的服务已结束。另开进程，仅从导出的 WAV 读取水印。",flush=True)
    dev=status["device"]
    args=flags_for_wav(dev)
    invocation=[args[0],str(folder/args[1]),*args[2:-1],str(folder/args[-1])]
    proc=child(invocation,stdout=subprocess.DEVNULL)
    try:rc=proc.wait(timeout=600)
    finally:stop(proc)
    require(rc==0,"新进程检测返回 "+str(rc))
    meta=dict(start=start,server_pid=manager.pid,server_stopped=closed,reader_pid=proc.pid,
              detect=args,detect_exit=rc,end=stamp(),script=digest(Path(__file__)),
              http_index=digest(folder/"http/index.json"),receipt=digest(folder/"recheck/receipt.json"))
    save(folder/"acceptance.json",meta)
    print("3/3　核对文件摘要、位串、逐帧均值、归属判定和请求参数。",flush=True)
    return inspect(folder,source)

def inspect(folder,source=DEFAULT):
    with contextlib.redirect_stdout(io.StringIO()):summary=verify(folder/"http",source)
    meta=read(folder/"acceptance.json")
    require(meta["start"]<=meta["server_stopped"]<=meta["end"] and meta["server_pid"]>0 and
            meta["reader_pid"]>0 and meta["detect_exit"]==0,"运行过程")
    require(meta["script"]==digest(Path(__file__)) and meta["http_index"]==digest(folder/"http/index.json")
            and meta["receipt"]==digest(folder/"recheck/receipt.json"),"实测记录摘要")
    require(meta["detect"]==flags_for_wav(summary["device"]),"独立检测参数不含编号")
    r=read(folder/"recheck/receipt.json")
    v=made(folder/"recheck",r)
    w=read(folder/"http/write.json")
    require(w["model"]["weights"]==r["model"]["weights"] and w["model"]["code"]==r["model"]["code"] and
            r["model"]["environment"]["device"]==summary["device"],"模型一致性")
    require(r["source"]["sha256"]==summary["marked_sha256"] and
            digest(folder/"http/write-marked.wav")==summary["marked_sha256"],"新进程实际输入")
    require(r["id"] not in {read(folder/"http"/(x+".json"))["id"] for x in ("write","blind","clean")},"独立执行记录")
    output=v["prediction"]
    prior=read(folder/"http/clean.json")["tracks"][0]
    return dict(**summary,second=output,second_score=v["score"],second_gate=v["gate"],same=output==summary["read"],
                correct=sum(a==b for a,b in zip(output,summary["expected"])),clean_pred=prior["prediction"],
                clean_label=prior["improved"]["name"],second_label=v["improved"]["name"])

def display(d,path):
    print("\n已核对 4 次 HTTP 请求和新进程检测。设备",d["device"].upper())
    print("写入编号    ",d["expected"])
    print("原音候选    ",d["clean_pred"],"  分数 %.6f"%d["unmarked_score"],"  归属",d["clean_label"] or "拒绝")
    print("HTTP 盲检   ",d["read"],"  分数 %.6f"%d["score"])
    print("新进程盲检  ",d["second"],"  分数 %.6f"%d["second_score"],"  归属",d["second_label"] or "拒绝")
    print("新进程读对  ",d["correct"],"/ 16 位","  通过 0.01 门槛" if d["second_gate"] else "  未通过 0.01 门槛")
    print("两次盲检的候选"+("一致" if d["same"] else "不同，已保留差异"))
    print("已主动发送错误长度的编号，HTTP 返回",d["invalid_status"])
    print("记录通过核对仅说明文件与流程一致。自定义编号读对时也可能没有登记标签。")
    print("\n保存目录",path)
    print("试听 http\\write-source.wav 和 http\\write-marked.wav，复核 recheck\\receipt.json。")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input",type=Path,default=DEFAULT,help="授权使用的音频，实测会在输出目录保留原音的 PCM16 副本")
    p.add_argument("--bits",default=BITS)
    p.add_argument("--device",choices=["cpu","cuda","auto"],default="auto")
    g=p.add_mutually_exclusive_group()
    g.add_argument("--out",type=Path)
    g.add_argument("--verify",type=Path,help="只读核验之前的结果，不启动推理")
    a=p.parse_args()
    if not __debug__:raise SystemExit("Please run without -O.")
    target=(a.verify or a.out or ROOT/"runs"/("accept-"+dt.datetime.now().strftime("%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:6])).resolve()
    try:
        source=a.input.resolve()
        result=inspect(target,source) if a.verify else test(target,source,a.bits,a.device)
        display(result,target)
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError) as e:raise SystemExit("未完成，"+str(e))

if __name__=="__main__":main()
