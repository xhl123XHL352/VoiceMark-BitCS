"""Actual inference shared by CLI and local browser. No prediction table is imported here."""
import sys,os,hashlib,time,subprocess,threading,json,tempfile,math,re,secrets
from pathlib import Path
from datetime import datetime,timezone
from studio.environment import ROOT,ASSETS,actual
from studio.decision import validate_bits,evaluate,LABELS
from studio.signal import parse,pcm,sha,base64str,spectral,transform,MODES,InputError,SR
import numpy as np
import torch
from vmkit.model import VoiceMark
from studio.replica import Replica,class_ids
from vmkit.metrics import quality
from vmkit.common import digest

def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

def lite(response):
    """Exclude audio bytes and plotting buffers, keep all predictions and checksums."""
    return {**response,"tracks":[{k:v for k,v in t.items() if k not in ("audio","wave","fft")}
                                  for t in response["tracks"]]}

def clone_enabled():
    return all((ROOT/"labpack"/x).exists() for x in ("site/f5_tts","voice/vocos/pytorch_model.bin",
                "voice/f5/F5TTS_Base/model_1200000.safetensors"))

def text_for_clone(text):
    if not isinstance(text,str):raise InputError("请提供参考文字与目标文字。")
    text=" ".join(text.split())
    if not 4<=len(text)<=160 or not any(c.isalpha() for c in text):
        raise InputError("参考文字和目标文字各需 4 至 160 个字符，请输入可朗读的句子。")
    return text

class Engine:
    def __init__(self,device,threads):
        then=time.perf_counter()
        self.net=VoiceMark(ASSETS,device,threads)
        self.replica=Replica(self.net)
        self.lock=threading.Lock()
        self.about=dict(environment=actual(device),model="VoiceMark",path="studio.replica.Replica",revision=self.net.lock["revision"],
                load_seconds=time.perf_counter()-then,epoch=int(self.net.load_report["epoch"]),
                learned_missing=len(self.net.load_report["missing_learned_keys"]),
                unexpected=len(self.net.load_report["unexpected_keys"]),
                weights={f["path"]:f["sha256"] for f in self.net.lock["files"] if f["path"].endswith((".pth",".pt"))},
                code={q.name:digest(q) for q in [Path(__file__).resolve(),ROOT/"studio/decision.py",ROOT/"studio/signal.py",
                                                 ROOT/"studio/replica.py",ROOT/"studio/labels.json",ROOT/"core/vmkit/model.py"]})

    @torch.inference_mode()
    def inspect(self,x,wav,kind,bits,include=True,original=None):
        # Four 16-class heads are kept for diagnosis only. Labels never affect inference.
        score,pred,frames,logits=self.replica.decode(x)
        probs=torch.softmax(torch.from_numpy(logits),dim=-1).tolist()
        distribution=[]
        for idx,(head,actual_class) in enumerate(zip(probs,class_ids(pred))):
            other=max((j for j in range(16) if j!=actual_class),key=head.__getitem__)
            distribution.append(dict(head=idx+1,decoded=actual_class,weight=head[actual_class],
                                     alternative=other,alternative_weight=head[other],values=head))
        result=evaluate(float(score),pred,bits)
        result.update(kind=kind,sha256=sha(wav),samples=len(x),sample_rate=SR,
                      seconds=len(x)/SR,frame_scores=frames.tolist(),symbols=distribution)
        if original is not None:
            from pystoi import stoi
            n=min(len(original),len(x))
            result["quality"]=quality(original,x)
            if n>=16000:
                import warnings
                with warnings.catch_warnings(record=True) as warning_list:
                    warnings.simplefilter("always")
                    value=float(stoi(original[:n].astype("float64"),x[:n].astype("float64"),16000,extended=False))
                if math.isfinite(value) and not warning_list:result["quality"]["stoi"]=value
        if include:result.update(audio=base64str(wav),**spectral(x))
        return result

    def _clone(self,x,wav,fields,notify):
        if not clone_enabled():raise InputError("当前目录缺少 F5-TTS 实验包。可在完整版本中进行现场克隆。")
        ref=text_for_clone(fields.get("ref"))
        dst=text_for_clone(fields.get("target"))
        def norm(t):return "".join(v for v in t.casefold() if v.isalnum())
        if norm(ref)==norm(dst):raise InputError("请换一条与原录音内容不同的新句。")
        if not 2*SR<=len(x)<=10*SR:raise InputError("克隆验证需要 2 至 10 秒的清晰语音。")
        rate=len(dst.encode("utf8"))/len(ref.encode("utf8"))
        if not 0.25<=rate<=2 or len(dst.encode("utf8"))<10 or rate*len(x)>SR*16:
            raise InputError("请让新句与原句的字数接近，并保持目标句足够长。")
        config=dict(device=self.net.device,prompt_sha256=sha(wav),ref=ref,target=dst,seed=2025)
        with tempfile.TemporaryDirectory(prefix="vm-voice-") as home:
            work=Path(home)
            (work/"reference.wav").write_bytes(wav)
            (work/"request.json").write_text(json.dumps(config,ensure_ascii=False),encoding="utf8")
            flags=getattr(subprocess,"CREATE_NO_WINDOW",0)
            notify("load_f5")
            with (work/"process.log").open("wb") as log:
                proc=subprocess.Popen([sys.executable,"-B","-X","utf8","-u",str(ROOT/"studio/f5worker.py"),str(work)],
                                      stdout=log,stderr=subprocess.STDOUT,cwd=work,creationflags=flags)
                start=time.monotonic()
                try:
                    while proc.poll() is None:
                        if (work/"ready").exists():notify("synthesize")
                        if time.monotonic()-start>1200:raise InputError("合成超时。建议用短句重试。")
                        time.sleep(.35)
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        proc.wait(timeout=30)
            if proc.returncode:
                lines=(work/"process.log").read_text(encoding="utf8",errors="replace").splitlines()
                message=(lines or ["unknown"])[-1].replace(str(work),"{tmp}").replace(str(ROOT),"{project}")
                print("F5 error",message[:180],file=sys.stderr)
                raise InputError("F5-TTS 未能完成合成。请检查可用显存、输入文字和本地实验包，或用 CPU 启动。")
            audio=(work/"generated.wav").read_bytes()
            y,ywav,_=parse(audio)
            return y,ywav,dict(model="F5TTS_Base",steps=32,seed=2025,device=self.net.device,
                     reference_sha256=sha(wav),ref_sha256=sha(ref.encode("utf8")),target_sha256=sha(dst.encode("utf8")),
                     original_24k_sha256=sha(audio),published_16k_sha256=sha(ywav))

    def run(self,action,raw,fields,notify=lambda phase:None,include=True):
        if action not in ("embed","detect","edit","clone","pair"):raise InputError("未知功能。")
        expected=fields.get("bits") or None
        if action in ("embed","clone","pair") or expected is not None:
            try:validate_bits(expected)
            except ValueError as e:raise InputError(str(e)) from e
        if action=="pair":
            code=fields.get("unknown")
            try:validate_bits(code)
            except ValueError as e:raise InputError("未登记编号也必须为 16 位。") from e
            if expected not in LABELS.values():raise InputError("请从十个标签中选择已登记编号。")
            if code in LABELS.values():raise InputError("未登记条件下不能使用登记库中的编号。")
        elif fields.get("unknown") is not None:
            raise InputError("仅三路对照接受未登记编号。")
        transform_id=fields.get("effect","identity")
        if not isinstance(transform_id,str) or transform_id not in MODES:raise InputError("不支持该音频处理。")
        if action=="pair" and transform_id not in ("identity","opus24"):raise InputError("三路对照只支持原文件或 Opus 24 kb/s。")
        if action not in ("edit","pair") and transform_id!="identity":raise InputError("仅处理与对照模式接受变换参数。")
        if action=="edit" and transform_id=="identity":raise InputError("请选择一个实际音频处理。")
        with self.lock:
            started=time.perf_counter()
            notify("read")
            x,source,input_info=parse(raw)
            result=dict(id=secrets.token_hex(8),action=action,time=stamp(),source=input_info,
                        model=self.about,tracks=[])
            tracks=result["tracks"]
            if action=="pair":
                result.update(payload=expected,unknown=code,effect=transform_id)
                originals=[]
                def measure(k,y,wav,value,channel):
                    data=self.inspect(y,wav,k if channel=="raw" else k+"_opus",value,include)
                    def outcome(pick):
                        return "reject" if pick is None else ("hit" if k=="registered" and pick==value else "wrong")
                    data.update(condition=k,chain=channel,
                           outcomes={scheme:outcome(data[scheme]["bits"]) for scheme in ("demo","improved")})
                    tracks.append(data)
                for key,value in [("clean",None),("unknown",code),("registered",expected)]:
                    notify(key)
                    y,wav=(x,source) if value is None else pcm(self.replica.embed(x,value))
                    measure(key,y,wav,value,"raw")
                    originals.append((key,y,value))
                if transform_id=="opus24":
                    notify("transcode")
                    for key,v,value in originals:
                        y,wav=transform(v,transform_id)
                        measure(key,y,wav,value,"opus")
            elif action in ("detect","edit"):
                if action=="edit":
                    notify("edit")
                    tracks.append(self.inspect(x,source,"before",expected,include))
                    x,source=transform(x,transform_id)
                    result["effect"]=transform_id
                notify("decode")
                tracks.append(self.inspect(x,source,"tested",expected,include))
            else:
                notify("clean")
                tracks.append(self.inspect(x,source,"source",None,include))
                notify("embed")
                marked=self.replica.embed(x,expected)
                y,wav=pcm(marked)
                result["write_indices"]=class_ids(expected)
                result["payload"]=expected
                result["clip_fraction"]=float(np.mean(np.abs(marked)>=1))
                notify("decode")
                tracks.append(self.inspect(y,wav,"marked",expected,include,x))
                if action=="clone":
                    z,clone,run=self._clone(y,wav,fields,notify)
                    result["clone"]=run
                    notify("verify_clone")
                    tracks.append(self.inspect(z,clone,"clone",expected,include))
            result["elapsed"]=time.perf_counter()-started
            return result
