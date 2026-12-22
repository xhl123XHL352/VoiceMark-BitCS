"""Extract the three cited paper figures and two details at print resolution.
Optional rebuild only. Use the ISCA proceedings PDF from configs/paper_targets.json.
"""
import hashlib,sys,json
from pathlib import Path
P=Path(__file__).resolve().parent/'configs'
# Figure boundaries are in PDF points, measured from the top-left of each page.
bounds={'flow':(0,(311,218,540,293.5)),
        'architecture':(1,(82,70,514,308.5)),
        'embedding':(1,(90,136,278,208)),
        'decoder':(1,(385,70,514,201)),
        'spectrogram':(3,(313,298,540,487))}
def extract(pdf,dest):
    import fitz
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==json.loads((P/'paper_targets.json').read_text('utf8'))['pdf_sha256']
    dest.mkdir(exist_ok=True,parents=True)
    with fitz.open(pdf) as doc:
        for name,(page,box) in bounds.items():
            doc[page].get_pixmap(matrix=fitz.Matrix(5,5),clip=fitz.Rect(*box),alpha=False).save(dest/(name+'.png'))
if __name__=='__main__':
    extract(Path(sys.argv[1]),P/'paper_art')
