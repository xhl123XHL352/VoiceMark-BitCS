"""Resolve portable dependencies before importing PyTorch."""
from pathlib import Path
import os,sys,warnings,platform,subprocess
ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/"core/assets/voicemark"

def setup(device="auto",threads=3):
    if not __debug__:
        raise SystemExit("请使用普通模式启动 Python。")
    os.environ.update(PYTHONUTF8="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS=str(threads),
                      OMP_NUM_THREADS=str(threads),DNNL_PRIMITIVE_CACHE_CAPACITY="32",
                      ONEDNN_PRIMITIVE_CACHE_CAPACITY="32")
    if device=="cpu":
        os.environ["CUDA_VISIBLE_DEVICES"]="-1"
    sys.path.insert(0,str(ROOT/"core"))
    if device!="cpu" and os.name=="nt" and (ROOT/"accelerator/torch").is_dir() and (ROOT/"runtime").resolve() in Path(sys.executable).resolve().parents:
        sys.path.insert(0,str(ROOT/"accelerator"))
    warnings.filterwarnings("ignore",message="enable_nested_tensor.*")
    warnings.filterwarnings("ignore",message=".*weight_norm.*deprecated.*")
    import torch
    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    torch.manual_seed(2025)
    torch.backends.cudnn.benchmark=False
    torch.backends.cudnn.deterministic=True
    if device=="cuda" and not torch.cuda.is_available():
        raise RuntimeError("未找到可用的 CUDA，建议选用 CPU 模式。")
    return ("cuda" if torch.cuda.is_available() else "cpu") if device=="auto" else device

def actual(device):
    import torch,torchaudio,soundfile,numpy
    return dict(device=device,python=platform.python_version(),system=platform.platform(),
        architecture=platform.machine(),torch=str(torch.__version__),torchaudio=str(torchaudio.__version__),
        numpy=numpy.__version__,soundfile=soundfile.__version__,threads=torch.get_num_threads(),
        cuda_runtime=torch.version.cuda,torch_cuda_available=torch.cuda.is_available(),
        gpu=torch.cuda.get_device_name(0) if device=="cuda" else None,
        gpu_memory=int(torch.cuda.get_device_properties(0).total_memory) if device=="cuda" else None,
        cpu=platform.processor() or platform.machine(),cudnn=torch.backends.cudnn.version() if device=="cuda" else None)
