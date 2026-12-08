"""Bootstrap eight editable voices from Wayu; these are synthetic references, not training."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_config import ROOT, REFERENCE_TEXT, base_profiles, configure_vendor, model_dir
configure_vendor()
import json
import torch
import soundfile as sf
torch.set_num_threads(4)
from wayu_tts import ThaiTTS

if __name__ == '__main__':
    path = ROOT/'data/profiles.json'
    profiles = json.loads(path.read_text(encoding='utf-8')) if path.exists() else base_profiles()
    model = ThaiTTS.from_pretrained(model_dir('wayu'), device='cuda' if torch.cuda.is_available() else 'cpu')
    for profile in profiles:
        if profile.get('reference'):
            continue
        name = profile['id'] + '-wayu-base.wav'
        wav = model(REFERENCE_TEXT, voice=profile['voice'], speed=1.0, seed=42)
        sf.write(ROOT/'data/references'/name, wav, model.sample_rate)
        profile.update(reference=name, reference_text=REFERENCE_TEXT,
                       reference_source='เสียงสังเคราะห์ตั้งต้นจาก Wayu (เด็กใช้เสียงวัยรุ่น)')
        path.write_text(json.dumps(profiles, ensure_ascii=False, indent=2), encoding='utf-8')
        print('Prepared', profile['id'], flush=True)
