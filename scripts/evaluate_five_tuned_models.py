"""Paired novel-text test: all eight roles, original vs trained weights.

Run one engine/variant per process to bound VRAM. ASR runs separately, without
feeding the expected script to Whisper. This is not a human listening test.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,configure_vendor
configure_vendor()
import argparse,json,time,uuid
from scripts.import_clone_voices import write_json
from quality_policy import resolve_profile
from generation_settings import settings_for
from speech_tools import SPEECH_DEFAULTS,prepare_for_model
from model_tuning import tuning_info,VARIANT

TEXTS={
 'hero':'คืนนี้เราต้องไปถึงหมู่บ้านก่อนฝนตก เชื่อใจฉันนะ ฉันจะพาเธอกลับบ้านเอง',
 'heroine':'ฉันเก็บจดหมายฉบับนี้ไว้เสมอ หวังว่าสักวันเราจะได้พบกันอีกครั้ง',
 'boy':'พี่ฮะๆ ผมหาหนังสือไม่เจอ พี่ช่วยดูใต้โต๊ะให้ผมหน่อยได้ไหมฮะ',
 'girl':'คุณยายคะ หนูวาดรูปแมวตัวเล็กมาให้ ดูสิคะ มันกำลังนอนหลับอยู่',
 'man':'พรุ่งนี้เช้าเราจะออกเดินทาง ทุกคนเตรียมน้ำและอาหารให้พร้อมด้วยนะ',
 'woman':'กลับมาเหนื่อยไหมจ๊ะ มานั่งพักก่อน เดี๋ยวฉันจะยกข้าวมาให้',
 'grandpa':'เมื่อก่อนแม่น้ำสายนี้ใสมาก ปู่ชอบมานั่งตกปลากับเพื่อนที่ใต้ต้นไม้',
 'grandma':'หลานเอ๋ย ค่อยทำค่อยไป ไม่ต้องรีบร้อน ทุกอย่างมีเวลาของมันนะลูก',
}
REPORT=ROOT/'data/training/evaluation-20261201.json'

def report():
    return json.loads(REPORT.read_text(encoding='utf-8')) if REPORT.exists() else dict(
      design='8 novel scripts × 5 engines × 2 weight variants; paired same script/reference/seed/settings',
      conditions='dry, neutral, speed=1, pitch/brightness/warmth/gain=0; warm model timing except first role',
      human_listening_review=False,results=[])

def generate(engine,variant):
    import worker
    # Each process contains only one engine and one variant. Reuse its original
    # loader after the first call; never reuse a model across different variants.
    if engine=='wayu':
        from wayu_tts import ThaiTTS
        owner,name=ThaiTTS,'from_pretrained'
    elif engine in ('f5','thonburian'):
        import model_adapters
        owner,name=model_adapters,'load_thai_flow_model'
    elif engine=='voxcpm':
        from voxcpm import VoxCPM
        owner,name=VoxCPM,'from_pretrained'
    else:owner=None
    if owner:
        original=getattr(owner,name);cache=[]
        def cached(*args,**kwargs):
            if not cache:cache.append(original(*args,**kwargs))
            return cache[0]
        setattr(owner,name,cached)
    profiles=json.loads((ROOT/'data/profiles.json').read_text(encoding='utf-8'))
    corpus='\n'.join((ROOT/'data/training/voice-refresh-20261201'/f'{split}.jsonl').read_text(encoding='utf-8') for split in ('train','val'))
    evidence=report()
    for profile in profiles:
        pid=profile['id']
        if any(r['model']==engine and r['variant']==variant and r['profile_id']==pid and r.get('status')=='completed' for r in evidence['results']):continue
        p=resolve_profile(engine,{**SPEECH_DEFAULTS,**profile,'quality_mode':'recommended',
          'weight_variants':{engine:variant},'model_pronunciation':{},'pronunciation':'','model_speeds':{}})
        p.update(speed=1,pitch=0,gain=0,brightness=0,warmth=0,effect='dry',delivery='neutral',description='',seed=42)
        p['weight_sha256']=tuning_info(engine,variant,verify=True).get('sha256')
        text=TEXTS[pid];prepared,_=prepare_for_model(text,p,engine)
        if prepared in corpus:raise ValueError('Evaluation script occurs in the training/validation corpus')
        jid=uuid.uuid4().hex;started=time.time()
        job=dict(id=jid,model=engine,profile=p,text=text,prepared_text=prepared,char_count=len(text),device='cuda',
          created=started,started=started,status='running',settings=settings_for(engine,p),
          evaluation='paired-eight-role-20261201; warm timing except first role')
        path=ROOT/'data/jobs'/f'{jid}.json'
        # Persist only after completion. A server restart must not cancel an
        # offline experiment by interpreting its running job as a stale web task.
        row=dict(model=engine,variant=variant,profile_id=pid,job_id=jid,text=text,prepared_text=prepared)
        try:
            metrics=worker.synthesize(dict(model=engine,profile=p,text=text,device='cuda',output=str(ROOT/'outputs'/f'{jid}.wav')))
            metrics['generation_seconds']=round(time.time()-started,2)
            metrics['timing_basis']='warm' if engine!='pythai' and pid!='hero' else 'cold'
            job.update(status='completed',audio=f'/outputs/{jid}.wav',clean_audio=metrics['clean_audio'],metrics=metrics,finished=time.time())
            row.update(status='completed',audio=job['audio'],duration=metrics['duration'])
        except Exception as exc:
            job.update(status='failed',error=f'{type(exc).__name__}: {exc}',finished=time.time())
            row.update(status='failed',error=job['error'])
        write_json(path,job);evidence['results'].append(row);write_json(REPORT,evidence)
        print(json.dumps(row,ensure_ascii=False),flush=True)
        if row['status']=='failed':raise RuntimeError(row['error'])

def audit():
    import whisper
    from word_audit import compare_transcript
    asr=whisper.load_model(str(ROOT/'models/asr/large-v3-turbo.pt'),device='cuda')
    evidence=report()
    for row in evidence['results']:
        if row.get('status')!='completed' or 'cer' in row:continue
        audit_started=time.perf_counter()
        recognized=asr.transcribe(str(ROOT/row['audio'].lstrip('/')),language='th',temperature=0,beam_size=5,
          condition_on_previous_text=False,initial_prompt=None,verbose=None)['text'].strip()
        scores=compare_transcript(row['prepared_text'],recognized)
        row.update(recognized=recognized,cer=scores['cer'],wer=scores['wer'])
        path=ROOT/'data/jobs'/f"{row['job_id']}.json";job=json.loads(path.read_text(encoding='utf-8'))
        job['word_audit']=dict(status='completed',finished=time.time(),result=dict(**scores,transcript=recognized,
          expected=row['prepared_text'],asr_model='Whisper large-v3-turbo',device='cuda',elapsed_seconds=round(time.perf_counter()-audit_started,2),reference_basis='prepared_text',audio=row['audio'],local=True))
        write_json(path,job);write_json(REPORT,evidence)
        print(json.dumps(dict(model=row['model'],variant=row['variant'],role=row['profile_id'],cer=row['cer'],wer=row['wer']),ensure_ascii=False),flush=True)
    evidence['aggregate']={}
    for engine in ('wayu','pythai','f5','thonburian','voxcpm'):
        evidence['aggregate'][engine]={}
        for variant in ('base',VARIANT):
            rows=[r for r in evidence['results'] if r['model']==engine and r['variant']==variant and 'cer' in r]
            if rows:evidence['aggregate'][engine][variant]=dict(n=len(rows),mean_cer=sum(r['cer'] for r in rows)/len(rows),mean_wer=sum(r['wer'] for r in rows)/len(rows))
    write_json(REPORT,evidence)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--engine',choices=['wayu','pythai','f5','thonburian','voxcpm']);p.add_argument('--variant',choices=['base',VARIANT]);p.add_argument('--audit',action='store_true');a=p.parse_args()
    if a.audit:audit()
    else:generate(a.engine,a.variant)
