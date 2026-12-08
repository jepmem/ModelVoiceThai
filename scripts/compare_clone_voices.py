"""Generate the eight existing characters with all five installed engines via API.

Resume-safe: completed jobs from this batch are kept; preset engines are marked
as baselines, never as clones. Requires the local studio to be running.
"""
import argparse
import json
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from scripts.import_clone_voices import MAPPING, write_json
from quality_policy import resolve_profile
from speech_tools import SPEECH_DEFAULTS
import hashlib

BASE='http://127.0.0.1:7860'
TEXT='สวัสดี วันนี้เราจะออกเดินทางไปด้วยกัน'
ENGINES=['wayu','pythai','f5','thonburian','voxcpm']


def api(path, body=None):
    request=Request(BASE+path, data=json.dumps(body,ensure_ascii=False).encode('utf-8') if body else None,
                    headers={'Content-Type':'application/json'})
    with urlopen(request,timeout=30) as response:return json.load(response)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--models',nargs='+',choices=ENGINES,default=ENGINES)
    args=parser.parse_args()
    manifest=json.loads((ROOT/'data/clone-import.json').read_text(encoding='utf-8'))
    report_path=ROOT/'data/clone-comparison.json'
    report=json.loads(report_path.read_text(encoding='utf-8')) if report_path.exists() else {}
    if report.get('batch')!=manifest['batch'] or report.get('text')!=TEXT:
        report=dict(batch=manifest['batch'],text=TEXT,results=[],method='Runtime + local ASR; not a speaker-similarity or listening test')
    # Read from job files as well so a crash between enqueue and report write can resume.
    state=api('/api/state')
    for pid in MAPPING:
        profile=next(p for p in state['profiles'] if p['id']==pid)
        for model in args.models:
            effective=resolve_profile(model,{**SPEECH_DEFAULTS,**profile})
            signature=hashlib.sha256(json.dumps(effective,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            old=next((r for r in report['results'] if r['profile_id']==pid and r['model']==model),None)
            if old and old['status']=='completed' and old.get('profile_signature')==signature:continue
            candidates=[j for j in api('/api/state')['jobs']
                        if j['model']==model and j['text']==TEXT and j['profile']==effective and j['status']!='failed']
            job=max(candidates,key=lambda j:j['created']) if candidates else api('/api/generate',dict(profile_id=pid,models=[model],text=TEXT,device='auto'))[0]
            print('Generating',pid,model,job['id'],flush=True)
            deadline=time.monotonic()+1900
            while time.monotonic()<deadline:
                job=next(j for j in api('/api/state')['jobs'] if j['id']==job['id'])
                if job['status'] in ('completed','failed'):break
                time.sleep(2)
            if job['status'] not in ('completed','failed'):raise TimeoutError(job['id'])
            row=dict(profile_id=pid,model=model,job_id=job['id'],status=job['status'],
                     profile_signature=signature,
                     kind='clone' if model in ('f5','thonburian','voxcpm') else 'preset_baseline',
                     reference=profile['reference'],audio=job.get('audio'),metrics=job.get('metrics'),error=job.get('error'))
            report['results']=[r for r in report['results'] if not (r['profile_id']==pid and r['model']==model)]+[row]
            write_json(report_path,report)
            print(json.dumps(dict(profile=pid,model=model,status=job['status'],seconds=job.get('metrics',{}).get('generation_seconds'),error=job.get('error')),ensure_ascii=True),flush=True)
    completed=[r for r in report['results'] if r['status']=='completed']
    audit=[dict(id=r['job_id'],model=r['model'],profile_id=r['profile_id'],
                audio=str(ROOT/'outputs'/f"{r['job_id']}.wav"),expected=TEXT) for r in completed]
    write_json(ROOT/'data/clone-audit-manifest.json',audit)
    print('Completed',len(completed),'/',len(MAPPING)*len(args.models),flush=True)
    if any(r['status']!='completed' for r in report['results']):sys.exit(1)


if __name__=='__main__':main()
