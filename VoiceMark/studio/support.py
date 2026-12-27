"""Optional second check on a proposed label. Never originate a new attribution."""
import math
from studio.decision import validate_bits

MAX_RANK=2
MIN_RATIO=0.25

def support(pred,word,values):
    validate_bits(pred)
    if word is None:return None
    validate_bits(word)
    if len(values)!=4:raise ValueError("Expected four symbol heads")
    heads=[]
    for j,weights in enumerate(values):
        if len(weights)!=16 or not all(0<=s<=1 for s in weights) or abs(sum(weights)-1)>1e-5:
            raise ValueError("Invalid softmax weights")
        offset=4*j
        a=int(pred[offset:offset+4][::-1],2)
        b=int(word[offset:offset+4][::-1],2)
        if weights[a]!=max(weights):raise ValueError("Candidate and top class differ")
        rank=1+sum(v>weights[b] for v in weights)
        heads.append(dict(head=j+1,decoded=a,proposed=b,weight=weights[a],alternative=weights[b],
                          rank=rank,ratio=weights[b]/weights[a]))
    ratio=math.prod(h["ratio"] for h in heads)
    worst=max(h["rank"] for h in heads)
    return dict(proposed=word,heads=heads,worst_rank=worst,ratio=ratio,
                rank_ok=worst<=MAX_RANK,ratio_ok=ratio>=MIN_RATIO,
                retained=worst<=MAX_RANK and ratio>=MIN_RATIO)
