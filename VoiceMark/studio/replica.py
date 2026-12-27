"""本项目按论文和作者发布的模型结构实现的独立推理路径。

保留公开 SpeechTokenizer 的编解码器、量化器与预训练参数。下列代码实现编号分组、
注意力写入、潜变量重组、逐帧均值和四个分类头的解包。没有重训练。
权重映射对应 haiyunli/VoiceMark a22fdf3a853d75ef0b7ca0096c90a5cd8ffef274。
"""
import torch
from torch import nn
from studio.decision import validate_bits

ACOUSTIC=tuple(range(1,8))

def class_ids(bits):
    validate_bits(bits)
    # Each group is least-significant bit first. Preserve the order of the four groups.
    return [int(bits[k:k+4][::-1],2) for k in range(0,16,4)]

def unpack(groups):
    shifts=torch.arange(4,device=groups.device,dtype=torch.long)
    return ((groups[...,None]>>shifts)&1).flatten(start_dim=1)

class Writer(nn.Module):
    def __init__(self):
        super().__init__()
        self.tables=nn.ModuleList(nn.Embedding(16,256) for _ in range(4))
        self.to_query=nn.Linear(1024,256)
        block=nn.TransformerDecoderLayer(256,1,512,activation="gelu",batch_first=True)
        self.layers=nn.TransformerDecoder(block,4)
        self.to_codec=nn.Linear(256,1024)

    def condition(self,bits,device):
        idx=torch.tensor(class_ids(bits),dtype=torch.long,device=device)
        return torch.stack([table(idx[i:i+1]) for i,table in enumerate(self.tables)],dim=1)

    def forward(self,code,context):
        q=self.to_query(code.transpose(1,2))
        update=self.to_codec(self.layers(q,context))
        return code+update.transpose(1,2)

class Reader(nn.Module):
    def __init__(self):
        super().__init__()
        self.query=nn.Parameter(torch.empty(4,512))
        self.map=nn.Conv1d(1024,512,1)
        block=nn.TransformerEncoderLayer(512,1,1024,activation="gelu",batch_first=True)
        self.layers=nn.TransformerEncoder(block,8,enable_nested_tensor=False)
        self.presence=nn.Linear(512,1)
        self.symbol=nn.ModuleList(nn.Linear(512,16) for _ in range(4))

    def forward(self,acoustic):
        observations=self.map(acoustic).transpose(1,2)
        queries=self.query[None].expand(len(observations),-1,-1)
        output=self.layers(torch.cat((queries,observations),dim=1))
        presence=self.presence(output[:,4:]).squeeze(-1).sigmoid()
        logits=torch.stack([head(output[:,i]) for i,head in enumerate(self.symbol)],dim=1)
        classes=logits.softmax(-1).argmax(-1)
        return presence,unpack(classes),logits

def load_component(module,source,mapping):
    source_state=source.state_dict()
    translated={}
    for full,p in source_state.items():
        prefix,sep,key=full.partition(".")
        translated[mapping[prefix]+sep+key]=p
    if len(translated)!=len(source_state):raise ValueError("Non-unique parameter mapping.")
    module.load_state_dict(translated,strict=True)

class Replica:
    """Use verified checkpoint tensors. No calls to SBW.forward or its watermark methods."""
    def __init__(self,reference):
        self.device=reference.device
        self.codec=reference.model.st_model
        self.write=Writer()
        self.read=Reader()
        load_component(self.write,reference.model.msg_processor,dict(msg_embeddings="tables",
              input_projection="to_query",transformer_decoder="layers",output_projection="to_codec"))
        load_component(self.read,reference.model.detector,dict(nchunk_embeddings="query",embedding="map",
              transformer="layers",watermark_head="presence",message_heads="symbol"))
        self.write.to(self.device).eval()
        self.read.to(self.device).eval()

    def tensor(self,x):
        return torch.as_tensor(x,dtype=torch.float32,device=self.device).view(1,1,-1)
    def features(self,x):
        state=self.codec.encoder(self.tensor(x))
        _,_,_,codes=self.codec.quantizer(state,st=0,n_q=8,layers=list(range(8)))
        if len(codes)!=8:raise ValueError("Need eight RVQ layers")
        return codes
    def changes(self,codes,bits,include_semantic=False):
        c=self.write.condition(bits,self.device)
        return [self.write(v,c) if i or include_semantic else v for i,v in enumerate(codes)]
    def reconstruct(self,codes,updated,active,samples):
        layers=[new if i in active else old for i,(old,new) in enumerate(zip(codes,updated))]
        acoustic=layers[1]
        for value in layers[2:]:acoustic=acoustic+value
        return self.codec.decoder(layers[0]+acoustic)[0,0,:samples].cpu().numpy()
    @torch.inference_mode()
    def embed(self,x,bits):
        parts=self.features(x)
        return self.reconstruct(parts,self.changes(parts,bits),ACOUSTIC,len(x))
    @torch.inference_mode()
    def decode(self,x):
        z=self.codec.encoder(self.tensor(x))
        semantic=self.codec.quantizer(z,n_q=1,st=0)[0]
        frames,unpacked,logits=self.read(z-semantic)
        pred="".join(map(str,unpacked[0].cpu().tolist()))
        return float(frames[0].mean().item()),pred,frames[0].cpu().numpy(),logits[0].cpu().numpy()
