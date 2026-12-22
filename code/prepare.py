"""Install from a local archive or pinned upstream links; never overwrite unrelated files."""
from pathlib import Path
import argparse,sys,zipfile,json,hashlib,os,shutil
from vmkit.assets import verify,verify_group,download_group,locked_assets
from vmkit.common import digest
CODE=Path(__file__).resolve().parent
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--assets',type=Path,default=CODE/'assets')
    ap.add_argument('--archive',type=Path)
    ap.add_argument('--all',action='store_true',help='Include AudioSeal and WavMark')
    ap.add_argument('--check',action='store_true',help='Do not install or download')
    a=ap.parse_args()
    dst=a.assets.resolve()
    checks={('voicemark/'+i['path']):i['sha256'] for i in locked_assets()['files'] if i['path'].endswith(('.pt','.pth'))}
    if a.all:
        from compare import FILES,F,fetch
        extra=[F,'generator_base.pth','detector_base.pth']
        checks.update({'extra/'+f:FILES[f][1] for f in extra})
    if not a.check:
        if dst!=CODE/'assets':
            shutil.copytree(CODE/'assets/voicemark',dst/'voicemark',dirs_exist_ok=True,ignore=shutil.ignore_patterns('*.pt','*.pth','__pycache__'))
        if a.archive:
            with zipfile.ZipFile(a.archive) as z:
                for key,expected in checks.items():
                    name='code/assets/'+key
                    if name not in z.namelist():raise ValueError('Missing '+name+' in archive')
                    target=dst/key
                    target.parent.mkdir(exist_ok=True,parents=True)
                    temp=target.with_suffix(target.suffix+'.part')
                    try:
                        with z.open(name) as src,temp.open('wb') as out:shutil.copyfileobj(src,out)
                        if digest(temp)!=expected:raise ValueError('Hash mismatch: '+key)
                        temp.replace(target)
                    finally:temp.unlink(missing_ok=True)
        else:
            download_group(dst/'voicemark')
            if a.all:
                for f in extra:fetch(dst/'extra',f)
    verify_group(dst/'voicemark')
    for key,expected in checks.items():
        target=dst/key
        if not target.is_file() or digest(target)!=expected:raise ValueError('Check failed: '+key)
        print('OK',key,expected)
if __name__=='__main__':main()
