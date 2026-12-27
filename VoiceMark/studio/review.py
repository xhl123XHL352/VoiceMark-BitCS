"""A read-only second opinion on a changed label library, given actual detector outputs."""
from studio.registry import inspect
from studio.support import support,MAX_RANK,MIN_RATIO

def compare(packet):
    if not isinstance(packet,dict) or set(packet) not in ({"labels","readings"},{"labels","readings","weights"}):
        raise ValueError("请检查登记字段。")
    data=inspect(packet["labels"],packet["readings"])
    if "weights" not in packet:return data
    weights=packet["weights"]
    if not isinstance(weights,list) or len(weights)!=len(data["results"]):
        raise ValueError("分类权重与读数的条数不同。")
    data["review_settings"]=dict(max_rank=MAX_RANK,minimum_ratio=MIN_RATIO)
    for result,values in zip(data["results"],weights):
        if not isinstance(values,list) or len(values)!=4 or any(
                not isinstance(v,list) or len(v)!=16 or any(type(w) not in (int,float) or not 0<=w<=1 for w in v)
                for v in values):
            raise ValueError("每条录音需有四组、每组十六个有效的分类权重。")
        pred=result["pred"]
        try:support(pred,pred,values)
        except ValueError as e:raise ValueError("请检查各组权重之和与读回串。") from e
        result["review"]=support(pred,result["votes"]["adaptive"],values)
    return data
