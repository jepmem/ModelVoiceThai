"""Prepare upstream default prompts and local OpenVoice V2 converter assets."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
import hashlib,shutil
from scripts.import_clone_voices import write_json

def setup():
    from huggingface_hub import hf_hub_download
    from voice_conversion import load_converter
    pairs=[('models/f5/sample/ref_audio.wav','data/references/upstream-f5.wav'),
           ('vendor/thonburian-tts/assets/000000.wav','data/references/upstream-thonburian.wav')]
    for a,b in pairs:
        source,target=ROOT/a,ROOT/b
        if target.exists() and source.read_bytes()!=target.read_bytes():raise ValueError('Reserved upstream prompt was modified: '+str(target))
        if not target.exists():shutil.copyfile(source,target)
    folder=ROOT/'models/openvoice-v2'
    for file in ('converter/config.json','converter/checkpoint.pth'):
        hf_hub_download('myshell-ai/OpenVoiceV2',file,revision='f36e7edfe1684461a8343844af60babc2efbb727',local_dir=folder)
    hf_hub_download('M4869/WavMark','step59000_snr39.99_pesq4.35_BERP_none0.30_mean1.81_std1.81.model.pkl',revision='0ad3c7b74f641bddb61f6b85cdf2de0d93a5bfef')
    load_converter('cpu')
    files={}
    for p in (folder/'converter').glob('*'):
        if p.is_file():
            with p.open('rb') as f:checksum=hashlib.file_digest(f,'sha256').hexdigest()
            files[p.name]=dict(bytes=p.stat().st_size,sha256=checksum)
    write_json(folder/'downloaded.json',dict(repo='myshell-ai/OpenVoiceV2',status='ready',license='MIT',files=files))
    print('Local cloning modes ready')

if __name__=='__main__':setup()
