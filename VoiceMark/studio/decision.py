"""Label matching after decoding. Does not touch the speech encoder or decoder."""
import json,math,re
from functools import lru_cache
from itertools import combinations
from pathlib import Path

LABELS = json.loads(Path(__file__).with_name("labels.json").read_text(encoding="utf8"))
WORDS = tuple(LABELS.values())
NAMES = {code:label for label,code in LABELS.items()}
THRESHOLD = 0.01

def validate_bits(text):
    if not isinstance(text,str) or re.fullmatch(r"[01]{16}",text) is None:
        raise ValueError("编号须为 16 位二进制数，请只填写 0 和 1。")
    return text

def bits_apart(x,y):
    return (int(x,2)^int(y,2)).bit_count()

def by_group(x,y):
    return sum(abs(int(x[i:i+4],2)-int(y[i:i+4],2)) for i in (0,4,8,12))

SEPARATION=min(bits_apart(x,y) for x,y in combinations(WORDS,2))
RADIUS=(SEPARATION-1)//2
RULES=("demo","score50","no_ties","group3","nearest","bit0","bit1","bit2")
if len(NAMES)!=10 or SEPARATION!=5 or RADIUS!=2:
    raise RuntimeError("Unexpected codebook. Restore labels.json before running.")

@lru_cache(maxsize=65536)
def distances(bits):
    validate_bits(bits)
    a=[by_group(bits,y) for y in WORDS]
    b=[bits_apart(bits,y) for y in WORDS]
    m,n=min(a),min(b)
    return m,WORDS[a.index(m)],a.count(m),n,WORDS[b.index(n)],b.count(n)

def votes(score,pred):
    """Each binding is a 16-character registered code or None for abstention."""
    if not math.isfinite(score) or not 0<=score<=1:
        raise ValueError("模型分数不在有效范围内。")
    a,x,k,d,y,t=distances(pred)
    if score<THRESHOLD:
        return dict.fromkeys(RULES)
    return dict(demo=x if a<10 else None,
                score50=x if a<10 and score>=.5 else None,
                no_ties=x if a<10 and k==1 else None,
                group3=x if a<=3 else None,
                nearest=y if t==1 else None,
                bit0=y if d==0 else None,
                bit1=y if d<=1 and t==1 else None,
                bit2=y if d<=RADIUS and t==1 else None)

def evaluate(score,pred,expected=None):
    m,x,k,n,y,t=distances(pred)
    vote=votes(score,pred)
    reason="low" if score<THRESHOLD else "tie" if t!=1 else "far" if n>RADIUS else "accepted"
    result=dict(score=score,prediction=pred,gate=score>=THRESHOLD,threshold=THRESHOLD,
                demo=dict(name=NAMES.get(vote["demo"]),bits=vote["demo"],distance=m,ties=k,nearest=x),
                improved=dict(name=NAMES.get(vote["bit2"]),bits=vote["bit2"],distance=n,ties=t,
                              nearest=y if t==1 else None,radius=RADIUS,reason=reason))
    if expected is not None:
        validate_bits(expected)
        errors=[i+1 for i,(a,b) in enumerate(zip(expected,pred)) if a!=b]
        result["check"]=dict(expected=expected,errors=errors,correct_bits=16-len(errors),
                             exact=not errors,verified=not errors and score>=THRESHOLD)
    return result
