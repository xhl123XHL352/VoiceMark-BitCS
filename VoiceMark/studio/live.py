"""CLI and HTTP entry point for the optional local speech checks on newly cloned audio."""
from pathlib import Path
import base64,hashlib,json,os,re,subprocess,sys,tempfile,time
from studio.environment import ROOT

def digest(data):return hashlib.sha256(data).hexdigest()

def sentence(text):
    """Format all-caps English sentences only. Keep individual acronyms and mixed scripts intact."""
    if (text.isupper() and len(re.findall("[A-Z]+",text))>1 and
            all(not c.isalpha() or c.isascii() for c in text)):
        t=text[0]+text[1:].lower()
        return t+("." if len(t)<160 and t[-1] not in ".!?" else "")
    return text

def infer_language(text):
    if any("\u3400"<=c<="\u9fff" for c in text):return "zh"
    if all(not c.isalpha() or c.isascii() for c in text) and re.search("[A-Za-z]",text):return "en"
    return None

def evaluate_voice(response,texts,lang):
    from lab.content import distance
    work=ROOT/"studio/clone_check.py"
    waves={t["kind"]:t for t in response["tracks"]}
    with tempfile.TemporaryDirectory(prefix="vm-asr-") as tmp:
        path=Path(tmp)
        for key in ("source","clone"):
            audio=base64.b64decode(waves[key]["audio"],validate=True)
            if digest(audio)!=waves[key]["sha256"]:raise ValueError("WAV fingerprint mismatch")
            (path/(key+".wav")).write_bytes(audio)
        # The worker gets only the WAVs and a language code. No reference text or watermark.
        with (path/"worker.log").open("wb") as log:
            job=subprocess.run([sys.executable,"-B","-X","utf8",str(work),str(path),lang,response["model"]["environment"]["device"]],
                      cwd=path,stdout=log,stderr=subprocess.STDOUT,timeout=600,
                      creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if job.returncode:raise RuntimeError("ASR subprocess failed")
        receipt=json.loads((path/"response.json").read_text(encoding="utf8"))
    assert receipt["model"]["language"]==lang
    if lang=="zh":
        from lab.content_report import mapping
        char_map=mapping()
        for filename in ("lab/content_report.py","third_party/OpenCC/TSCharacters.txt"):
            receipt["code"][filename]=digest((ROOT/filename).read_bytes())
    for key,ref in (("source","ref"),("clone","target")):
        r=receipt["readings"][key]
        assert r["sha256"]==waves[key]["sha256"] and r["samples"]==waves[key]["samples"]
        r.update(distance(texts[ref],r["transcript"],lang))
        if lang=="zh":
            # Retain the original reading. For comparison only, use the first
            # single-character mapping on both sides, as in the batch CER code.
            target=texts[ref].translate(char_map)
            derived=r["transcript"].translate(char_map)
            r["folded"]=dict(transcript=derived,**distance(target,derived,lang))
    receipt.update(status="ok",metric="CER" if lang=="zh" else "WER")
    return receipt

def run(engine,action,audio,fields,notify=lambda state:None):
    from studio.signal import InputError
    from studio.engine import text_for_clone
    if action!="clone":
        if "case_mode" in fields or "audit" in fields:raise InputError("文本选项仅限现场克隆。")
        return engine.run(action,audio,fields,notify)
    start=time.perf_counter()
    mode=fields.get("case_mode","auto")
    lang=fields.get("audit","auto")
    if mode not in ("auto","verbatim") or lang not in ("auto","en","zh","off"):
        raise InputError("未知的文本或转写选项。")
    before={k:text_for_clone(fields.get(k)) for k in ("ref","target")}
    active={k:sentence(v) if mode=="auto" else v for k,v in before.items()}
    if lang=="auto":
        langs={infer_language(t) for t in active.values()}
        lang=next(iter(langs)) if len(langs)==1 else None
    from lab.content import tokens
    if lang in ("en","zh") and not all(tokens(v,lang) for v in active.values()):
        raise InputError("参考与目标文字应包含指定语言中可用于比较的词或字。")
    result=engine.run(action,audio,{**fields,**active},notify)
    result["clone"].update(case_mode=mode,formatted=[k for k in before if active[k]!=before[k]],
        original_text_sha256={k:digest(v.encode("utf8")) for k,v in before.items()},
        generation_elapsed=result["elapsed"])
    if lang is None:
        audit=dict(status="skipped",reason="未能确定两句使用同一种支持的语言，可手动选择英文或普通话。")
    elif lang=="off":
        audit=dict(status="off",reason="本次未请求自动转写。")
    else:
        notify("audit")
        try:audit=evaluate_voice(result,active,lang)
        except (AssertionError,ValueError,KeyError,OSError,RuntimeError,subprocess.TimeoutExpired) as e:
            print("Speech check failed",type(e).__name__,file=sys.stderr)
            audit=dict(status="error",reason="自动语音复核未完成。请检查 Whisper 与 CAMPPlus 资源及可用内存。已保留独立的水印结果。")
    result["speech"]=audit
    result["elapsed"]=time.perf_counter()-start
    return result
