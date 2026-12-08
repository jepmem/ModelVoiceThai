"""Install refreshed references without resetting any saved voice controls."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from scripts.import_clone_voices import MAPPING, write_json
import json
import shutil
import socket
from datetime import datetime


def merge_references(profiles, rows):
    incoming={r['profile_id']:r for r in rows}
    if len(incoming)!=len(rows) or set(incoming)-set(MAPPING):raise ValueError('Invalid or duplicate role IDs')
    if set(incoming)-{p['id'] for p in profiles}:raise ValueError('Unknown role')
    import copy
    updated=copy.deepcopy(profiles)
    for p in updated:
        row=incoming.get(p['id'])
        if row is None:continue
        p.update(reference=row['reference'],reference_text=row['reference_text'],reference_metadata=row,
                 reference_source='ไฟล์ของคุณ · '+row['source_filename'],reference_reviewed=False,
                 subtitle='ต้นแบบใหม่ · '+Path(MAPPING[p['id']]).stem,
                 voxcpm_mode='clone',voxcpm_use_transcript=True)
    return updated


def apply():
    with socket.socket() as sock:
        sock.settimeout(1)
        if sock.connect_ex(('127.0.0.1',7860))==0:raise RuntimeError('Stop the studio before applying reference changes')
    import soundfile as sf
    rows=json.loads((ROOT/'data/source_refresh/references.json').read_text(encoding='utf-8'))['voices']
    for row in rows:
        path=(ROOT/'data/references'/row['reference']).resolve()
        if path.parent!=(ROOT/'data/references').resolve() or not path.is_file():raise ValueError('Invalid reference path')
        if not 3<=sf.info(path).duration<=8 or not row['reference_text'].strip():raise ValueError('Invalid reference audio/text')
    profile_path=ROOT/'data/profiles.json';manifest_path=ROOT/'data/clone-import.json'
    profiles=merge_references(json.loads(profile_path.read_text(encoding='utf-8')),rows)
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    backup=ROOT/'data/backups'/f'voice-refresh-{datetime.now():%Y%m%d-%H%M%S-%f}'
    backup.mkdir(parents=True)
    for path in (profile_path,manifest_path):shutil.copy2(path,backup/path.name)
    # Include the current, previously optimized hero reference rather than the
    # older hero entry in the first import manifest.
    manifest.update(batch='voice-refresh-20261130',voices=[p['reference_metadata'] for p in profiles],
                    transcript_method='Local Whisper turbo; cropped-reference recheck; ASR drafts need human review')
    write_json(profile_path,profiles);write_json(manifest_path,manifest)
    print(json.dumps(dict(updated=[r['profile_id'] for r in rows],backup=str(backup.relative_to(ROOT)))))


if __name__=='__main__':apply()
