"""Select only a known idle physical GPU. Check NVML in a parent throughout the child job.
Set HOME, TMPDIR, cache roots and working directory to the assigned project before launch.
Host PID and container PID can differ. Identify the unique context after the worker's
known live CUDA allocation while checking both compute and graphics processes."""
from pathlib import Path
import sys,os,time,fcntl,ctypes as c,signal,subprocess,re,json
class Busy(RuntimeError):pass
class Proc(c.Structure):
    _fields_=[('pid',c.c_uint),('used',c.c_ulonglong),('instance',c.c_uint),('compute_instance',c.c_uint)]
class Util(c.Structure):
    _fields_=[('gpu',c.c_uint),('memory',c.c_uint)]
class Mem(c.Structure):
    _fields_=[('version',c.c_uint),('total',c.c_ulonglong),('reserved',c.c_ulonglong),('free',c.c_ulonglong),('used',c.c_ulonglong)]
class Device:
    def call(self,fn,*args):
        code=getattr(self.lib,fn)(*args)
        if code!=0:raise Busy(f'{fn}: telemetry error {code}')
    def __init__(self,uid):
        self.lib=c.CDLL('libnvidia-ml.so.1')
        self.call('nvmlInit_v2')
        self.h=c.c_void_p()
        self.call('nvmlDeviceGetHandleByUUID',uid.encode('ascii'),c.byref(self.h))
    def pids(self,kind):
        n=c.c_uint(64);buf=(Proc*64)()
        self.call('nvmlDeviceGet'+kind+'RunningProcesses_v2',self.h,c.byref(n),buf)
        return {int(x.pid):int(x.used) for x in buf[:n.value]}
    def status(self):
        a=self.pids('Compute')
        if self.pids('Graphics'):raise Busy('graphics activity')
        if len(a)>1:raise Busy('another GPU process detected')
        return a
    def idle(self):
        u=Util();m=Mem();m.version=c.sizeof(m)|(2<<24)
        self.call('nvmlDeviceGetUtilizationRates',self.h,c.byref(u))
        self.call('nvmlDeviceGetMemoryInfo_v2',self.h,c.byref(m))
        if self.status() or u.gpu or m.used>128*1024**2:raise Busy('GPU not idle')
def child():
    uid=os.environ['CUDA_VISIBLE_DEVICES']
    fd=int(os.environ['VM_GUARD_FD'])
    import torch,runpy
    dev=Device(uid)
    dev.idle()
    if torch.cuda.device_count()!=1:raise Busy('expected one visible device')
    dev.idle()
    os.write(fd,b'start\n')
    proof=torch.ones(1024*1024,dtype=torch.float32,device='cuda')
    torch.cuda.synchronize()
    current=dev.status()
    if len(current)!=1 or next(iter(current.values()))<proof.numel()*4:raise Busy('cannot identify unique live CUDA process')
    hostpid=next(iter(current))
    os.write(fd,(str(hostpid)+'\n').encode())
    print('GPU worker',os.getpid(),'host PID',hostpid,'device',torch.cuda.get_device_name(0),'torch',torch.__version__,flush=True)
    sys.argv=sys.argv[2:]
    sys.path.insert(0,str(Path(sys.argv[0]).resolve().parent))
    runpy.run_path(sys.argv[0],run_name='__main__')
    torch.cuda.synchronize()
    os.write(fd,b'done\n')
def main():
    uid=sys.argv[1]
    if not re.fullmatch(r'GPU-[0-9a-f-]+',uid):raise Busy('invalid UUID')
    if os.getenv('CUDA_VISIBLE_DEVICES') not in (None,'-1',uid):raise Busy('respect existing GPU restriction')
    root=Path(os.environ['TMPDIR']).resolve(strict=True)
    if root==Path('/tmp'):raise Busy('choose a dedicated TMPDIR for the project')
    fd=os.open(root/('cuda-'+uid+'.lock'),os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    info=subprocess.check_output(['nvidia-smi','-i',uid,'--query-gpu=index,uuid,mig.mode.current','--format=csv,noheader'],timeout=5,text=True)
    parts=[k.strip() for k in info.split(',')]
    if parts!=[os.environ['VM_GPU_INDEX'],uid,'Disabled']:raise Busy('unexpected GPU or MIG')
    dev=Device(uid)
    for i in range(26):
        dev.idle()
        if i<25:time.sleep(.2)
    print('Idle for 5 seconds, assigned',info.strip(),time.strftime('%FT%TZ',time.gmtime()),flush=True)
    def stop(*_):raise Busy('interrupted')
    for sig in (signal.SIGTERM,signal.SIGHUP,signal.SIGINT):signal.signal(sig,stop)
    def pdeath():
        if c.CDLL(None).prctl(1,signal.SIGKILL,0,0,0)!=0:os._exit(75)
    rd,wr=os.pipe()
    env={**os.environ,'CUDA_VISIBLE_DEVICES':uid,'CUDA_DEVICE_ORDER':'PCI_BUS_ID','VM_GUARD_FD':str(wr)}
    proc=subprocess.Popen([sys.executable,'-Bsu',__file__,'worker']+sys.argv[2:],pass_fds=(wr,),start_new_session=True,env=env,preexec_fn=pdeath)
    os.close(wr);os.set_blocking(rd,False)
    locked=None;candidate=None;start=None;done=False
    try:
        while proc.poll() is None:
            try:
                lines=os.read(rd,2048).decode().splitlines()
            except BlockingIOError:lines=[]
            for msg in lines:
                if msg=='start':start=time.monotonic()
                elif msg=='done':done=True
                else:locked=int(msg)
            active=dev.status()
            if active:
                k=next(iter(active))
                if start is None:raise Busy('process during initialization')
                if candidate!=None and candidate!=k:raise Busy('GPU context changed')
                candidate=k
                if locked!=None and k!=locked:raise Busy('foreign process')
            if locked is not None and not active and not done and proc.poll() is None:
                time.sleep(.06)
                if proc.poll() is None and not dev.status() and b'done' not in (os.read(rd,2048) or b''):raise Busy('lost GPU context')
            if start and not locked and time.monotonic()-start>12:raise Busy('CUDA identification timeout')
            time.sleep(.12)
        code=proc.wait()
        if code==0 and locked is None:raise Busy('worker not verified')
        return code
    finally:
        if proc.poll() is None:
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            proc.wait(timeout=5)
        os.close(rd)
if __name__=='__main__':
    try:
        if sys.argv[1]=='worker':child()
        else:sys.exit(main())
    except Busy as exc:print('stopped',exc,flush=True);sys.exit(75)
