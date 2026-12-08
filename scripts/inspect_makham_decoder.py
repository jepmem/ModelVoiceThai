"""Recover the shipped MakHam decoder weights from its ONNX export, strictly."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,configure_vendor
configure_vendor()


def recover_decoder():
    import onnx
    from onnx import numpy_helper
    import torch
    from kokoro import KModel
    model=KModel(config=str(ROOT/'models/wayu/config.json'),model=str(ROOT/'models/wayu/model.pth'))
    decoder=model.decoder
    for module in decoder.modules():
        try:torch.nn.utils.remove_weight_norm(module)
        except ValueError:pass
    graph=onnx.load(str(ROOT/'models/pythai/makham/fastthaig2p_model/kokoro_thai.onnx'))
    values={t.name:numpy_helper.to_array(t) for t in graph.graph.initializer}
    for node in graph.graph.node:
        if node.op_type=='Identity' and node.input[0] in values:values[node.output[0]]=values[node.input[0]]
    mapped={}
    for key,tensor in decoder.state_dict().items():
        name='kmodel.decoder.'+key
        if name in values:mapped[key]=torch.from_numpy(values[name].copy())
    for node in graph.graph.node:
        if not node.name.startswith('/decoder/') or node.op_type not in ('Conv','ConvTranspose'):continue
        layer=node.name.rsplit('/',1)[0][len('/decoder/'):].replace('asr_res/asr_res.0','asr_res.0').replace('/','.')
        key=layer+'.weight'
        if key in decoder.state_dict() and node.input[1] in values:
            mapped[key]=torch.from_numpy(values[node.input[1]].copy())
    source=next(n for n in graph.graph.node if n.name=='/decoder/generator/m_source/l_linear/MatMul')
    mapped['generator.m_source.l_linear.weight']=torch.from_numpy(values[source.input[1]].T.copy())
    missing=set(decoder.state_dict())-set(mapped)
    if missing:raise ValueError('Unmapped decoder weights: '+str(sorted(missing)))
    decoder.load_state_dict(mapped,strict=True)
    return decoder,graph


if __name__=='__main__':
    decoder,graph=recover_decoder()
    print('RECOVERED ALL',len(decoder.state_dict()),'decoder tensors')
    print('Decoder input nodes:')
    print([(n.name,n.op_type,list(n.input)) for n in graph.graph.node if n.name.startswith('/decoder/')][:15])
