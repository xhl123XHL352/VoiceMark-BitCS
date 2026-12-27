"""Short-lived F5-TTS process. Reference and target stay in a private temp folder."""
from pathlib import Path
import os,sys,json,warnings
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from studio.environment import setup
from lab.stage import EXT

def main():
    work=Path(sys.argv[1]).resolve()
    config=json.loads((work/"request.json").read_text(encoding="utf8"))
    os.environ.update(MPLCONFIGDIR=str(work/"mpl"),HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",
        HF_DATASETS_OFFLINE="1",WANDB_DISABLED="true",TOKENIZERS_PARALLELISM="false",
        TQDM_DISABLE="1",TORCH_HOME=str(work/"torch"),HF_HOME=str(work/"hf"),
        TEMP=str(work),TMP=str(work),TMPDIR=str(work))
    import tempfile
    tempfile.tempdir=str(work)
    os.environ["PATH"]=str(EXT/"bins")+os.pathsep+os.environ["PATH"]
    sys.path.extend(str(p) for p in [EXT/"site",EXT/"optional",EXT/"source/jieba-0.42.1",EXT/"source/openai-whisper-20240930"])
    device=setup(config["device"],4)
    from vmkit.assets import verify_group
    from vmkit.common import digest
    import numpy as np,soundfile as sf,torch
    voice=EXT/"voice"
    for group in ("vocos","f5"):
        verify_group(voice/group,group)
    from f5_tts.api import F5TTS
    f=F5TTS(model="F5TTS_Base",ckpt_file=str(voice/"f5/F5TTS_Base/model_1200000.safetensors"),
            vocab_file=str(voice/"f5/F5TTS_Base/vocab.txt"),vocoder_local_path=str(voice/"vocos"),device=device)
    raw=work/"reference.wav"
    assert digest(raw)==config["prompt_sha256"]
    Path(work/"ready").write_text("loaded",encoding="ascii")
    result,sr,_=f.infer(ref_file=str(raw),ref_text=config["ref"],gen_text=config["target"],
         nfe_step=32,seed=config["seed"],speed=1.,remove_silence=False,show_info=lambda *_:None)
    if not (sr*.5<=len(result)<=sr*30 and np.isfinite(result).all() and float(np.std(result))>1e-5):
        raise ValueError("Empty or unexpected output length")
    sf.write(work/"generated.wav",result,sr,subtype="PCM_16")
    print("Generated",sr,len(result),device,flush=True)
if __name__=="__main__":main()
