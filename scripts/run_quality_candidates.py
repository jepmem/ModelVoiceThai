"""Generate reproducible candidates on the user's latest passage, without editing profiles."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
import copy
import json
import subprocess

if __name__=='__main__':
    jobs=[json.loads(f.read_text(encoding='utf-8')) for f in (ROOT/'data/jobs').glob('*.json')]
    jobs=sorted([j for j in jobs if j['status']=='completed'],key=lambda j:j['created'],reverse=True)
    latest={}
    for j in jobs:
        if j['model'] not in latest:latest[j['model']]=j
    recipes=[
        ('f5-classic','f5',dict(f5_architecture='classic')),
        ('f5-classic-sway','f5',dict(f5_architecture='classic',f5_sway=-1,steps=48)),
        ('thon-classic','thonburian',dict(f5_architecture='classic',f5_sway=-1,steps=48)),
        ('thon-v1-sway','thonburian',dict(f5_architecture='v1',f5_sway=-1,steps=48)),
        ('pythai-makham','pythai',dict(pythai_engine='makham')),
        ('wayu-fastg2p','wayu',dict(wayu_frontend='fastthaig2p')),
        ('vox-clone','voxcpm',dict(voxcpm_mode='clone',voxcpm_use_transcript=False,description='',delivery='neutral',steps=16)),
        ('vox-clone-transcript','voxcpm',dict(voxcpm_mode='clone',voxcpm_use_transcript=True,description='',delivery='neutral',steps=16)),
    ]
    folder=ROOT/'.cache/quality'
    folder.mkdir(parents=True,exist_ok=True)
    manifest=[]
    for label,key,overrides in recipes:
        source=latest[key]
        profile=copy.deepcopy(source['profile'])
        profile.update(overrides,effect='dry',pitch=0,gain=0)
        output=ROOT/'outputs'/f'quality-{label}.wav'
        request=dict(model=key,profile=profile,text=source['text'],device='auto',output=str(output))
        request_path=folder/f'{label}.request.json'
        request_path.write_text(json.dumps(request,ensure_ascii=False,indent=2),encoding='utf-8')
        with (folder/f'{label}.log').open('w',encoding='utf-8') as stream:
            result=subprocess.run([sys.executable,'-u',str(ROOT/'worker.py'),str(request_path)],
                                  cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,timeout=900)
        print(label,'OK' if result.returncode==0 else 'FAILED',flush=True)
        if result.returncode==0:
            manifest.append(dict(id=label,model=key,audio=str(output),expected=source['text'],overrides=overrides))
            (folder/'candidates.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
