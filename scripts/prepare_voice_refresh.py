"""Make role-matched references and non-overlapping experimental training clips."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from scripts.import_clone_voices import write_json, MAPPING
import hashlib
import json
import re


def thai_text(text):
    text=text.strip().replace('ํา','ำ').replace('เเ','แ')
    letters=[c for c in text if c.isalpha()]
    return text if letters and sum('\u0e01'<=c<='\u0e5b' for c in letters)/len(letters)>.7 else ''


def training_spans(result):
    """Full ASR segments first; long ones split only at ASR word boundaries."""
    rows=[];pending=None
    for segment in result['segments']:
        # Thai UTF-8 text naturally compresses more than English; a 2.3 English
        # threshold would reject these fluent, high-confidence Thai recordings.
        if segment.get('no_speech_prob',0)>.35 or segment.get('avg_logprob',-1)<-.65 or segment.get('compression_ratio',1)>4:continue
        text=thai_text(segment['text']);start,end=segment['start'],segment['end']
        if not text:continue
        if pending is not None:
            if start-pending['end']<=.8 and end-pending['start']<=8:
                text=pending['text']+' '+text;start=pending['start']
            pending=None
        if 3<=end-start<=8 and 15<=len(text)<=220:
            rows.append(dict(start=start,end=end,text=text,confidence=segment.get('avg_logprob',-1)))
        elif 0<end-start<3:
            pending=dict(start=start,end=end,text=text)
        elif end-start>8:
            current=[]
            def finish(words):
                if not words:return
                a,b=words[0]['start'],words[-1]['end']
                text=thai_text(''.join(w['word'] for w in words))
                if 3<=b-a<=8 and text and min(w.get('probability',0) for w in words)>.55:
                    rows.append(dict(start=a,end=b,text=text,confidence=segment.get('avg_logprob',-1)))
            for word in segment.get('words',[]):
                if current and word['end']-current[0]['start']>8:
                    finish(current);current=[]
                current.append(word)
            finish(current)
    rows.sort(key=lambda r:r['start'])
    # ASR can return overlapping or duplicated segments. Never train across them.
    clean=[];seen=set()
    for row in rows:
        token=re.sub(r'\s+','',row['text'])
        if token in seen or (clean and row['start']<clean[-1]['end']):continue
        seen.add(token);clean.append(row)
    return clean


def split_spans(spans):
    """Keep independent waveform intervals for validation, without random frame leakage."""
    validation=[row for i,row in enumerate(spans) if i%7==6]
    if not validation and len(spans)>=4:validation=[spans[-1]]
    keys={(r['start'],r['end']) for r in validation}
    train=[row for row in spans if (row['start'],row['end']) not in keys]
    return train,validation


def prepare():
    import numpy as np
    import soundfile as sf
    import librosa
    import whisper
    import torch
    sources=json.loads((ROOT/'data/source_refresh/prepared.json').read_text(encoding='utf-8'))['voices']
    if not sources or len({s['profile_id'] for s in sources})!=len(sources):raise ValueError('Need exactly one prepared recording per incoming role')
    dataset=ROOT/'data/training/voice-refresh-20261130'
    (dataset/'wav16k').mkdir(parents=True,exist_ok=True)
    torch.set_num_threads(4);device='cuda' if torch.cuda.is_available() else 'cpu'
    asr=whisper.load_model(str(ROOT/'models/asr/large-v3-turbo.pt'),device=device)
    references=[];train_rows=[];val_rows=[];review=[];summary=[]
    from word_audit import compare_transcript
    for source in sources:
        if source['language']!='th':
            summary.append(dict(profile_id=source['profile_id'],status='not-thai',language=source['language']));continue
        pid=source['profile_id'];digest=source['source_sha256'][:12]
        result=json.loads((ROOT/source['transcript']).read_text(encoding='utf-8'))
        x,sr=sf.read(ROOT/source['full_audio'],dtype='float32')
        spans=training_spans(result);training,validation=split_spans(spans)
        if len(training)<3 or not validation:raise ValueError(f'{pid}: insufficient non-overlapping Thai segments')
        # Short, complete phrases, rather than the opening by default or a long concatenation.
        candidates=sorted([r for r in spans if r['end']-r['start']<=7.8],
                          key=lambda r:r['confidence']-.04*abs((r['end']-r['start'])-5),reverse=True)
        selected=None
        for row in candidates[:4]:
            clip=x[round(row['start']*sr):round(row['end']*sr)]
            peak=float(np.abs(clip).max())
            if peak<.01 or float(np.mean(np.abs(clip)>.995))>.005:continue
            wav16=librosa.resample(clip,orig_sr=sr,target_sr=16000)
            check=asr.transcribe(wav16,language='th',temperature=0,beam_size=5,condition_on_previous_text=False,
                                 initial_prompt=None,verbose=None,fp16=device=='cuda')['text'].strip()
            score=compare_transcript(row['text'],check)['cer']
            if score<=.06 and (selected is None or score<selected['cer']):
                selected=dict(row,check=check,cer=score,clip=clip,peak=peak)
                if score==0:break
        if selected is None:raise ValueError(f'{pid}: no phrase with a stable independently cropped ASR check')
        name=f'{pid}-refresh-{digest}-{round(selected["start"]*1000)}.wav'
        clip=selected.pop('clip')
        sf.write(ROOT/'data/references'/name,clip*min(1,.97/max(selected['peak'],1e-9)),sr,subtype='PCM_16')
        ref=dict(profile_id=pid,source_filename=source['source_filename'],source_label='เสียงใหม่ · '+Path(MAPPING[pid]).stem,
                 source_sha256=source['source_sha256'],archived_source=source['archived_source'],full_audio=source['full_audio'],
                 full_duration=source['full_duration'],start=selected['start'],end=selected['end'],
                 duration=round(len(clip)/sr,3),sample_rate=sr,reference=name,reference_text=selected['text'],
                 transcript_review='asr_draft_cropped_recheck',asr_cer=selected['cer'],peak=round(selected['peak'],4),
                 rms=round(float(np.sqrt(np.mean(clip**2))),4),batch='voice-refresh-20261130')
        references.append(ref)
        written={'train':[],'val':[]}
        for split,items in (('train',training),('val',validation)):
            for row in items:
                start,end=round(row['start']*sr),round(row['end']*sr)
                audio=librosa.resample(x[start:end],orig_sr=sr,target_sr=16000)
                token=hashlib.sha256(f'{pid}:{digest}:{start}:{end}'.encode()).hexdigest()[:14]
                path=dataset/'wav16k'/f'{pid}-{token}.wav'
                sf.write(path,audio,16000,subtype='PCM_16')
                record=dict(audio=str(path.resolve()),text=row['text'],duration=round(len(audio)/16000,4),dataset_id=0)
                written[split].append(record)
                review.append(dict(profile_id=pid,split=split,audio=record['audio'],source_sha256=source['source_sha256'],
                                   source_start=row['start'],source_end=row['end'],text=row['text'],reviewed=False))
        # Conditioning only uses a different TRAIN clip from the same role.
        for split in ('train','val'):
            for i,row in enumerate(written[split]):
                if i%2==0:
                    ref_row=next(r for r in written['train'] if r['audio']!=row['audio'])
                    row.update(ref_audio=ref_row['audio'],ref_duration=ref_row['duration'])
        train_rows.extend(written['train']);val_rows.extend(written['val'])
        summary.append(dict(profile_id=pid,source_seconds=source['full_duration'],train=len(training),validation=len(validation),
                            reference_seconds=ref['duration'],reference_cer=ref['asr_cer']))
        write_json(ROOT/'data/source_refresh/references.json',dict(voices=references))
        print(json.dumps(summary[-1],ensure_ascii=False),flush=True)
    for name,rows in (('train',train_rows),('val',val_rows)):
        (dataset/f'{name}.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    write_json(dataset/'review.json',review)
    write_json(dataset/'readiness.json',dict(voices=summary,train_samples=len(train_rows),val_samples=len(val_rows),
                                           human_reviewed_samples=0,status='experimental-asr-labels',
                                           split_limitation='Disjoint intervals in the same recordings, not independent recording sessions'))


if __name__=='__main__':prepare()
