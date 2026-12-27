"""One CPU model for the course site, the demo and the workbench."""
from pathlib import Path
import argparse, os, signal, sys, threading, ctypes
from contextlib import ExitStack

def main():
    p=argparse.ArgumentParser()
    p.add_argument("root", type=Path, help="Unpacked VoiceMark-BitCS directory")
    p.add_argument("--course", type=int, default=17862)
    p.add_argument("--studio", type=int, default=17863)
    a=p.parse_args()
    if a.course==a.studio or not all(1024<=v<=65535 for v in (a.course,a.studio)):
        p.error("Choose two different unprivileged ports.")
    root=a.root.resolve()
    os.chdir(root)
    sys.path[:0]=[str(root/"VoiceMark"),str(root/"VoiceMark/core"),str(root)]
    from studio.environment import setup
    device=setup("cpu",2)
    from studio.server import Engine, Catalog, LocalServer, Handler
    # Preload the workbench's verified vmkit.model before the course imports.
    from run_course import Gateway,course,live
    engine=Engine(device,2)
    model=engine.net

    # Keep the original local UI intact. Only the cloud responses get these labels.
    class CloudHandler(Handler):
        def send(self,status,b,typ="application/json; charset=utf-8",extra=None):
            if status==200 and isinstance(b,bytes) and self.path.split("?",1)[0] in (
                "/", "/index.html", "/app.js", "/registry.js", "/research.js",
                "/trace.js", "/recount.js"
            ):
                text=b.decode("utf8")
                for old,new in [
                    ("仅在本机推理，音频不上传至云端","提交的录音将通过 SSH 转发至华为云 ECS 推理，请仅上传有权使用的录音。"),
                    ("本地实验系统","华为云 ECS"),
                    ("CPU · 本机","CPU · 华为云 ECS"),
                    ("本机实际计算","在华为云 ECS 上计算"),
                    ("本机模型与设备","华为云模型与设备"),
                    ("只有本机接收这次计算。","本次核对由华为云 ECS 处理。"),
                    ("关闭启动窗口会停止本机服务。","关闭 SSH 转发窗口会断开连接。"),
                    ("无法连接本机服务。请通过“启动工作台.cmd”打开。","无法连接华为云服务，请检查 SSH 转发。"),
                    ("本机 F5-TTS","扩展版的 F5-TTS"),
                    ("本机读取登记编号","云端读取登记编号"),
                    ("本机频谱","频谱"),
                    ("来源于本机完成的推理","来自归档的推理结果"),
                    ("只把摘要发给本机服务","只把摘要发给云端服务"),
                    ("本机没有可核对","云端没有可核对"),
                    ('<fieldset id="controlSet">','<fieldset id="controlSet" disabled>'),
                    ("await loadExample(config.examples[0])", "await loadExample(config.examples[0]); $('#controlSet').disabled=false"),
                    ('<button data-act="clone" aria-pressed="false"><i data-i="mic2"></i>现场克隆</button>',
                     '<button type="button" id="archivedClones"><i data-i="mic2"></i>克隆试听</button>'),
                    ("async function start(){","document.getElementById('archivedClones').onclick=()=>{location.hash='clone'};\nasync function start(){")
                ]:
                    text=text.replace(old,new)
                b=text.encode("utf8")
            return super().send(status,b,typ,extra)

    class CloudPortal(Gateway):
        def respond(self,status,data,mime="application/json",extra=None):
            if isinstance(data,dict) and self.path=="/methods/voicemark_a021.json":
                data["runtime"]="华为云 ECS · CPU"
                for example in data.get("examples",[]):
                    example["description"]=example.get("description","").replace("本机回读","样例回读")
            return super().respond(status,data,mime,extra)

    # Release unused native buffers between CPU requests on small Linux instances.
    trim=getattr(ctypes.CDLL(None),"malloc_trim",None) if sys.platform.startswith("linux") else None
    if trim is not None:
        trim.argtypes=[ctypes.c_size_t]
        trim(0)
    live.THREADS=2
    live.ASSETS=root/"code/assets"
    gate=engine.lock
    class InferenceLock:
        def acquire(self,blocking=True,timeout=-1):
            # A client may start its next request before the previous handler
            # has released memory after returning the HTTP response.
            if not blocking:
                return gate.acquire(timeout=1.0)
            return gate.acquire(blocking,timeout)
        def locked(self):return gate.locked()
        def release(self):
            try:
                if trim is not None:trim(0)
            finally:gate.release()
        def __enter__(self):return self.acquire()
        def __exit__(self,*args):self.release()
    live.LOCK=course.BUSY=engine.lock=InferenceLock()
    live.MODELS["VoiceMark"]=(lambda x,b:model.embed(x,b)["recon_wm"],model.decode)
    original=live.process
    def process(raw,method,mode,expected,bank):
        if method!="VoiceMark":
            raise ValueError("Only VoiceMark is installed.")
        return original(raw,method,mode,expected,bank)
    live.process=process
    course.ORIGINS.clear()
    course.ORIGINS.update(f"http://{h}:{a.course}" for h in ("127.0.0.1","localhost"))
    with ExitStack() as group:
        portal=group.enter_context(course.Server(("127.0.0.1",a.course),CloudPortal))
        portal.infer=process
        studio=group.enter_context(LocalServer(a.studio,engine,Catalog()))
        studio.RequestHandlerClass=CloudHandler
        quit_event=threading.Event()
        for s in (signal.SIGTERM,signal.SIGINT):
            signal.signal(s,lambda *args:quit_event.set())
        servers=[portal,studio]
        threads=[threading.Thread(target=s.serve_forever,daemon=True) for s in servers]
        for t in threads:t.start()
        print(f"VoiceMark ready: course + /demo 127.0.0.1:{a.course}, workbench 127.0.0.1:{a.studio}",flush=True)
        try:
            while not quit_event.wait(2):
                if not all(t.is_alive() for t in threads):
                    raise RuntimeError("HTTP listener terminated")
        finally:
            for s,t in zip(servers,threads):
                if t.is_alive():s.shutdown()
            for t in threads:t.join(3)

if __name__=="__main__":
    main()
