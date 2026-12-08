"""Freeze unmodified native Wayu exports as documented stock role prompts.

No uploaded user reference, LoRA, DSP or converter is used for these prompts.
F5-family checkpoints require a prompt even when their weights are unchanged.
"""
import sys,json,hashlib,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,base_profiles
from scripts.import_clone_voices import write_json

def prepare():
    folder=ROOT/'data/references'
    manifest=json.loads((ROOT/'output_render/Wayu/01_original/manifest.json').read_text('utf-8'))
    voices={}
    for role in base_profiles():
        row=next(r for r in manifest['files'] if r['profile_id']==role['id'])
        job=json.loads((ROOT/'data/jobs'/f"{row['job_id']}.json").read_text('utf-8'))
        p=job['profile']
        assert p['native_output'] and p['voice']==role['voice'] and p['weight_variant']=='base'
        assert not p.get('reference') and not p.get('voice_conversion')
        source=ROOT/'outputs'/f"{row['job_id']}.wav"
        assert hashlib.sha256(source.read_bytes()).hexdigest()==row['wav_sha256']
        target=folder/f"original-stock-{role['id']}.wav"
        if target.exists() and target.read_bytes()!=source.read_bytes():
            raise ValueError('Stock reference already exists with another source')
        if not target.exists():shutil.copyfile(source,target)
        voices[role['id']]=dict(filename=target.name,text=manifest['text'],label='เสียงมาตรฐาน Wayu · '+role['name'],
          native_voice=role['voice'],source_job=row['job_id'],sha256=row['wav_sha256'],origin='synthetic-stock-wayu')
    write_json(folder/'original-stock.json',dict(voices=voices,license='CC BY-NC 4.0 (Wayu source)',
      method='Unmodified base Wayu role voice packs; synthetic reference conditioning for original F5/Thonburian; no user voice or training'))
    print('Prepared 8 stock role references')

if __name__=='__main__':prepare()
