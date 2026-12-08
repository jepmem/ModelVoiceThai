"""Local zero-shot timbre conversion after fixed-speaker TTS, using OpenVoice V2."""
from pathlib import Path
import sys
from local_config import ROOT

_converters={}

def load_converter(device='cpu'):
    if device in _converters:return _converters[device]
    sys.path.insert(0,str(ROOT/'vendor/OpenVoice'))
    from openvoice.api import ToneColorConverter
    folder=ROOT/'models/openvoice-v2/converter'
    converter=ToneColorConverter(str(folder/'config.json'),device=device)
    # This trusted upstream checkpoint is tensor state plus scalar metadata.
    # Load explicitly for compatibility with modern PyTorch's safe default.
    import torch
    checkpoint=torch.load(folder/'checkpoint.pth',map_location=device,weights_only=True)
    result=converter.model.load_state_dict(checkpoint['model'],strict=True)
    if result.missing_keys or result.unexpected_keys:raise ValueError('OpenVoice checkpoint mismatch')
    _converters[device]=converter
    return converter

def convert_voice(source,reference,output,device='cpu'):
    import torch,numpy as np,soundfile as sf
    converter=load_converter(device)
    with torch.inference_mode():
        source_se=converter.extract_se(str(source))
        target_se=converter.extract_se(str(reference))
        converter.convert(str(source),src_se=source_se,tgt_se=target_se,output_path=str(output),
                          tau=.3,message='KICKL Local Voice')
    audio,sr=sf.read(output,dtype='float32')
    if audio.ndim!=1 or not len(audio) or not np.isfinite(audio).all():raise ValueError('Invalid converted waveform')
    return audio,sr
