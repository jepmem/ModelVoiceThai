"""Compare seven new references with base/LoRA through the real audio worker.

One shared VoxCPM instance avoids reloading the same 2B base fourteen times.
Every pair uses the same reference, text, seed and sampler settings.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,configure_vendor
configure_vendor()
import gc
import json
import time
import uuid
from scripts.import_clone_voices import write_json
from quality_policy import resolve_profile
from generation_settings import settings_for
from speech_tools import SPEECH_DEFAULTS
from voice_adapters import adapter_info,ADAPTER_ID


def evaluate():
    import torch
    import soundfile as sf
    import voxcpm
    from voxcpm.model.voxcpm2 import LoRAConfig
    import worker
    torch.set_num_threads(4)
    adapter=adapter_info(ADAPTER_ID)
    shared=voxcpm.VoxCPM.from_pretrained(str(ROOT/'models/voxcpm'),load_denoiser=False,optimize=False,
                        device='cuda',local_files_only=True,lora_config=LoRAConfig(**adapter['config']),
                        lora_weights_path=adapter['checkpoint'])
    original=voxcpm.VoxCPM.from_pretrained
    def cached(*args,**kwargs):
        shared.set_lora_enabled(bool(kwargs.get('lora_weights_path')))
        return shared
    voxcpm.VoxCPM.from_pretrained=cached
    roles={r['profile_id'] for r in json.loads((ROOT/'data/source_refresh/references.json').read_text(encoding='utf-8'))['voices']}
    profiles=json.loads((ROOT/'data/profiles.json').read_text(encoding='utf-8'))
    text='อย่ากลัวเลยนะ ฉันจะอยู่ข้างเธอ เราจะเดินผ่านป่าแห่งนี้ไปด้วยกัน'
    report=dict(text=text,adapter=ADAPTER_ID,conditions='same seed/reference/sampling; dry, speed 1, neutral, no tone processing',
                labels='ASR drafts; human listening review pending',results=[])
    for profile in profiles:
        if profile['id'] not in roles:continue
        for variant in ('base',ADAPTER_ID):
            p=resolve_profile('voxcpm',{**SPEECH_DEFAULTS,**profile,'voxcpm_adapter':variant})
            p.update(speed=1,pitch=0,gain=0,brightness=0,warmth=0,effect='dry',delivery='neutral',description='',seed=42)
            if variant!='base':p['voxcpm_adapter_sha256']=adapter['sha256']
            p['name']=profile['name']+(' · โมเดลเดิม' if variant=='base' else ' · LoRA ทดลอง')
            jid=uuid.uuid4().hex;started=time.time()
            job=dict(id=jid,model='voxcpm',profile=p,text=text,prepared_text=text,char_count=len(text),device='cuda',
                     created=started,started=started,status='running',settings=settings_for('voxcpm',p),
                     quality_review='เทียบต้นแบบใหม่ · '+('โมเดลเดิม' if variant=='base' else 'LoRA ทดลอง')+' · จับเวลาเมื่อโหลดโมเดลไว้แล้ว · ยังรอฟังประเมินความเป็นธรรมชาติ',
                     evaluation='voice-refresh-20261130; shared model, warm generation timing')
            write_json(ROOT/'data/jobs'/f'{jid}.json',job)
            try:
                metrics=worker.synthesize(dict(model='voxcpm',profile=p,text=text,device='cuda',output=str(ROOT/'outputs'/f'{jid}.wav')))
                metrics['generation_seconds']=round(time.time()-started,2)
                job.update(status='completed',audio=f'/outputs/{jid}.wav',clean_audio=metrics['clean_audio'],metrics=metrics,finished=time.time())
            except Exception as exc:
                job.update(status='failed',error=f'{type(exc).__name__}: {exc}',finished=time.time())
                raise
            finally:write_json(ROOT/'data/jobs'/f'{jid}.json',job)
            row=dict(profile_id=profile['id'],variant=variant,job_id=jid,audio=job['audio'],duration=metrics['duration'])
            report['results'].append(row);write_json(ROOT/'data/source_refresh/evaluation.json',report)
            print(json.dumps(row,ensure_ascii=False),flush=True)
    voxcpm.VoxCPM.from_pretrained=original
    del shared;gc.collect();torch.cuda.empty_cache()
    import whisper
    from word_audit import compare_transcript
    asr=whisper.load_model(str(ROOT/'models/asr/large-v3-turbo.pt'),device='cuda')
    for row in report['results']:
        recognized=asr.transcribe(str(ROOT/row['audio'].lstrip('/')),language='th',temperature=0,beam_size=5,
                    condition_on_previous_text=False,initial_prompt=None,verbose=None)['text'].strip()
        scores=compare_transcript(text,recognized)
        row.update(recognized=recognized,cer=scores['cer'],wer=scores['wer'])
        jobpath=ROOT/'data/jobs'/f"{row['job_id']}.json";job=json.loads(jobpath.read_text(encoding='utf-8'))
        job['word_audit']=dict(status='completed',finished=time.time(),result=dict(**scores,
                               transcript=recognized,expected=text,model='Whisper large-v3-turbo',
                               reference_basis='prepared_text',audio=row['audio'],local=True))
        write_json(jobpath,job);write_json(ROOT/'data/source_refresh/evaluation.json',report)
        print(json.dumps(dict(profile_id=row['profile_id'],variant=row['variant'],cer=row['cer'],recognized=recognized),ensure_ascii=False),flush=True)


if __name__=='__main__':evaluate()
