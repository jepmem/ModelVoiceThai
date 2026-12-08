"""Local Thai ASR check. CER is an ASR-assisted check, not a listening-quality score."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
import argparse
import json
import unicodedata


def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFC',text).lower()
                   if unicodedata.category(c)[0] in 'LMN')


def error_rate(expected,predicted):
    a,b=normalize(expected),normalize(predicted)
    prev=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1): row.append(min(row[-1]+1,prev[j]+1,prev[j-1]+(x!=y)))
        prev=row
    return round(prev[-1]/max(1,len(a)),4)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--manifest')
    parser.add_argument('--output',default='.cache/quality/baseline.json')
    args=parser.parse_args()
    if args.manifest:
        items=json.loads(Path(args.manifest).read_text(encoding='utf-8-sig'))
    else:
        jobs=[json.loads(p.read_text(encoding='utf-8')) for p in (ROOT/'data/jobs').glob('*.json')]
        completed=sorted([j for j in jobs if j['status']=='completed'],key=lambda j:j['created'],reverse=True)
        newest={}
        for j in completed:
            if j['model'] not in newest: newest[j['model']]=j
        items=[dict(id=j['id'],model=j['model'],audio=str(ROOT/'outputs'/f"{j['id']}.wav"),expected=j['text']) for j in newest.values()]
        p=json.loads((ROOT/'data/profiles.json').read_text(encoding='utf-8'))[0]
        items.append(dict(id='reference-hero',model='reference',audio=str(ROOT/'data/references'/p['reference']),expected=p['reference_text']))
        items.append(dict(id='reference-f5-human',model='reference',audio=str(ROOT/'models/f5/sample/ref_audio.wav'),expected='ฉันเดินทางไปเที่ยวที่จังหวัดเชียงใหม่ในช่วงฤดูหนาวเพื่อสัมผัสอากาศเย็นสบาย'))
    import torch
    import whisper
    torch.set_num_threads(4)
    model=whisper.load_model('turbo',device='cuda' if torch.cuda.is_available() else 'cpu',download_root=str(ROOT/'models/asr'))
    report=[]
    path=ROOT/args.output
    path.parent.mkdir(parents=True,exist_ok=True)
    for item in items:
        result=model.transcribe(item['audio'],language='th',task='transcribe',temperature=0,
                                condition_on_previous_text=False,verbose=None,
                                fp16=torch.cuda.is_available(),beam_size=5)
        record=dict(item,predicted=result['text'].strip(),cer=error_rate(item['expected'],result['text']))
        report.append(record)
        path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(record,ensure_ascii=True),flush=True)
