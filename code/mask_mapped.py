"""Reduced-memory CPU loading for the semantic and acoustic diffusion stages.
The checkpoint hashes are verified by mask_controls.py before model construction.
Use the normal loader for features, codes, wave synthesis, and decoding.
"""
import os,sys,json,struct,mmap,math
from pathlib import Path
os.environ['CUDA_VISIBLE_DEVICES']='-1'
import torch
from vmkit.common import digest,dump
import mask_staged as core

def mapped_weights(module,name):
    path=core.args.models/(name+'.safetensors')
    from fetch_other import valid
    f=next(x for x in core.lock['mask']['files'] if x['rfilename']==name+'.safetensors')
    if not valid(path,f):raise RuntimeError('Weight mismatch')
    # Strict read-only view of verified, contiguous FP32 tensors. No tensor is modified.
    with path.open('rb') as file:
        base=mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ)
    size=struct.unpack('<Q',base[:8])[0]
    offset=8+size
    header=json.loads(base[8:offset])
    header.pop('__metadata__',None)
    state={}
    expected=module.state_dict()
    if set(header)!=set(expected):raise ValueError('Wrong model keys')
    for key,v in header.items():
        a,b=v['data_offsets']
        if v['dtype']!='F32' or expected[key].dtype!=torch.float32:raise ValueError(key)
        if not (0<=a<=b<=len(base)-offset) or a%4 or (b-a)!=4*math.prod(v['shape']):raise ValueError(key)
        if tuple(v['shape'])!=tuple(expected[key].shape):raise ValueError(key)
        if a==b:state[key]=torch.empty(v['shape'],dtype=torch.float32)
        else:state[key]=torch.frombuffer(base,dtype=torch.float32,offset=offset+a,count=(b-a)//4).reshape(v['shape'])
    module.load_state_dict(state,strict=True,assign=True)
    module.eval().requires_grad_(False)
    assert all(t.device.type=='cpu' for t in list(module.parameters())+list(module.buffers()))
    module._backing_mmap=base
    return module

def install():
    from accelerate import init_empty_weights
    context=core.context
    def empty_context():
        cfg,enc,dec,rep,t2,s2=context()
        def ctor(cls):
            def build(**kwargs):
                with init_empty_weights(include_buffers=False):
                    return cls(**kwargs)
            return build
        return cfg,enc,dec,rep,ctor(t2),ctor(s2)
    core.weights=mapped_weights
    core.context=empty_context

def verify_one(stage):
    """Replay a primary, previously saved sample before applying the loader to controls."""
    import tempfile,argparse,shutil
    p=argparse.ArgumentParser()
    p.add_argument('action')
    p.add_argument('stage')
    p.add_argument('--repo',type=Path,default=Path('external/Amphion'))
    p.add_argument('--models',type=Path,default=Path('assets/mask'))
    p.add_argument('--threads',type=int,default=6)
    p.add_argument('--runs',type=Path,default=Path('runs'))
    a=p.parse_args()
    a.repo=a.repo.resolve()
    a.models=a.models.resolve()
    a.base=a.runs.resolve()/'libri32'
    folder=a.runs.resolve()/'mask8'
    info=core.read(folder/'protocol.json')
    assert info['device']=='cpu' and info['code']==digest(core.__file__)
    row=info['rows'][0]
    uid=row['key']
    torch.set_num_threads(a.threads)
    verify={'semantic':['features','codes'],'first':['codes','semantic'],'full':['codes','semantic','first']}
    with tempfile.TemporaryDirectory() as tmp:
        a.out=Path(tmp).resolve()
        core.device=torch.device('cpu')
        core.args=a
        (a.out/'cache').mkdir()
        def pt(k):return Path('cache')/(uid+'_'+k+'.pt')
        for part in verify[stage]+[stage]:
            assert digest(folder/pt(part))==core.read(folder/(part+'.json'))[uid]
            if part!=stage:shutil.copyfile(folder/pt(part),a.out/pt(part))
        old=os.getcwd()
        sys.path.insert(0,str(a.repo))
        os.chdir(a.repo)
        try:core.execute(stage,[row])
        finally:os.chdir(old)
        new=core.restore(a.out/pt(stage));ref=core.restore(folder/pt(stage))
        if not torch.equal(ref,new):raise RuntimeError('Replay does not match saved tokens')
        print('EXACT',stage,uid,list(new.shape),new.numel(),flush=True)
        dump(folder.parent/('check_mapped_'+stage+'.json'),dict(id=uid,stage=stage,
             tokens=new.numel(),equal=True,reference_sha256=digest(folder/pt(stage)),loader_sha256=digest(__file__)))

def main():
    if not __debug__ or torch.cuda.is_available() or 'cuda' in sys.argv:raise RuntimeError('CPU only')
    if len(sys.argv)<3 or sys.argv[2] not in ('semantic','first','full'):raise SystemExit('Use verify/controls and semantic/first/full')
    install()
    if sys.argv[1]=='verify':verify_one(sys.argv[2])
    elif sys.argv[1]=='controls':
        import mask_controls
        sys.argv.pop(1)
        mask_controls.main()
    else:raise SystemExit('Expected verify or controls')
if __name__=='__main__':main()
