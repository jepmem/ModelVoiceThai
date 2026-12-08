"""Merge learned decoder updates into a copy of the original ONNX; export role packs."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from scripts.import_clone_voices import write_json
import json,hashlib


def export():
    import numpy as np,onnx
    from onnx import numpy_helper
    from safetensors.numpy import load_file
    folder=ROOT/'models/adapters/pythai-20261201'
    status=json.loads((folder/'run-status.json').read_text(encoding='utf-8'))
    if status['status']!='completed':raise ValueError('Complete weight training before export')
    graph=onnx.load(str(ROOT/'models/pythai/makham/fastthaig2p_model/kokoro_thai.onnx'))
    weights=load_file(folder/'adapter.safetensors')
    targets=json.loads((folder/'adapter-config.json').read_text(encoding='utf-8'))['targets']
    initializers={t.name:t for t in graph.graph.initializer}
    for target in targets:
        name='kmodel.decoder.'+target+'.weight'
        tensor=initializers[name];base=numpy_helper.to_array(tensor)
        merged=base+weights[target+'.b']@weights[target+'.a']
        tensor.CopyFrom(numpy_helper.from_array(merged.astype(np.float32),name))
    onnx.checker.check_model(graph)
    temp=folder/'model.onnx.tmp';onnx.save(graph,str(temp));temp.replace(folder/'model.onnx')
    offsets=load_file(folder/'speaker-offsets.safetensors')
    profiles=json.loads((ROOT/'data/profiles.json').read_text(encoding='utf-8'))
    voicepacks=folder/'voicepacks';voicepacks.mkdir(exist_ok=True)
    for p in profiles:
        sex='male' if p['voice'].startswith('m_') else 'female'
        voice=np.load(ROOT/f'models/pythai/makham/fastthaig2p_model/newvoice_{sex}.npy').copy()
        voice[:,:,:128]+=offsets[p['id']].reshape(1,1,-1)
        np.save(voicepacks/f"{p['id']}.npy",voice)
    with (folder/'model.onnx').open('rb') as f:status['onnx_sha256']=hashlib.file_digest(f,'sha256').hexdigest()
    status['merged_decoder_layers']=len(targets)
    write_json(folder/'run-status.json',status)
    print('Exported neural decoder updates:',len(targets),'role packs:',len(offsets),flush=True)


if __name__=='__main__':export()
