"""Paths and model registry. All caches stay inside this project."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for key, path in {
    'HF_HOME': '.cache/huggingface', 'TORCH_HOME': '.cache/torch',
    'NLTK_DATA': '.cache/nltk', 'MPLCONFIGDIR': '.cache/matplotlib',
    'PYTHAINLP_DATA_DIR': '.cache/pythainlp',
    'TEMP': '.cache/temp', 'TMP': '.cache/temp', 'WANDB_DIR': '.cache/wandb',
}.items():
    (ROOT / path).mkdir(parents=True, exist_ok=True)
    os.environ[key] = str(ROOT / path)
os.environ['HF_HUB_DISABLE_SYMLINKS_WARNING'] = '1'
os.environ['DO_NOT_TRACK'] = '1'
os.environ['HF_HUB_DISABLE_TELEMETRY'] = '1'
os.environ['PYTHONIOENCODING'] = 'utf-8'
for folder in ('data/references', 'data/jobs', 'outputs', 'models'):
    (ROOT / folder).mkdir(parents=True, exist_ok=True)

MODELS = {
    'wayu': dict(name='Wayu Paxa Edge', repo='wayu-ai/wayu-paxa-tts-edge',
        files=['config.json', 'model.pth', 'voices/*.pt'], kind='12 เสียงสำเร็จรูป',
        license='CC BY-NC 4.0 · ไม่ใช้เชิงพาณิชย์', reference=False,
        url='https://huggingface.co/wayu-ai/wayu-paxa-tts-edge',
        note='เสียงสำเร็จรูป 12 เสียง; Zero-shot ในเว็บใช้ OpenVoice V2 แปลงเสียงภายหลัง ไม่ใช่การโคลนในตัว Wayu'),
    'f5': dict(name='F5-TTS Thai', repo='VIZINTZOR/F5-TTS-THAI',
        files=['model_1000000.pt', 'vocab.txt', 'config.json', 'sample/ref_audio.wav'],
        kind='โคลนเสียงภาษาไทย', license='CC BY 4.0', reference=True,
        url='https://huggingface.co/VIZINTZOR/F5-TTS-THAI',
        note='ใช้เสียงอ้างอิงไทย 2–8 วินาที พร้อมข้อความตรงตามเสียง'),
    'thonburian': dict(name='Thonburian TTS', repo='biodatlab/ThonburianTTS',
        files=['megaF5/mega_f5_last.safetensors', 'megaF5/mega_vocab.txt'],
        kind='โคลนเสียง · Flow Matching', license='CC BY-NC-SA 4.0 · ไม่ใช้เชิงพาณิชย์',
        reference=True, url='https://huggingface.co/biodatlab/ThonburianTTS',
        note='ใช้ Thai script checkpoint และ pipeline ของผู้พัฒนา'),
    'pythai': dict(name='PyThaiTTS', repo=None, files=[], kind='MakHam 82M · ชาย / หญิง · CPU',
        license='Apache 2.0 · MakHamTTS', reference=False,
        url='https://github.com/PyThaiNLP/PyThaiTTS',
        note='ใช้ MakHam 82M เสียงชาย/หญิงเดิม; Zero-shot ในเว็บเพิ่ม OpenVoice V2 เป็นตัวแปลงเสียงหลัง TTS'),
    'voxcpm': dict(name='VoxCPM 2', repo='openbmb/VoxCPM2',
        files=['*.json', '*.safetensors', '*.pth', 'tokenization_voxcpm2.py'],
        kind='ออกแบบ / โคลนเสียง · 2B', license='Apache 2.0', reference=False,
        url='https://github.com/OpenBMB/VoxCPM',
        note='รุ่น 2 รองรับไทย; สร้างเอกลักษณ์เสียงด้วยคำบรรยาย หรือใช้เสียงอ้างอิง'),
}

REFERENCE_TEXT = 'สวัสดี วันนี้เราจะออกเดินทางไปด้วยกัน ขอให้เรื่องราวครั้งนี้เป็นความทรงจำที่งดงาม'

def base_profiles():
    rows = [
        ('hero', 'ตัวเอกชาย', 'ชายหนุ่ม', 'm_young_clear', 0, 1.0, 'A young adult man, clear warm Thai voice, confident and natural'),
        ('heroine', 'ตัวเอกหญิง', 'หญิงสาว', 'f_young_clear', 0, 1.0, 'A young adult woman, clear gentle Thai voice, expressive and natural'),
        ('boy', 'เด็กชาย', 'ตั้งต้นจากวัยรุ่น', 'm_teen_bright', 2, 1.04, 'A boy, youthful bright Thai voice, curious and lively'),
        ('girl', 'เด็กหญิง', 'ตั้งต้นจากวัยรุ่น', 'f_teen_bright', 2, 1.04, 'A girl, youthful bright Thai voice, curious and lively'),
        ('man', 'ชายวัยกลางคน', 'สุขุม · อบอุ่น', 'm_mid_warm', 0, .95, 'A middle-aged man, warm low Thai voice, composed and steady'),
        ('woman', 'หญิงวัยกลางคน', 'นุ่มนวล · มั่นใจ', 'f_mid_warm', 0, .95, 'A middle-aged woman, warm Thai voice, calm and assured'),
        ('grandpa', 'ชายสูงวัย', 'ทุ้ม · ช้า', 'm_elderly_deep', 0, .9, 'An elderly man, deep Thai voice, gentle and measured'),
        ('grandma', 'หญิงสูงวัย', 'นุ่ม · อ่อนโยน', 'f_elderly_soft', 0, .9, 'An elderly woman, soft Thai voice, kind and measured'),
    ]
    return [dict(id=i, name=n, subtitle=sub, voice=v, pitch=p, speed=s,
                 description=d, cfg=2.0, steps=32, seed=42, gain=0,
                 reference=None, reference_text='', reference_source=None, voxcpm_mode='design')
            for i,n,sub,v,p,s,d in rows]

def model_dir(key):
    return ROOT / 'models' / key

def configure_vendor():
    import sys
    for folder in ('vendor/VoxCPM/src', 'vendor/wayu-tts', 'vendor/PyThaiTTS', 'vendor/thonburian-tts'):
        sys.path.insert(0, str(ROOT / folder))
