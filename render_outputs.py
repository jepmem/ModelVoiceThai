"""Manifest-backed MP3 access with separate raw ASR and transcript-review WER."""
import json,time
from urllib.parse import quote
from local_config import ROOT,MODELS,base_profiles
from local_asr import ASR_MODELS

MODES=[dict(id='original',name='Original',description='น้ำหนักเดิม · เสียงมาตรฐาน'),
       dict(id='zero-shot',name='Zero-shot',description='โคลนจากเสียงต้นแบบ'),
       dict(id='lora',name='LoRA',description='น้ำหนักฝึกเพิ่มล่าสุด')]
ROLE_NAMES={'hero':'พระเอก','heroine':'นางเอก','boy':'เด็กชาย','girl':'เด็กหญิง','man':'ชายวัยกลางคน',
            'woman':'หญิงวัยกลางคน','grandpa':'ชายสูงวัย','grandma':'หญิงสูงวัย'}

def wer_results(asr=None):
    if asr is not None and asr not in ASR_MODELS:raise ValueError('Unknown ASR model')
    if asr is None:
        try:candidate=json.loads((ROOT/'output_render'/ASR_MODELS['thai-large-v3']['report']).read_text('utf-8'))
        except (OSError,ValueError):candidate={}
        asr='thai-large-v3' if candidate.get('completed')==120 and candidate.get('finished') else 'turbo'
    try:data=json.loads((ROOT/'output_render'/ASR_MODELS[asr]['report']).read_text('utf-8'))
    except (OSError,ValueError):data={}
    data['asr_id']=asr;data.setdefault('model',ASR_MODELS[asr]['model'])
    return {r.get('path'):r for r in data.get('files',[])},data

def checked_wer(row,reports):
    result=reports.get(row.get('path'))
    if not result or result.get('mp3_sha256')!=row.get('mp3_sha256'):return None
    return result

def wer_reviews():
    try:return json.loads((ROOT/'output_render/wer_reviews.json').read_text('utf-8'))
    except (OSError,ValueError):return {}

def effective_wer(row,audit,reviews):
    if not audit:return None
    result=dict(audit,reviewed=False,asr_transcript=audit['transcript'],asr_wer_percent=audit['wer_percent'],asr_errors=audit['errors'])
    review=reviews.get(row['path'])
    if review and review.get('mp3_sha256')==row.get('mp3_sha256'):
        from word_audit import NORMALIZER,compare_transcript
        if review.get('result',{}).get('normalizer')!=NORMALIZER:
            score=compare_transcript(audit['expected'],review['transcript']);word=score['word']
            review=dict(review,result=score,wer_percent=round(score['wer']*100,2),reference_words=word['reference_count'],
              errors=sum(word[k] for k in ('substitutions','deletions','insertions')),
              **{k:word[k] for k in ('substitutions','deletions','insertions')})
        result.update({k:review[k] for k in ('transcript','wer_percent','errors','reference_words','substitutions','deletions','insertions','result')})
        result['reviewed']=True
    return result

def output_wer_detail(model,mode,profile_id,asr=None):
    found=export_rows()[0].get((model,mode,profile_id))
    if not found:return None
    audits,meta=wer_results(asr)
    result=effective_wer(found[0],checked_wer(found[0],audits),wer_reviews())
    if not result:return None
    result.update(asr_id=meta['asr_id'],asr_model=meta['model'])
    return {k:result[k] for k in ('model','mode','profile_id','character','expected','transcript','wer_percent','errors',
                                 'reference_words','substitutions','deletions','insertions','result','mp3_sha256',
                                 'reviewed','asr_transcript','asr_wer_percent','asr_errors','asr_id','asr_model')}

def save_wer_review(model,mode,profile_id,transcript,mp3_sha256,asr=None):
    from word_audit import compare_transcript
    from scripts.import_clone_voices import write_json
    found=export_rows()[0].get((model,mode,profile_id))
    if not found:raise FileNotFoundError('ไม่พบไฟล์เสียง')
    row=found[0];audit=checked_wer(row,wer_results(asr)[0])
    if not audit:raise FileNotFoundError('ยังไม่มีผล ASR สำหรับไฟล์นี้')
    if row['mp3_sha256']!=mp3_sha256:raise RuntimeError('ไฟล์เสียงเปลี่ยนแล้ว กรุณาโหลดผลใหม่ก่อนแก้ไข')
    reviews=wer_reviews()
    if transcript is None:reviews.pop(row['path'],None)
    else:
        transcript=transcript.strip()
        if not transcript:raise ValueError('กรุณากรอกข้อความที่ได้ยิน')
        result=compare_transcript(audit['expected'],transcript);word=result['word']
        reviews[row['path']]=dict(mp3_sha256=mp3_sha256,transcript=transcript,source='manual_transcript',updated=time.time(),
          wer_percent=round(100*result['wer'],2),errors=sum(word[k] for k in ('substitutions','deletions','insertions')),
          reference_words=word['reference_count'],substitutions=word['substitutions'],deletions=word['deletions'],
          insertions=word['insertions'],result=result)
    write_json(ROOT/'output_render/wer_reviews.json',reviews)
    return output_wer_detail(model,mode,profile_id,asr)

def export_rows():
    folder=(ROOT/'output_render').resolve();manifest=folder/'manifest.json'
    try:data=json.loads(manifest.read_text('utf-8'))
    except (OSError,ValueError):return {},''
    rows={}
    for row in data.get('files',[]):
        key=(row.get('model'),row.get('mode'),row.get('profile_id'))
        if key[0] not in MODELS or key[1] not in {m['id'] for m in MODES} or key[2] not in ROLE_NAMES:continue
        relative=row.get('path')
        if not isinstance(relative,str):continue
        path=(ROOT/relative).resolve()
        if not path.is_relative_to(folder) or path.suffix.lower()!='.mp3' or not path.is_file():continue
        rows.setdefault(key,(row,path))
    return rows,data.get('text','')

def output_catalog(asr=None):
    rows,text=export_rows();files=[];audits,wer_report=wer_results(asr);reviews=wer_reviews()
    for (model,mode,profile_id),(row,path) in rows.items():
        loudness=row.get('export_loudness',{})
        audit=effective_wer(row,checked_wer(row,audits),reviews)
        files.append(dict(model=model,mode=mode,profile_id=profile_id,character=ROLE_NAMES[profile_id],
          duration=row.get('duration'),loudness_lufs=loudness.get('after_lufs'),
          wer={k:audit[k] for k in ('wer_percent','errors','reference_words','substitutions','deletions','insertions','reviewed')} if audit else None,
          audio=f'/render-outputs/{model}/{mode}/{profile_id}.mp3?v='+quote(row.get('mp3_sha256','')[:16]),
          filename=path.name))
    notes={
      'wayu':'Original ใช้เสียงสำเร็จรูปตามบทบาท · LoRA ชุดนี้ฝึกเฉพาะ decoder และค่าเสียง ไม่ได้ฝึกทำนองเสียงใหม่',
      'pythai':'Original มีเสียงชาย/หญิง 2 คน · LoRA ชุดนี้ฝึกเฉพาะ decoder และค่าเสียง ไม่ได้ฝึกทำนองเสียงใหม่',
      'f5':'Original ใช้น้ำหนักเดิม + เสียงมาตรฐานจาก Wayu · Zero-shot ใช้เสียงต้นแบบของคุณ',
      'thonburian':'Original ใช้น้ำหนักเดิม + เสียงมาตรฐานจาก Wayu · Zero-shot ใช้เสียงต้นแบบของคุณ',
      'voxcpm':'Original ออกแบบเสียงด้วยคำบรรยายตัวละคร · Zero-shot ใช้เสียงต้นแบบของคุณ',
    }
    choices=[]
    for asr_id,cfg in ASR_MODELS.items():
        results,_=wer_results(asr_id);count=sum(checked_wer(row,results) is not None for row,_ in rows.values())
        choices.append(dict(id=asr_id,name=cfg['label'],model=cfg['model'],completed=count,ready=bool(rows) and count==len(rows)))
    return dict(total=len(files),expected_total=120,text=text,modes=MODES,asr_choices=choices,selected_asr=wer_report['asr_id'],
      wer_completed=sum(r['wer'] is not None for r in files),wer_asr_model=wer_report.get('model','openai-whisper / large-v3-turbo'),
      models=[dict(id=k,name=v['name'],count=sum(r['model']==k for r in files),note=notes[k]) for k,v in MODELS.items()],
      characters=[dict(id=p['id'],name=ROLE_NAMES[p['id']]) for p in base_profiles()],files=files)
