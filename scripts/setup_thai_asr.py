"""Download the pinned public Thai Whisper weights into this local project."""
import sys,json,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT

def setup():
    from huggingface_hub import snapshot_download
    repo='biodatlab/whisper-th-large-v3-combined';revision='ba7197f618400e41b4826c18b2f48e0bc45ed3ca'
    folder=ROOT/'models/asr/whisper-th-large-v3-combined'
    snapshot_download(repo,revision=revision,local_dir=folder,allow_patterns=['*.json','*.txt','model.safetensors'],max_workers=2)
    (folder/'downloaded.json').write_text(json.dumps(dict(repo=repo,revision=revision,downloaded=time.time(),
      purpose='Local Thai ASR; no user audio upload'),indent=2),encoding='utf-8')
    print('Thai ASR ready:',folder)

if __name__=='__main__':setup()
