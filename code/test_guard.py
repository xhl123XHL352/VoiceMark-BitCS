from pathlib import Path
import sys, subprocess, os, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent/'package'))
import idle_only as g
def scenario(usage=0,memory=0,process='',graphic='',mig='[N/A]',monitor=None,expect=False):
    def fake(*args):
        if not args:return 'Processes:\n'+(graphic or 'No running processes found')
        if 'query-compute-apps' in args[0]:return process
        return 'GPU-11112222-0000-0000-1111-112233445566, %d, %d, %s'%(usage,memory,mig)
    g.smi=fake
    try:g.check(monitor)
    except g.Busy:assert not expect
    else:assert expect
scenario(expect=True)
scenario(usage=1)
scenario(memory=129)
scenario(process='532')
scenario(graphic='| 0 N/A N/A 532 G python 34MiB |')
scenario(graphic='unreadable')
scenario(mig='Enabled')
scenario(process='55555',monitor=os.getpid())
with tempfile.TemporaryDirectory() as d:
    fake=Path(d)/'nvidia-smi'
    idle=Path(d)/'idle'
    script="""#!/bin/sh
if [ -f '"""+str(idle)+"""' ]; then pid=; else pid=987654; fi
case "$1" in
--query-gpu=*) echo 'GPU-11112222-0000-0000-1111-112233445566, 0, 0, Disabled';;
--query-compute-apps=*) echo "$pid";;
*) echo 'Processes:';echo 'No running processes found';;
esac
"""
    fake.write_text(script);fake.chmod(0o755)
    output=Path(d)/'own'
    env={**os.environ,'PATH':d+':'+os.environ['PATH']}
    env.pop('CUDA_VISIBLE_DEVICES',None)
    command=[sys.executable,g.__file__,'--',sys.executable,'-c',f"import os,time,pathlib;pathlib.Path('{output}').write_text(str(os.getpid()));time.sleep(60)"]
    assert subprocess.run(command,env=env).returncode==75 and not output.exists()
    idle.touch()
    proc=subprocess.Popen(command,env=env)
    import time
    for _ in range(130):
        if output.exists():break
        time.sleep(.1)
    assert output.exists()
    pid=int(output.read_text())
    idle.unlink()
    assert proc.wait(timeout=5)==75 and not Path('/proc/%d'%pid).exists()
print('Guard policy and process cleanup passed in a simulated single-card environment')
