"""Loopback HTTP interface. Browser and CLI use exactly the same inference engine."""
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit,parse_qs
from email.parser import BytesParser
from email.policy import default
import json,secrets,threading,time,traceback,webbrowser,os,re,sys
from studio.environment import ROOT
from studio.catalog import Catalog,load_json
from studio.engine import Engine,clone_enabled,lite
from studio.live import run as run_standard
from studio.layers import run as run_layers
from studio.decision import LABELS,RADIUS,THRESHOLD
from studio.signal import CAP,MODES,InputError,MAX_SECONDS

PUBLIC=ROOT/"public"
TYPES={".html":"text/html; charset=utf-8",".css":"text/css; charset=utf-8",".js":"text/javascript; charset=utf-8",
       ".svg":"image/svg+xml",".ico":"image/x-icon",".png":"image/png",".woff2":"font/woff2",".json":"application/json; charset=utf-8"}
MIME="application/json; charset=utf-8"
OPERATIONS={"/api/embed","/api/detect","/api/clone","/api/edit","/api/pair","/api/layers"}
MAX_BODY=CAP+65536

def unbox(content_type,raw,query):
    fields={k:v for k,v in query.items() if k in ("bits","effect","ref","target","unknown","case_mode","audit","levels")}
    if content_type.lower().startswith("multipart/form-data"):
        if len(content_type)>250:raise InputError("表单头过长。")
        obj=BytesParser(policy=default).parsebytes(b"Content-Type: "+content_type.encode("latin-1")+b"\r\n\r\n"+raw)
        if not obj.is_multipart() or len(obj.get_payload())>6:raise InputError("表单格式错误。")
        data=None
        for part in obj.iter_parts():
            name=part.get_param("name",header="content-disposition")
            value=part.get_payload(decode=True)
            if value is None:raise InputError("不支持嵌套表单。")
            if name in ("audio","file") and data is None:
                data=value
            elif name in ("bits","effect","ref","target","unknown","case_mode","audit","levels") and name not in fields and len(value)<2048:
                fields[name]=value.decode("utf8")
            else:raise InputError("请检查表单是否有重复或多余字段。")
        raw=data
    if not raw or len(raw)>CAP:raise InputError("请选择不超过 24 MiB 的录音。")
    return raw,fields

def run_live(engine,action,audio,fields,notify=lambda phase:None):
    if action=="layers":return run_layers(engine,audio,fields,notify)
    if "levels" in fields:raise InputError("层开关只用于分层对照。")
    return run_standard(engine,action,audio,fields,notify)

class Busy(Exception):pass

class Tasks:
    def __init__(self,engine):
        self.net=engine
        self.jobs={}
        self.gate=threading.Lock()
        self.slots=threading.BoundedSemaphore(3)
    def submit(self,action,audio,fields):
        if not self.slots.acquire(blocking=False):raise Busy
        try:
            with self.gate:
                self.expire()
                if len(self.jobs)>=6:raise Busy
                token=secrets.token_hex(16)
                self.jobs[token]=dict(phase="wait",state="pending",at=time.monotonic())
        except BaseException:
            self.slots.release()
            raise
        def notify(phase):
            with self.gate:self.jobs[token].update(phase=phase,state="running")
        def do():
            try:
                response=run_live(self.net,action,audio,fields,notify)
                payload=dict(state="done",result=response)
            except InputError as e:payload=dict(state="error",error=str(e))
            except Exception:
                traceback.print_exc()
                payload=dict(state="error",error="推理中断。请查看启动窗口，确认模型完整、内存充足。")
            finally:self.slots.release()
            with self.gate:self.jobs[token]={**payload,"finished":time.monotonic()}
        threading.Thread(target=do,daemon=True).start()
        return token
    def expire(self):
        for k in list(self.jobs):
            t=self.jobs[k].get("finished")
            if t and time.monotonic()-t>120:self.jobs.pop(k)
    def poll(self,key):
        with self.gate:
            self.expire()
            job=self.jobs.get(key)
            if job is None:return None
            if "finished" in job:
                self.jobs.pop(key)
                return {k:v for k,v in job.items() if k!="finished"}
            return dict(phase=job["phase"],state=job["state"],seconds=time.monotonic()-job["at"])

class LocalServer(ThreadingHTTPServer):
    # Cold tabs request the whole ES-module tree concurrently. Keep the small
    # inference queue unchanged, but allow short bursts of local connections.
    request_queue_size=64
    daemon_threads=True
    allow_reuse_address=False
    def __init__(self,port,engine,catalog):
        super().__init__(("127.0.0.1",port),Handler)
        self.catalog=catalog
        self.net=engine
        self.tasks=Tasks(engine)
        self.readers=threading.BoundedSemaphore(5)
        self.allowed={f"{host}:{self.server_port}" for host in ("127.0.0.1","localhost")}
        self.static={"/"+p.name:p for p in PUBLIC.iterdir() if p.is_file() and p.suffix in TYPES}
        self.static["/"]=PUBLIC/"index.html"
    def service_actions(self):
        with self.tasks.gate:self.tasks.expire()

class Handler(BaseHTTPRequestHandler):
    server_version="VoiceMark/2"
    sys_version=""
    def setup(self):
        super().setup()
        self.connection.settimeout(45)
    def log_message(self,*args):
        pass # Do not write request URLs, audio or speech transcripts to disk.
    def send(self,status,b,typ=MIME,extra=None):
        if isinstance(b,(dict,list)):
            b=json.dumps(b,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode("utf8")
        self.send_response(status)
        self.send_header("Content-Type",typ)
        self.send_header("Content-Length",str(len(b)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Permissions-Policy","microphone=(self), camera=(), geolocation=()")
        self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers()
        if self.command!="HEAD":self.wfile.write(b)
    def fail(self,code,err):
        pending=getattr(self,"unread_upload",0)
        if pending:
            return self.reject_upload(pending,code,err)
        self.send(code,dict(error=err))

    def read_upload(self,size):
        data=self.rfile.read(size)
        self.unread_upload=size-len(data)
        return data
    def reject_upload(self,size,code,message):
        # On Windows, closing the connection with unread body bytes can erase
        # the response. Send the error, then drain at most one bounded request.
        import socket
        self.close_connection=True
        self.unread_upload=0
        self.send(code,dict(error=message))
        try:
            self.wfile.flush()
            self.connection.shutdown(socket.SHUT_WR)
            remaining=min(max(0,size),MAX_BODY+65536)
            end=time.monotonic()+1
            while remaining and time.monotonic()<end:
                self.connection.settimeout(.3)
                block=self.rfile.read1(min(65536,remaining))
                if not block:break
                remaining-=len(block)
        except (OSError,ValueError):pass

    def safe(self):
        host=self.headers.get("Host","").lower()
        if host not in self.server.allowed:return False
        origin=self.headers.get("Origin")
        if origin and origin.lower()!="http://"+host:return False
        return self.headers.get("Sec-Fetch-Site","none") in ("none","same-origin")
    def getpath(self):
        if not self.safe():
            self.fail(403,"仅允许本机同源访问。")
            return None
        url=urlsplit(self.path)
        if len(self.path)>4096 or url.netloc or url.scheme:
            self.fail(400,"请求路径错误。");return None
        parts=parse_qs(url.query,max_num_fields=16)
        if any(len(v)!=1 for v in parts.values()):raise ValueError("Repeated argument")
        return url.path,{k:v[0] for k,v in parts.items()}
    def do_HEAD(self):self.do_GET()
    def do_GET(self):
        try:
            req=self.getpath()
            if req is None:return
            path,q=req
            cat=self.server.catalog
            if path in self.server.static:
                item=self.server.static[path]
                if item.is_file():return self.send(200,item.read_bytes(),TYPES[item.suffix])
            if path=="/api/health":
                return self.send(200,dict(status="ready",model=self.server.net.about,artifacts=cat.ready,
                               audio=cat.has_audio,compact=len(cat.compact),clone=clone_enabled(),max_seconds=MAX_SECONDS,
                               local_waves=None if cat.has_audio else sorted(cat.compact),
                               examples=cat.examples,labels=LABELS,gate=THRESHOLD,radius=RADIUS,
                               effects=MODES,rows=len(cat.rows),archive=cat.archive.ready,acceptance=cat.acceptance))
            if path=="/api/acceptance.flac":
                raw=cat.fixture()
                if raw is None:return self.fail(404,"当前目录未附验收录音。")
                return self.send(200,raw,"audio/flac")
            if path=="/api/facets":
                return self.send(200,cat.facets(q.get("bucket","all")))
            if path.startswith("/api/spectrum/"):
                from studio.signal import parse,spectral
                key=path.split("/")[-1]
                raw=cat.listen(key)
                if raw is None:return self.fail(404,"未找到录音。请检查 records 目录。")
                x,_,meta=parse(raw,120)
                return self.send(200,dict(**spectral(x),seconds=len(x)/16000,sha256=key))
            if path=="/api/registry":
                from studio.registry import describe,prepare
                labels=load_json(ROOT/"samples/registry100.json")
                return self.send(200,dict(labels=labels,settings=describe(prepare(labels))))
            if path=="/api/archive":
                if not cat.archive.ready:return self.fail(404,"没有与本版配套的旧表对照。")
                if "row" not in q:return self.send(200,cat.archive.stats)
                record=cat.archive.by_row.get(int(q["row"]))
                if record is None:return self.fail(404,"此条没有对应的历史表格。")
                return self.send(200,record)
            if path=="/api/trace":
                if set(q)!={"sha256"}:raise ValueError("请指定一个文件摘要。")
                from studio.provenance import lookup
                return self.send(200,lookup(cat,q["sha256"]))
            if path=="/api/reference":
                if set(q)!={"id"}:raise ValueError("请选择一个提示音编号。")
                pair=cat.reference.get(q["id"])
                if not pair:return self.fail(404,"该提示音没有长提示复验。")
                return self.send(200,dict(id=q["id"],pair=pair))
            if path=="/api/mandarin":
                from studio.mandarin import inputs
                if q:raise ValueError("普通话字错复算不接受筛选参数。")
                values=inputs(cat.rows)
                if not values["rows"]:return self.fail(404,"没有普通话转写记录。")
                return self.send(200,values)
            if path=="/api/readings":
                if set(q)!={"corpus","chain"}:raise ValueError("请指定语料和处理条件。")
                readings=cat.readings(q["corpus"],q["chain"])
                if not readings:return self.fail(404,"该条件没有实测记录。")
                codes=([v["bits"] for v in load_json(ROOT/"samples/registry100.json")]
                       if q["corpus"]=="vctk100" else list(LABELS.values()))
                return self.send(200,dict(**q,codes=codes,readings=readings))
            if path=="/api/assignments":
                if q:raise ValueError("此接口不接收筛选参数。")
                pairs=cat.assignments()
                if not pairs:return self.fail(404,"没有直接检测数据。")
                return self.send(200,pairs)
            if path=="/api/stats":return self.send(200,cat.summary)
            if path=="/api/cases":return self.send(200,cat.cases)
            if path=="/api/rows":return self.send(200,cat.page(q))
            if path=="/api/rows.csv":
                return self.send(200,cat.export(q),"text/csv; charset=utf-8",{"Content-Disposition":'attachment; filename="voicemark.csv"'})
            if path=="/api/protocol":return self.send(200,load_json(ROOT/"lab/design.json"))
            if path.startswith("/api/jobs/") and self.command!="HEAD":
                v=self.server.tasks.poll(path.split("/")[-1])
                if v is None:return self.fail(404,"任务已过期或结果已取走，请重新运行。")
                return self.send(200,v)
            if path.startswith("/api/audio/"):
                h=path.rsplit("/",1)[-1].removesuffix(".wav")
                b=cat.listen(h)
                if b is None:return self.fail(404,"未找到该样本的音频。请检查本地 records 文件夹。")
                headers={"Accept-Ranges":"bytes","Content-Disposition":f'inline; filename="vm-{h[:12]}.wav"'}
                rng=self.headers.get("Range")
                if rng:
                    match=re.fullmatch(r"bytes=(\d+)-(\d*)",rng)
                    if not match:
                        return self.send(416,b"","audio/wav",{"Content-Range":f"bytes */{len(b)}"})
                    m=int(match[1]);n=min(len(b)-1,int(match[2]) if match[2] else len(b)-1)
                    if not 0<=m<=n:
                        return self.send(416,b"","audio/wav",{"Content-Range":f"bytes */{len(b)}"})
                    headers["Content-Range"]=f"bytes {m}-{n}/{len(b)}"
                    return self.send(206,b[m:n+1],"audio/wav",headers)
                return self.send(200,b,"audio/wav",headers)
            self.fail(404,"没有这个资源。")
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError,TimeoutError):pass
        except ValueError as e:
            self.fail(400,str(e) if "文件摘要" in str(e) else "请求参数无效。")
        except Exception:
            traceback.print_exc()
            self.fail(500,"读取数据失败，请运行核验工具。")

    def do_POST(self):
        self.unread_upload=0
        try:
            # A route or parameter can fail before the request body is read.
            # Drain those requests in the same bounded way as an oversized upload.
            lengths=self.headers.get_all("Content-Length",[])
            if len(lengths)==1 and not self.headers.get("Transfer-Encoding"):
                self.unread_upload=max(0,int(lengths[0]))
            req=self.getpath()
            if req is None:return
            path,q=req
            if path not in OPERATIONS and path!="/api/registry":return self.fail(404,"没有这个操作。")
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length",[]))!=1:
                return self.fail(411,"需提供明确的文件大小。")
            size=self.unread_upload
            if path=="/api/registry":
                if self.headers.get_content_type()!="application/json":return self.reject_upload(size,415,"登记库核对需要 JSON。")
                if size>65536:return self.reject_upload(size,413,"登记数据不得超过 64 KiB。")
                if size<=0:return self.fail(400,"没有登记数据。")
                from studio.review import compare
                try:
                    def unique(pairs):
                        result=dict(pairs)
                        if len(result)!=len(pairs):raise ValueError("登记字段重复。")
                        return result
                    raw=self.read_upload(size)
                    if len(raw)!=size:raise ValueError("登记数据不完整。")
                    packet=json.loads(raw.decode("utf8"),object_pairs_hook=unique)
                    result=compare(packet)
                except (RecursionError,UnicodeError,OverflowError,json.JSONDecodeError):return self.fail(400,"登记 JSON 格式错误。")
                except ValueError as ex:return self.fail(400,str(ex))
                return self.send(200,result)
            if size>MAX_BODY:return self.reject_upload(size,413,"上传限制为 24 MiB。")
            if size<=0:return self.fail(400,"未接收到音频。")
            if not self.server.readers.acquire(blocking=False):raise Busy
            try:
                raw=self.read_upload(size)
                if len(raw)!=size:raise InputError("上传不完整。")
                audio,fields=unbox(self.headers.get("Content-Type",""),raw,q)
            finally:self.server.readers.release()
            action=path.split("/")[-1]
            if q.get("async")=="1":
                return self.send(202,dict(job=self.server.tasks.submit(action,audio,fields)))
            if not self.server.tasks.slots.acquire(blocking=False):raise Busy
            try:
                result=run_live(self.server.net,action,audio,fields)
                return self.send(200,result)
            finally:self.server.tasks.slots.release()
        except Busy:self.fail(429,"当前推理队列已满，请稍后再试。")
        except InputError as e:self.fail(400,str(e))
        except (UnicodeError,ValueError):self.fail(400,"请求参数无效。")
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError,TimeoutError):pass
        except Exception:
            traceback.print_exc()
            self.fail(500,"推理失败，详情见启动窗口。")

def serve(device,threads,port,browse=False,ready=None):
    print("正在校验模型并加载推理引擎 …",flush=True)
    engine=Engine(device,threads)
    catalog=Catalog()
    try:
        http=LocalServer(port,engine,catalog)
    except OSError:
        if port!=7860:raise
        http=LocalServer(0,engine,catalog)
    url=f"http://127.0.0.1:{http.server_port}/"
    print("\n  VoiceMark  "+url+"\n  "+str(engine.about["environment"]["gpu"] or "CPU")+" · 仅限本机使用\n  按 Ctrl+C 可停止服务。\n",flush=True)
    if ready:
        target=Path(ready)
        with target.open("x",encoding="utf8") as f:
            f.write(json.dumps({"url":url,"pid":os.getpid()}))
    if browse:webbrowser.open(url,new=2)
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:http.server_close()
