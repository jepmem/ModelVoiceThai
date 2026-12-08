"""Download only the selected inference checkpoints, never every training snapshot."""
import sys
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))
from local_config import ROOT, MODELS, model_dir, configure_vendor
configure_vendor()
import json
from huggingface_hub import snapshot_download
REVISIONS = json.loads((ROOT/'models.lock.json').read_text(encoding='utf-8'))

def download(key):
    m = MODELS[key]
    target = model_dir(key)
    target.mkdir(parents=True, exist_ok=True)
    if m['repo']:
        snapshot_download(m['repo'], revision=REVISIONS[key], local_dir=target, allow_patterns=m['files'], max_workers=3)
    else:
        snapshot_download('pythainlp/MakHamTTS',revision=REVISIONS['pythai_makham'],local_dir=target/'makham',
                          allow_patterns=['fastthaig2p_model/config.json','fastthaig2p_model/kokoro_thai.onnx',
                                          'fastthaig2p_model/newvoice_male.npy','fastthaig2p_model/newvoice_female.npy'])
    if key in ('f5', 'thonburian'):
        snapshot_download('charactr/vocos-mel-24khz', local_dir=ROOT/'models/vocos',
                          revision=REVISIONS['vocos'], allow_patterns=['config.yaml', 'pytorch_model.bin'])
    (target / 'downloaded.json').write_text(json.dumps({'repo':m['repo'], 'revision':REVISIONS.get(key), 'status':'downloaded'}), encoding='utf-8')
    print(f'COMPLETE {key}', flush=True)

if __name__ == '__main__':
    failures = []
    for key in sys.argv[1:] or MODELS:
        try:
            download(key)
        except Exception as exc:
            print(f'FAILED {key}: {exc}', flush=True)
            failures.append(key)
    sys.exit(bool(failures))
