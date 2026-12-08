"""Extend the seven-role dataset with the unchanged hero recording; keep disjoint splits."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from scripts.import_clone_voices import write_json
from scripts.prepare_voice_refresh import training_spans,split_spans
from speech_tools import prepare_text
import json,hashlib


def prepare():
    import numpy as np,soundfile as sf,librosa,torch,whisper
    torch.set_num_threads(4)
    data=ROOT/'data/training/voice-refresh-20261201';data.mkdir(parents=True,exist_ok=True)
    previous=ROOT/'data/training/voice-refresh-20261130'
    old_review=json.loads((previous/'review.json').read_text(encoding='utf-8'))
    profiles=json.loads((ROOT/'data/profiles.json').read_text(encoding='utf-8'))
    hero=next(p for p in profiles if p['id']=='hero')['reference_metadata']
    source=ROOT/hero['archived_source']
    x,sr=librosa.load(source,sr=16000,mono=True)
    transcript=data/'hero-asr-draft.json'
    if transcript.exists():result=json.loads(transcript.read_text(encoding='utf-8'))
    else:
        model=whisper.load_model(str(ROOT/'models/asr/large-v3-turbo.pt'),device='cuda')
        result=model.transcribe(x,language='th',temperature=0,beam_size=5,word_timestamps=True,
                               condition_on_previous_text=False,initial_prompt=None,verbose=None)
        write_json(transcript,result)
    train,val=split_spans(training_spans(result))
    if len(train)<2 or not val:raise ValueError('Insufficient hero clips for a separate validation split')
    reviews=[];splits={}
    for split,new in [('train',train),('val',val)]:
        rows=[json.loads(s) for s in (previous/f'{split}.jsonl').read_text(encoding='utf-8').splitlines()]
        added=[]
        for i,row in enumerate(new):
            path=data/f'hero-{split}-{i}.wav'
            a,b=round(row['start']*sr),round(row['end']*sr)
            sf.write(path,x[a:b],sr,subtype='PCM_16')
            added.append(dict(audio=str(path.resolve()),text=row['text'],duration=round((b-a)/sr,4),dataset_id=0))
            reviews.append(dict(profile_id='hero',split=split,audio=str(path.resolve()),source_sha256=hero['source_sha256'],
                                source_start=row['start'],source_end=row['end'],text=row['text'],reviewed=False))
        splits[split]=rows+added
    hero_train=[r for r in splits['train'] if Path(r['audio']).parent==data]
    for split,rows in splits.items():
        for i,row in enumerate(rows):
            row['text']=prepare_text(row['text'],dict(split_sentences=False))[0]
            if Path(row['audio']).parent==data and i%2==0:
                ref=next(r for r in hero_train if r['audio']!=row['audio'])
                row.update(ref_audio=ref['audio'],ref_duration=ref['duration'])
        (data/f'{split}.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows),encoding='utf-8')
    write_json(data/'review.json',old_review+reviews)
    ready=dict(roles=8,train_samples=len(splits['train']),val_samples=len(splits['val']),hero_train=len(train),hero_val=len(val),
               human_reviewed_samples=0,labels='ASR drafts',train_seconds=sum(r['duration'] for r in splits['train']),
               val_seconds=sum(r['duration'] for r in splits['val']),split_limitation='Disjoint intervals in the same source recordings; no independent recording sessions')
    write_json(data/'readiness.json',ready);print(json.dumps(ready),flush=True)


if __name__=='__main__':prepare()
