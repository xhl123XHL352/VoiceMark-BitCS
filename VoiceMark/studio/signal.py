"""Server-side audio validation, real spectral data and controlled transformations."""
import io,hashlib,base64,math,tempfile,shutil,os,subprocess
from pathlib import Path
import numpy as np
import soundfile as sf
from studio.environment import ROOT

SR=16000
CAP=24*1024*1024
MAX_SECONDS=30
MODES={"identity":"原样读取","resample8k":"8 kHz 往返","gain05":"音量减半","lowpass3k":"低通 3 kHz",
       "highpass300":"高通 300 Hz","noise30db":"加噪 30 dB","band300_3k":"电话频带"}
FF=ROOT/"labpack/bins/ffmpeg.exe" if os.name=="nt" else None
if os.name=="nt" and not FF.is_file():FF=None
if not FF:FF=shutil.which("ffmpeg")
if FF:
    MODES.update(opus24="Opus 24 kb/s",mp3_64k="MP3 64 kb/s")

class InputError(ValueError):pass

def sha(raw):return hashlib.sha256(raw).hexdigest()
def base64str(raw):return base64.b64encode(raw).decode("ascii")

def pcm(x,sr=SR):
    if x.ndim!=1 or not len(x) or not np.isfinite(x).all():raise InputError("音频含无效采样。")
    f=io.BytesIO()
    sf.write(f,x,sr,format="WAV",subtype="PCM_16")
    f.seek(0)
    return sf.read(f,dtype="float32")[0], f.getvalue()

def parse(raw,max_time=MAX_SECONDS):
    """Audio bytes only. File names and URLs are never interpreted as paths."""
    if not raw or len(raw)>CAP:raise InputError("请选择非空音频，大小上限为 24 MiB。")
    try:
        with sf.SoundFile(io.BytesIO(raw)) as f:
            sr,n,c,typ=f.samplerate,f.frames,f.channels,f.format
            if typ not in {"WAV","WAVEX","FLAC","OGG","MP3","AIFF","RF64"}:
                raise InputError("请使用 WAV、FLAC、MP3、OGG 或 AIFF 格式。")
            if not 8000<=sr<=192000 or c not in (1,2):
                raise InputError("请使用 8 至 192 kHz 的单声道或双声道录音。")
            if not .5*sr<=n<=max_time*sr:raise InputError(f"录音需在 0.5 至 {max_time} 秒之间，程序不会自动截断。")
            x=f.read(n,dtype="float32",always_2d=True)
            if len(x)!=n:raise InputError("文件未读完，请重新导出音频。")
    except InputError:raise
    except (RuntimeError,ValueError,TypeError,OverflowError,MemoryError,OSError) as e:
        raise InputError("无法读取音频，请检查文件内容或转为 PCM WAV。") from e
    x=x[:,0].copy()
    if not np.isfinite(x).all() or np.max(np.abs(x))>4:
        raise InputError("输入含有非有限值或异常大的浮点采样。")
    policy="native"
    if sr!=SR:
        # Bound the polyphase kernel for unusual, nearly coprime rate pairs.
        if (sr//math.gcd(sr,SR))*(SR//math.gcd(sr,SR))<=200000:
            import torch,torchaudio
            x=torchaudio.functional.resample(torch.from_numpy(x),sr,SR).numpy()
            policy="torchaudio"
        else:
            from scipy.signal import resample_poly
            k=math.gcd(sr,SR)
            x=resample_poly(x,SR//k,sr//k)
            policy="scipy_poly"
    clip=float(np.mean(np.abs(x)>=1))
    x,b=pcm(x)
    if len(x)<8000 or not np.isfinite(x).all() or float(np.std(x))<1e-5:
        raise InputError("没有检测到有效波形。请检查音量和第一声道，或更换录音。")
    return x,b,dict(sample_rate=sr,channels=c,frames=n,format=typ,duration=n/sr,sha256=sha(raw),
                    resampler=policy,policy="first channel",clip_before_pcm=clip,pcm_sha256=sha(b))

def spectral(x):
    """Windowed 32 ms spectra. Pool a fixed 0–8 kHz / −90 to 0 dB scale."""
    n=512
    cols=min(420,1+len(x)//128)
    idx=np.linspace(0,len(x)-n,cols,dtype=np.int32)[:,None]+np.arange(n)[None,:]
    win=np.hanning(n)
    spec=np.abs(np.fft.rfft(x[idx]*win,axis=1))[:,:256]*(2/win.sum())
    db=20*np.log10(np.maximum(1e-7,spec.reshape(cols,128,2).max(axis=2)))
    q=np.rint(np.clip((db+90)/90,0,1)*255).astype(np.uint8)
    lines=min(800,len(x)//2)
    vals=x[:(len(x)//lines)*lines].reshape(lines,-1) if len(x)%lines==0 else None
    if vals is None:
        cuts=np.linspace(0,len(x),lines+1,dtype=int)[:-1]
        low,high=np.minimum.reduceat(x,cuts),np.maximum.reduceat(x,cuts)
    else:
        low,high=vals.min(1),vals.max(1)
    peaks=np.stack([low,high],axis=1)
    return dict(wave=np.round(peaks.astype("float64"),5).tolist(),fft=dict(width=cols,height=128,
                column_major=base64str(q.tobytes()),db_floor=-90,nyquist=8000))

def transform(x,key):
    if key not in MODES:raise InputError("未提供该处理方式。请重新选择。")
    if key in ("mp3_64k","opus24"):
        from lab.trial import transcode
        with tempfile.TemporaryDirectory(prefix="vm-edit-") as d:
            d=Path(d)
            src=d/"src.wav";out=d/"out.wav"
            src.write_bytes(pcm(x)[1])
            if key=="opus24":
                transcode(str(FF),src,d/"audio.opus",out)
            else:
                mid=d/"audio.mp3"
                for inp,options,dst in [(src,["-c:a","libmp3lame","-b:a","64k"],mid),(mid,["-ar","16000","-ac","1"],out)]:
                    subprocess.run([str(FF),"-nostdin","-loglevel","error","-i",str(inp),*options,str(dst)],timeout=45,check=True,capture_output=True)
            y=sf.read(out,dtype="float32")[0]
    else:
        from vmkit.attacks import apply
        y=apply(x,key,2025)
    return pcm(y)
