"""Linux single-card runner. No waiting or automatic restart. Exit 75 on busy/unknown state."""
import argparse, os, signal, subprocess, sys, time, re, fcntl, stat
from pathlib import Path

class Busy(RuntimeError):pass
def smi(*args):
    try:
        return subprocess.check_output(['nvidia-smi',*args],stderr=subprocess.STDOUT,text=True,timeout=2).strip()
    except Exception as e:raise Busy('GPU telemetry unavailable') from e
def gpu():
    rows=smi('--query-gpu=uuid,utilization.gpu,memory.used,mig.mode.current','--format=csv,noheader,nounits').splitlines()
    if len(rows)!=1:raise Busy('Use an instance exposing exactly one non-MIG GPU')
    uid,u,m,mig=(k.strip() for k in rows[0].split(','))
    if not re.fullmatch(r'GPU-[\da-fA-F-]+',uid) or not u.isdigit() or not m.isdigit() or mig not in ('Disabled','[N/A]','N/A','[Not Supported]'):
        raise Busy('Unknown card state or MIG')
    return uid,int(u),int(m)
def pids():
    res=smi('--query-compute-apps=pid','--format=csv,noheader,nounits')
    if any(not l.strip().isdigit() for l in res.splitlines()):raise Busy('Unknown process list')
    ids={int(l) for l in res.splitlines()}
    # Verify graphics processes as well. Never infer that an invisible PID belongs to us.
    table=smi()
    if 'Processes:' not in table:raise Busy('No process table')
    table=table.split('Processes:')[-1]
    found=0
    for line in table.splitlines():
        if not re.match(r'^\|\s*\d',line):continue
        found+=1
        match=re.search(r'\s(\d+)\s+(?:C|G|C\+G|M|M\+C|M\+G|M\+C\+G)\s+',line)
        if not match:raise Busy('Unknown process table format')
        ids.add(int(match.group(1)))
    if not found and 'No running processes found' not in table:raise Busy('GPU process visibility cannot be verified')
    return ids
def own(pid,leader):
    try:
        # With PID namespaces the host PID may differ. Refuse if identity cannot be proven.
        ns=[l for l in Path('/proc/%d/status'%pid).read_text().splitlines() if l.startswith('NSpid:')]
        return bool(ns and list(map(int,ns[0].split()[1:]))==[pid] and os.getpgid(pid)==leader)
    except (ProcessLookupError,OSError):return False
def check(leader=None,previous=None):
    uid,u,m=gpu()
    if previous is not None and previous!=uid:raise Busy('GPU changed')
    active=pids()
    if leader is None or not active:
        if active or u>0 or m>128:raise Busy('GPU already busy or not visible')
    elif not all(own(pid,leader) for pid in active):raise Busy('Another GPU process or unknown PID observed')
    return uid
def stop(child):
    if child is None:return
    try:os.killpg(child.pid,signal.SIGKILL)
    except ProcessLookupError:pass
    try:child.wait(timeout=3)
    except subprocess.TimeoutExpired:pass
def main():
    args=sys.argv[1:]
    if args[:1]==['--']:args=args[1:]
    if not args:raise SystemExit('idle_only.py -- command args ...')
    if sys.platform!='linux':raise SystemExit('Linux only')
    def interrupt(*args):raise Busy('Interrupted')
    for sig in [signal.SIGTERM,signal.SIGHUP,signal.SIGINT]:signal.signal(sig,interrupt)
    child=None
    try:
        uid=check()
        mask=os.environ.get('CUDA_VISIBLE_DEVICES')
        if mask not in (None,'0',uid):raise Busy('Respecting existing device restriction')
        lock=os.open('/tmp/vmguard-'+uid,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
        if not stat.S_ISREG(os.fstat(lock).st_mode):raise Busy('Bad lock file')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for _ in range(5):
            time.sleep(1)
            check(previous=uid)
        child=subprocess.Popen(args,start_new_session=True,env={**os.environ,'CUDA_VISIBLE_DEVICES':uid})
        while child.poll() is None:
            check(child.pid,uid)
            time.sleep(.35)
        return child.returncode
    except (Busy,OSError,ValueError) as e:
        print('idle_only stopped:',e,file=sys.stderr,flush=True)
        return 75
    finally:
        stop(child)
if __name__=='__main__':sys.exit(main())
