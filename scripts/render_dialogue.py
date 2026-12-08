"""Generate a multi-character dialogue via the running studio, then join its WAVs."""
import argparse
import json
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT, MODELS
from quality_policy import resolve_profile
from speech_tools import SPEECH_DEFAULTS
from audio_assembly import assemble_jobs
from scripts.compare_clone_voices import api
from scripts.import_clone_voices import write_json


def render_dialogue(scene, output):
    state=api('/api/state')
    profiles={p['id']:p for p in state['profiles']}
    lines=scene.get('lines',[])
    if not 1<=len(lines)<=200:raise ValueError('Use 1–200 dialogue lines')
    default_model=scene.get('model','voxcpm')
    # Validate the entire scene before submitting expensive synthesis.
    for line in lines:
        if line.get('profile_id') not in profiles:raise ValueError('Unknown character ID')
        if line.get('model',default_model) not in MODELS:raise ValueError('Unknown model')
        if not isinstance(line.get('text'),str) or not 1<=len(line['text'].strip())<=1600:
            raise ValueError('Each line needs 1–1600 characters')
        if not 0<=line.get('gap_after_ms',350)<=5000 or not -12<=line.get('gain_db',0)<=6:
            raise ValueError('Invalid gap or gain')
    if output.exists():raise FileExistsError('Choose a new scene output filename')
    tracks=[]
    for index,line in enumerate(lines):
        pid=line['profile_id'];model=line.get('model',default_model)
        text=line['text'].strip()
        effective=resolve_profile(model,{**SPEECH_DEFAULTS,**profiles[pid]})
        candidates=[j for j in api('/api/state')['jobs'] if j['status']=='completed'
                    and j['text']==text and j['model']==model and j['profile']==effective]
        job=max(candidates,key=lambda j:j['created']) if candidates else api('/api/generate',dict(profile_id=pid,models=[model],text=text,device='auto'))[0]
        print(f"Line {index+1}/{len(lines)}: {pid} / {model} / {job['id']}",flush=True)
        deadline=time.monotonic()+1900
        while job['status'] in ('queued','running') and time.monotonic()<deadline:
            time.sleep(2)
            job=next(j for j in api('/api/state')['jobs'] if j['id']==job['id'])
        if job['status']!='completed':raise RuntimeError(job.get('error','Generation timeout'))
        tracks.append(dict(job_id=job['id'],gap_after_ms=line.get('gap_after_ms',350),
                           gain_db=line.get('gain_db',0),clean=line.get('clean',True)))
        write_json(output.with_suffix('.tracks.json'),dict(tracks=tracks))
    return assemble_jobs(ROOT,tracks,output)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    output=args.output.resolve()
    if not output.is_relative_to(ROOT/'outputs') or output.suffix.lower()!='.wav':
        parser.error('--output must be a new .wav inside the project outputs folder')
    output.parent.mkdir(parents=True,exist_ok=True)
    scene=json.loads(args.scene.read_text(encoding='utf-8-sig'))
    result=render_dialogue(scene,output)
    print(json.dumps(result,ensure_ascii=True),flush=True)
