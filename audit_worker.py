"""One local Whisper audit per subprocess; release VRAM when the process exits."""
import json
import sys
import time
from pathlib import Path
from local_config import ROOT
from word_audit import compare_transcript


def audit(request):
    import numpy as np
    import soundfile as sf
    import librosa
    import torch
    from local_asr import LocalASR
    audio_path = Path(request['audio']).resolve()
    if audio_path.parent != (ROOT/'outputs').resolve() or audio_path.suffix != '.wav':
        raise ValueError('ตรวจได้เฉพาะไฟล์เสียงในคลังของโปรเจกต์')
    wav, sr = sf.read(audio_path, dtype='float32', always_2d=True)
    wav = wav.mean(axis=1)
    if not len(wav) or len(wav)/sr > 600 or not np.isfinite(wav).all():
        raise ValueError('ใช้ไฟล์เสียงที่สมบูรณ์และยาวไม่เกิน 10 นาที')
    wav = librosa.resample(wav, orig_sr=sr, target_sr=16000) if sr != 16000 else wav
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(4)
    model = LocalASR(request.get('asr'),device=device)
    # Never supply the expected script as a prompt: it would bias the check.
    transcript = model.transcribe(wav)
    return dict(compare_transcript(request['expected'], transcript),
                transcript=transcript, expected=request['expected'],
                reference_basis=request['reference_basis'], audio=request['audio_url'],
                asr_model=model.config['model'],asr_id=model.asr, language='th',
                device=device, beam_size=5, temperature=0, prompted_with_script=False)


if __name__ == '__main__':
    started = time.perf_counter()
    request = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    report = audit(request)
    report['elapsed_seconds'] = round(time.perf_counter()-started, 2)
    Path(request['report']).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Local word audit completed', flush=True)
