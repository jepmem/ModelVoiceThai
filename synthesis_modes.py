"""Three distinct synthesis paths; original weights and cloning are separate concepts."""
from copy import deepcopy
import json
from local_config import ROOT,MODELS,base_profiles
from model_tuning import VARIANT,tuning_info

MODES=('original','zero-shot','lora')
ORIGINAL_REVISION='character-baseline-v2'
ORIGINAL_DESCRIPTIONS={
    'boy':'A young boy, prepubescent male child, noticeably high-pitched youthful voice, bright and lively, speaking Thai',
    'woman':'A middle-aged woman, distinctly female voice, medium-high pitch, clear and warm, speaking Thai naturally',
    'grandma':'A grandmother speaking Thai with a clearly feminine high-pitched voice, gentle, warm and kind',
}

def original_description(role):
    return ORIGINAL_DESCRIPTIONS.get(role['id'],role['description'])
UPSTREAM_REFERENCES={
 'f5':('upstream-f5.wav','ฉันเดินทางไปเที่ยวที่จังหวัดเชียงใหม่ในช่วงฤดูหนาวเพื่อสัมผัสอากาศเย็นสบาย'),
 'thonburian':('upstream-thonburian.wav','ใครเป็นผู้รับ'),
}

def stock_references():
    path=ROOT/'data/references/original-stock.json'
    return json.loads(path.read_text('utf-8'))['voices'] if path.is_file() else {}

def original_reference(profile_id):
    row=stock_references().get(profile_id)
    if not row or not (ROOT/'data/references'/row['filename']).is_file():
        raise ValueError('ยังไม่มีเสียงมาตรฐานของตัวละคร กรุณารัน scripts/prepare_original_stock.py')
    return row

def converter_ready():
    return all((ROOT/p).is_file() for p in (
      'vendor/OpenVoice/openvoice/api.py','models/openvoice-v2/converter/config.json',
      'models/openvoice-v2/converter/checkpoint.pth','models/openvoice-v2/downloaded.json'))

def mode_catalog():
    rows={}
    for engine in MODELS:
        native_note=('น้ำหนักเดิม + เสียงมาตรฐาน 8 บทบาทที่สร้างจาก Wayu; เป็น reference conditioning ไม่ใช้เสียงของคุณหรือ LoRA'
                     if engine in UPSTREAM_REFERENCES else
                     'น้ำหนักเดิม เลือก voice pack ตามบทบาท ไม่ใช้เสียงของคุณหรือเอฟเฟกต์' if engine=='wayu' else
                     'น้ำหนักเดิม เลือกเสียงชาย/หญิง มีผู้พูดเดิมเพียง 2 คน ช่วงวัยเดียวกันจึงใช้เสียงซ้ำ' if engine=='pythai' else
                     'น้ำหนักเดิม ออกแบบเพศและช่วงวัยด้วยคำบรรยายมาตรฐาน ไม่ใช้เสียงอ้างอิงหรือ LoRA')
        refs=stock_references() if engine in UPSTREAM_REFERENCES else {}
        native_ready=engine not in UPSTREAM_REFERENCES or len(refs)==8 and all((ROOT/'data/references'/r['filename']).is_file() for r in refs.values())
        try:trained=tuning_info(engine,VARIANT);lora_ready=True
        except (OSError,ValueError,KeyError):trained={};lora_ready=False
        vc=engine in ('wayu','pythai')
        rows[engine]=[
          dict(id='original',name='โมเดลเดิม · เสียงมาตรฐาน',ready=native_ready,note=native_note,references=refs),
          dict(id='zero-shot',name='Zero-shot cloning'+(' · OpenVoice' if vc else ''),ready=converter_ready() if vc else True,
               note='ใช้โมเดลเดิมสร้างเสียง แล้ว OpenVoice V2 แปลงลักษณะเสียงตามต้นแบบ ไม่ฝึกน้ำหนักใหม่' if vc else 'น้ำหนักเดิม + เสียงอ้างอิงของตัวละคร ไม่โหลด LoRA'),
          dict(id='lora',name='LoRA ล่าสุด · 1 ธ.ค. 2569',ready=lora_ready,
               note='โหลดน้ำหนักที่ฝึกครบ 8 ตัวละครล่าสุด'+(' และใช้เสียงอ้างอิง' if not vc else ' พร้อมค่าเสียงประจำตัวละคร')+' · ทดลอง ไม่รับประกันว่าดีกว่าโมเดลเดิม'),
        ]
    return rows

def infer_mode(engine,profile):
    explicit=profile.get('synthesis_modes',{}).get(engine)
    if explicit:return explicit
    variant=profile.get('weight_variants',{}).get(engine,'base')
    if variant!='base' or (engine=='voxcpm' and profile.get('voxcpm_adapter','base')!='base'):return 'lora'
    return 'original' if engine in ('wayu','pythai') or (engine=='voxcpm' and not profile.get('reference')) else 'zero-shot'

def apply_mode(engine,effective,source):
    # Historical callers retain their exact previous behavior. New UI and batch
    # requests explicitly select a mode and use the rules below.
    if engine not in source.get('synthesis_modes',{}):return effective
    p=deepcopy(effective);mode=infer_mode(engine,source)
    if mode not in MODES:raise ValueError('Unknown synthesis mode')
    p.update(synthesis_mode=mode,weight_variant=VARIANT if mode=='lora' else 'base',voxcpm_adapter='base')
    p['weight_sha256']=tuning_info(engine,p['weight_variant']).get('sha256')
    if mode=='original':
        role=next((r for r in base_profiles() if r['id']==source['id']),None)
        if role is None:raise ValueError('ไม่พบตัวละครมาตรฐาน')
        p.update(native_output=True,speed=1.0,pitch=0,gain=0,brightness=0,warmth=0,effect='dry',
          delivery='neutral',description='',pronunciation='',normalize_numbers=False,split_sentences=False,
          pause_ms=0,reference=None,reference_text='',reference_source=None,voxcpm_mode='design',
          voxcpm_use_transcript=False,voice_conversion=False)
        p.update(voice=role['voice'],original_revision=ORIGINAL_REVISION,reference_origin=None)
        if engine in UPSTREAM_REFERENCES:
            stock=original_reference(role['id'])
            p.update(reference=stock['filename'],reference_text=stock['text'],
                     reference_source='เสียงมาตรฐาน Wayu · '+role['name'],reference_origin='synthetic-stock-wayu',cfg=2.0 if engine=='f5' else 2.5,
                     steps=32,f5_sway=-1,f5_target_rms=.1,f5_crossfade=.15)
        elif engine=='voxcpm':p.update(description=original_description(role),cfg=2,steps=10,voxcpm_retry=True,voxcpm_retry_attempts=3)
        if engine=='wayu':p['wayu_frontend']='tltk'
        if engine=='pythai':p['pythai_engine']='makham'
    else:
        p['native_output']=False
        p['voice_conversion']=mode=='zero-shot' and engine in ('wayu','pythai')
        if mode=='zero-shot' and not p.get('reference'):raise ValueError('Zero-shot cloning ต้องมีเสียงต้นแบบของตัวละคร')
        if p['voice_conversion'] and not converter_ready():raise ValueError('ยังไม่ติดตั้ง OpenVoice V2')
        if engine=='voxcpm':
            p.update(voxcpm_mode='clone',description='',voxcpm_use_transcript=bool(
              p.get('voxcpm_use_transcript') and p.get('reference_reviewed') and p.get('reference_text')))
    return p
