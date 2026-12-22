"""CPU launchers for existing inference scripts on machines with limited RAM.

Use the exact verified state dictionaries. Create empty parameter shapes first,
then map weights from disk. All forward and metric routines are unchanged.
Usage: python lowmem.py scale_eval.py ...
"""
import os,sys,json
from pathlib import Path
os.environ['CUDA_VISIBLE_DEVICES']='-1'
for item in ('ONEDNN_PRIMITIVE_CACHE_CAPACITY','DNNL_PRIMITIVE_CACHE_CAPACITY','LRU_CACHE_CAPACITY'):
    os.environ.setdefault(item,'4')
import torch
def load_tokenizer(cls,config_path,ckpt_path):
    with torch.device('meta'):
        model=cls(json.loads(Path(config_path).read_text(encoding='utf8')))
    state=torch.load(ckpt_path,map_location='cpu',weights_only=True,mmap=True)
    model.load_state_dict(state,strict=True,assign=True)
    assert all(not v.is_meta for v in model.state_dict().values())
    return model

def run_scale():
    import scale_eval as s
    from vmkit.model import working_directory
    from vmkit.assets import verify_group
    base=s.VoiceMark
    class Light(base):
        def __init__(self,assets,device,threads):
            assert device=='cpu'
            assets=Path(assets).resolve()
            verify_group(assets)
            sys.path.insert(0,str(assets))
            with working_directory(assets):
                from models import SpeechTokenizer
            old=SpeechTokenizer.__dict__['load_from_checkpoint']
            SpeechTokenizer.load_from_checkpoint=classmethod(load_tokenizer)
            try:
                super().__init__(assets,device,threads)
            finally:
                SpeechTokenizer.load_from_checkpoint=old
    s.VoiceMark=Light
    s.main()

def main():
    if not __debug__ or torch.cuda.is_available() or 'cuda' in sys.argv:
        raise RuntimeError('Requires CPU and enabled Python asserts')
    entry=sys.argv.pop(1)
    if entry=='scale_eval.py':run_scale()
    else:raise SystemExit('Expected scale_eval.py')

if __name__=='__main__':main()
