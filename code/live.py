"""Serve the existing VoiceMark demo and real local watermark inference."""
import argparse, base64, io, json, math, os, re, sys, tempfile, threading, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

CODE=Path(__file__).resolve().parent
ROOT=CODE.parent
sys.path.insert(0,str(CODE))
from registry_eval import decide
MAX=8*1024**2
MODELS={}
LOCK=threading.Lock()
NAMES=('VoiceMark','AudioSeal','WavMark')
def audio_bytes(path):
    return base64.b64encode(path.read_bytes()).decode('ascii')
def voice_assets(root):
    """Use the course assets first. Only fall back when both old weights are absent."""
    root = Path(root).resolve()
    old = CODE / 'assets'
    weights = ('voicemark/voicemark.pth',
               'voicemark/speechtokenizer/pretrained_model/SpeechTokenizer.pt')
    new = ROOT / 'VoiceMark' / 'core' / 'assets'
    if (root == old and not any((root / k).exists() for k in weights)
            and all((new / k).is_file() for k in weights)):
        return new
    return root


def get_engine(name):
    if name not in MODELS:
        if name=='VoiceMark':
            from vmkit.model import VoiceMark
            model=VoiceMark(voice_assets(ASSETS)/'voicemark',device='cpu',threads=THREADS)
            pair=(lambda x,b:model.embed(x,b)['recon_wm'],model.decode)
        else:
            import compare
            keys=['generator_base.pth','detector_base.pth'] if name=='AudioSeal' else [compare.F]
            for k in keys:
                if not (ASSETS/'extra'/k).is_file():
                    raise RuntimeError('该方法尚未安装权重。请运行 python -B code/prepare.py --all')
            pair=(compare.load_as if name=='AudioSeal' else compare.load_wav)(ASSETS/'extra')
        MODELS[name]=pair
    return MODELS[name]
def process(raw,method,mode,expected,bank):
    if method not in NAMES or mode not in ('embed','detect'):
        raise ValueError('方法或操作无效')
    if not re.fullmatch('[01]{16}',expected) and (mode=='embed' or expected):
        raise ValueError('请输入 16 位 0 或 1')
    if len(bank)>100 or any(not re.fullmatch('[01]{16}',v) for v in bank):
        raise ValueError('登记表限 100 个 16 位二进制编号')
    if len(raw)>MAX or raw[:4]!=b'RIFF' or raw[8:12]!=b'WAVE':
        raise ValueError('请选择不超过 8 MiB 的 WAV 文件')
    import torch, soundfile as sf, numpy as np
    torch.set_num_threads(THREADS)
    from vmkit.model import load_audio, save_audio
    try:
        info=sf.info(io.BytesIO(raw))
    except Exception as e:
        raise ValueError('无法解析 WAV，请重新导出 PCM WAV') from e
    if info.channels not in (1,2) or info.samplerate not in (8000,12000,16000,22050,24000,32000,44100,48000) or not (2<=info.duration<=30):
        raise ValueError('请使用 2–30 秒单声道或双声道 WAV，建议 16 kHz')
    with tempfile.TemporaryDirectory(prefix='vm_audio_') as d,torch.inference_mode():
        clean=Path(d)/'source.wav'
        clean.write_bytes(raw)
        try:
            x=load_audio(clean)
        except Exception as exc:
            raise ValueError('语音为空、损坏或超过时长限制') from exc
        encoder,decoder=get_engine(method)
        answer={'method':method,'mode':mode,'input_seconds':round(len(x)/16000,3)}
        if mode=='embed':
            out=Path(d)/'marked.wav'
            signal=encoder(x,expected)
            if not np.isfinite(signal).all():raise ValueError('模型输出异常，请尝试另一段语音')
            answer['clipping_fraction']=save_audio(out,signal)
            x=load_audio(out,31)
            answer['wav_base64']=audio_bytes(out)
        score,pred=decoder(x)
        if score is not None and not math.isfinite(score):raise ValueError('模型分数无效')
        hits=None if not expected or pred is None else sum(a==b for a,b in zip(expected,pred))
        match=None
        if bank and method=='VoiceMark' and pred:
            idx=decide(score,pred,bank)
            match=idx+1 if idx is not None else 0
        answer.update(score=score,bits=pred,correct=hits,registry_row=match)
        return answer
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,code,data,mime='application/json'):
        if isinstance(data,dict):
            data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode('utf-8')
        self.send_response(code)
        for k,v in [('Content-Type',mime),('Content-Length',str(len(data))),('Cache-Control','no-store'),('X-Content-Type-Options','nosniff'),('X-Frame-Options','DENY')]:
            self.send_header(k,v)
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        uri=urlsplit(self.path).path
        if uri=='/':self.send(200,HTML,'text/html; charset=utf-8')
        elif uri=='/api/health':self.send(200,{'status':'ok','available':READY,'version':1})
        elif uri=='/api/sample':self.send(200,SAMPLE,'audio/wav')
        elif uri=='/favicon.ico':self.send(204,b'')
        else:self.send(404,{'error':'未知路径'})
    def do_POST(self):
        try:
            if self.path!='/api/process':return self.send(404,{'error':'未知路径'})
            origin=self.headers.get('Origin')
            if (origin and urlsplit(origin).netloc!=self.headers.get('Host')) or self.headers.get('X-VM-Client')!='1':
                return self.send(403,{'error':'请从同源页面或配套 API 发送请求'})
            size=int(self.headers.get('Content-Length','0'))
            if size<44 or size>MAX:return self.send(413,{'error':'上传限 8 MiB'})
            blob=self.rfile.read(size)
            if not LOCK.acquire(blocking=False):return self.send(429,{'error':'设备正在处理另一段音频，请稍后重试'})
            try:
                result=process(blob,self.headers.get('X-Method','VoiceMark'),self.headers.get('X-Action','detect'),self.headers.get('X-Expected',''),self.headers.get('X-Bank','').split())
            finally:LOCK.release()
            self.send(200,result)
        except (BrokenPipeError,ConnectionResetError):return
        except ValueError as e:self.send(400,{'error':str(e)})
        except Exception as exc:
            print('Inference:',type(exc).__name__,str(exc)[:230],file=sys.stderr,flush=True)
            self.send(503,{'error':'模型未就绪或推理失败。请检查服务终端、依赖和权重校验。'})
def main():
    global HTML,ASSETS,THREADS,SAMPLE,READY
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int,default=7860)
    ap.add_argument('--assets',type=Path,default=CODE/'assets')
    ap.add_argument('--html',type=Path,default=ROOT/'02_VoiceMark_Demo.html')
    ap.add_argument('--threads',type=int,default=3)
    args=ap.parse_args()
    ASSETS=args.assets.resolve()
    if not 1<=args.threads<=8:ap.error('threads must be 1..8')
    THREADS=args.threads
    os.environ['CUDA_VISIBLE_DEVICES']='-1'
    os.environ['OMP_NUM_THREADS']=str(THREADS)
    os.environ['MKL_NUM_THREADS']=str(THREADS)
    from vmkit.assets import verify_group
    verify_group(voice_assets(ASSETS)/'voicemark')
    HTML=args.html.read_bytes()
    SAMPLE=(ASSETS/'voicemark/audios/1.wav').read_bytes()
    import torch
    torch.set_num_threads(THREADS)
    READY=['VoiceMark']
    from importlib.util import find_spec
    if find_spec('julius'):
        if find_spec('audioseal') and all((ASSETS/'extra'/n).is_file() for n in ('generator_base.pth','detector_base.pth')):READY.append('AudioSeal')
        if find_spec('wavmark') and list((ASSETS/'extra').glob('step59000*.model.pkl')):READY.append('WavMark')
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as httpd:
        print(f'VoiceMark UI ready: http://127.0.0.1:{httpd.server_port}/',READY,flush=True)
        try:httpd.serve_forever()
        except KeyboardInterrupt:pass
if __name__=='__main__':main()
