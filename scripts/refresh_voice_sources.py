"""Discover role subfolders and prepare cached local transcripts of new sources."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from scripts.import_clone_voices import MAPPING, write_json
import argparse
import hashlib
import json
import shutil
import subprocess


def discover_sources(source, previous, known=None):
    """Folder names determine roles. Canonical old files are never mistaken for additions."""
    old={r['profile_id']:r['source_sha256'] for r in previous.get('voices',[])}
    found=[]
    for pid,filename in MAPPING.items():
        folder=source/Path(filename).stem
        files=sorted(p for p in folder.glob('*') if p.is_file() and p.suffix.lower() in ('.mp3','.wav','.flac','.ogg','.m4a'))
        flat=source/filename
        if flat.is_file():files.append(flat)
        for path in files:
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            found.append(dict(profile_id=pid,source=str(path),source_filename=path.name,source_sha256=digest,
                              is_new=digest!=old.get(pid) and digest not in (known or {}).get(pid,set())))
    return found


def prepare(source):
    import numpy as np
    import soundfile as sf
    import torch
    import whisper
    previous=json.loads((ROOT/'data/clone-import.json').read_text(encoding='utf-8'))
    known={pid:{hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'data/voice_sources').glob(f'{pid}-*') if p.is_file()} for pid in MAPPING}
    inventory=discover_sources(source,previous,known)
    paths=ROOT/'data/source_refresh'
    paths.mkdir(parents=True,exist_ok=True)
    write_json(paths/'inventory.json',inventory)
    additions=[r for r in inventory if r['is_new']]
    if not additions:
        print('No unimported audio files; keeping the existing prepared references and dataset.',flush=True)
        return []
    for pid in MAPPING:
        if sum(r['profile_id']==pid for r in additions)>1:raise ValueError(f'{pid}: choose one new recording for this role before importing')
    device='cuda' if torch.cuda.is_available() else 'cpu'
    torch.set_num_threads(4)
    model=whisper.load_model(str(ROOT/'models/asr/large-v3-turbo.pt'),device=device)
    rows=[]
    for item in inventory:
        if not item['is_new']:continue
        pid=item['profile_id'];digest=item['source_sha256'][:12]
        archive=ROOT/'data/voice_sources'/f"{pid}-{digest}{Path(item['source']).suffix.lower()}"
        if not archive.exists():shutil.copy2(item['source'],archive)
        folder=paths/f'{pid}-{digest}';folder.mkdir(parents=True,exist_ok=True)
        full=folder/'full.wav'
        if not full.exists():
            subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(archive),'-ac','1','-ar','24000','-c:a','pcm_s16le',str(full)],
                           check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        x,sr=sf.read(full,dtype='float32')
        if not np.isfinite(x).all() or np.max(np.abs(x))<.001:raise ValueError(f'{pid}: unusable recording')
        cache=folder/'transcript.json'
        if cache.exists():result=json.loads(cache.read_text(encoding='utf-8'))
        else:
            result=model.transcribe(str(full),task='transcribe',temperature=0,beam_size=5,
                                    condition_on_previous_text=False,word_timestamps=True,verbose=None,fp16=device=='cuda')
            write_json(cache,result)
        row=dict(item,archived_source=str(archive.relative_to(ROOT)),full_audio=str(full.relative_to(ROOT)),
                 full_duration=round(len(x)/sr,3),language=result.get('language'),transcript=str(cache.relative_to(ROOT)),
                 text=result['text'],transcript_review='asr_draft',peak=round(float(np.abs(x).max()),4))
        rows.append(row);write_json(paths/'prepared.json',dict(voices=rows,method='local-whisper-turbo-auto-language-no-prompt'))
        print(json.dumps(dict(role=pid,language=row['language'],seconds=row['full_duration'],text_start=row['text'][:120]),ensure_ascii=False),flush=True)
    return rows


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',type=Path,required=True)
    args=parser.parse_args();prepare(args.source.resolve())
