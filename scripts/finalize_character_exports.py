"""Verify all exports and organize only newly rendered files inside output_render."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import json,collections
from local_config import ROOT
from scripts.render_character_sets import DEST,MODE_FOLDERS,ENGINE_FOLDERS,FILENAMES,TEXT,digest
from scripts.import_clone_voices import write_json

def finalize():
    export_root=DEST.resolve()
    if not export_root.is_relative_to(ROOT.resolve()):raise ValueError('Export root outside project')
    # Validate the complete source set before any directory move.
    plans=[]
    for engine,model_folder in ENGINE_FOLDERS.items():
        for mode,mode_folder in MODE_FOLDERS.items():
            old=(export_root/mode_folder/model_folder).resolve()
            new=(export_root/model_folder/mode_folder).resolve()
            for path in (old,new):
                if not path.is_relative_to(export_root) or path==export_root:raise ValueError('Invalid move target')
            source=old if old.exists() else new
            m=json.loads((source/'manifest.json').read_text('utf-8'))
            if m.get('status')!='completed' or len(m['files'])!=8:raise ValueError(f'Incomplete set: {source}')
            for row in m['files']:
                audio=source/row['filename']
                if row['status']!='completed' or digest(audio)!=row['mp3_sha256']:raise ValueError(f'Invalid export: {audio}')
            plans.append((engine,mode,source,new,m))
    report=dict(text=TEXT,total_files=120,models=5,modes=3,characters=8,files=[],
      native_limitations='Original means base weights with native role conditioning: Wayu stock voice packs; PyThaiTTS has only two male/female speakers, not eight age identities; VoxCPM uses standard age/gender descriptions; F5/Thonburian use eight synthetic stock Wayu prompts (reference conditioning, not prompt-free generation or user voice cloning). No LoRA or postprocessing. Voice design/conditioning does not guarantee precise age or identity.',
      cloning_pipeline='Wayu/PyThaiTTS use their unmodified base TTS followed by OpenVoice V2 zero-shot conversion. F5/Thonburian/VoxCPM use native reference cloning.',
      lora='Latest completed 2026-12-01 adapters; no retraining in this export',
      encoding='MP3 libmp3lame VBR quality 2; each MP3 verified by decoding and SHA-256',human_listening_review=False)
    for engine,mode,source,new,m in plans:
        if source!=new:
            if new.exists():raise FileExistsError(f'Will not overwrite: {new}')
            new.parent.mkdir(exist_ok=True)
            source.rename(new)
        for row in m['files']:
            relative=(new/row['filename']).relative_to(ROOT).as_posix()
            row['path']=relative
            report['files'].append(dict(model=engine,**row))
            jobpath=ROOT/'data/jobs'/f"{row['job_id']}.json"
            job=json.loads(jobpath.read_text('utf-8'));job['render_export']=relative;write_json(jobpath,job)
        if mode=='original':
            counts=collections.Counter(row['wav_sha256'] for row in m['files'])
            m['unique_wav_hashes']=len(counts)
            m['speaker_note']=report['native_limitations']
        write_json(new/'manifest.json',m)
    for name in MODE_FOLDERS.values():
        empty=export_root/name
        if empty.exists():empty.rmdir() # Only succeeds when empty; never recursive deletion.
    actual=list(export_root.rglob('*.mp3'))
    if len(actual)!=120:raise ValueError(f'Expected 120 MP3s, found {len(actual)}')
    report['total_mp3_bytes']=sum(p.stat().st_size for p in actual)
    report['verified']=True
    write_json(export_root/'manifest.json',report)
    print(json.dumps(dict(files=len(actual),models=list(ENGINE_FOLDERS.values()),bytes=report['total_mp3_bytes']),ensure_ascii=False))

if __name__=='__main__':finalize()
