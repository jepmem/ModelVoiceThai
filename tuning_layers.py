"""Small, auditable neural-weight adapters shared by the local experiments."""
import math
import torch
from torch import nn


class LinearAdapter(nn.Module):
    def __init__(self,base,rank=4):
        super().__init__();self.base=base;self.rank=rank
        self.a=nn.Parameter(torch.empty(rank,base.in_features,device=base.weight.device,dtype=torch.float32))
        self.b=nn.Parameter(torch.zeros(base.out_features,rank,device=base.weight.device,dtype=torch.float32))
        nn.init.kaiming_uniform_(self.a,a=math.sqrt(5))
        for p in base.parameters():p.requires_grad_(False)

    def forward(self,x):
        original=self.base(x)
        extra=torch.nn.functional.linear(torch.nn.functional.linear(x.to(self.a.dtype),self.a),self.b)
        return original+extra.to(original.dtype)


def attach(model,names,rank=4):
    for name in names:
        parent,key=name.rsplit('.',1) if '.' in name else ('',name)
        module=model.get_submodule(name)
        if not isinstance(module,nn.Linear):raise ValueError(f'Not a linear layer: {name}')
        setattr(model.get_submodule(parent),key,LinearAdapter(module,rank))


def adapter_state(model):
    return {name:t.detach().float().cpu() for name,t in model.state_dict().items() if name.endswith(('.a','.b'))}


def load_adapter(model,folder):
    import json
    from pathlib import Path
    from safetensors.torch import load_file
    folder=Path(folder)
    if getattr(model,'_kickl_adapter_folder',None)==str(folder):return model
    cfg=json.loads((folder/'adapter-config.json').read_text(encoding='utf-8'))
    attach(model,cfg['targets'],cfg['rank'])
    result=model.load_state_dict(load_file(folder/'adapter.safetensors'),strict=False)
    if result.unexpected_keys:raise ValueError('Adapter does not match this model')
    model._kickl_adapter_folder=str(folder)
    return model
