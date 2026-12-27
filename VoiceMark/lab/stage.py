"""Isolated child interpreter for a single CPU research stage. No model downloads."""
from pathlib import Path
import sys, os, runpy, tempfile, warnings

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "core"
EXT = ROOT / "labpack"

def configure(group, threads=4):
    if not __debug__:
        raise SystemExit("Do not use Python -O. Integrity checks must remain enabled.")
    cache = Path(tempfile.gettempdir()) / "VoiceMarkLab-v2"
    cache.mkdir(exist_ok=True)
    os.environ.update(MPLCONFIGDIR=str(cache/"mpl"), HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1", HF_DATASETS_OFFLINE="1", WANDB_DISABLED="true",
        NUMBA_CACHE_DIR=str(cache/"numba"), XDG_CACHE_HOME=str(cache/"xdg"),
        TQDM_DISABLE="1", HF_HOME=str(cache/"hf"), TORCH_HOME=str(cache/"torch"),
        TOKENIZERS_PARALLELISM="false", CUDA_VISIBLE_DEVICES="-1", PYTHONUTF8="1",
        MKL_NUM_THREADS=str(threads), OMP_NUM_THREADS=str(threads), OPENBLAS_NUM_THREADS="1",
        DNNL_PRIMITIVE_CACHE_CAPACITY="32", ONEDNN_PRIMITIVE_CACHE_CAPACITY="32")
    if (EXT/"bins").exists():
        os.environ["PATH"] = str(EXT/"bins")+os.pathsep+os.environ["PATH"]
    lib = [ROOT, CORE, EXT/"source/jieba-0.42.1", EXT/"optional",
           EXT/"source/openai-whisper-20240930", EXT/"site"]
    if group in ("cosy", "mask"):
        lib.insert(0, EXT/("site_"+group))
        lib += [EXT/"src"/group]
        if group == "cosy":
            lib.append(EXT/"src/matcha")
    sys.path[:0] = [str(p) for p in lib if p.is_dir()]
    warnings.filterwarnings("ignore",category=FutureWarning)
    warnings.filterwarnings("ignore",message="enable_nested_tensor.*")
    warnings.filterwarnings("ignore",message="pkg_resources is deprecated.*")
    import torch
    torch.set_num_threads(threads)
    torch.set_num_interop_threads(1)
    torch.manual_seed(2025)

if __name__ == "__main__":
    group, step = sys.argv[1:3]
    sys.argv = sys.argv[2:]
    configure(group)
    import torch
    print(f"Environment {group} | {step} | {sys.version.split()[0]} | Torch {torch.__version__} | CPU",flush=True)
    if step.endswith(".py"):
        runpy.run_path(str(CORE/step),run_name="__main__")
    else:
        runpy.run_module(step,run_name="__main__",alter_sys=True)
