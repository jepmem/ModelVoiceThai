"""Publish only generated speech and allowlisted metadata for a static website.

No source recordings, reference clips, model weights or local paths are copied.
Re-run explicitly when the public audio archive should be refreshed.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from local_config import MODELS, base_profiles
from generation_settings import present_job
from quality_policy import RECIPES
from speech_tools import SPEECH_DEFAULTS
from render_outputs import export_rows, output_catalog, output_wer_detail


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def publish(destination=None):
    destination = Path(destination or ROOT/'web/published').resolve()
    if not destination.is_relative_to(ROOT):
        raise ValueError('Publish destination must be inside the project')
    audio_dir = destination/'audio'
    audio_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        raise RuntimeError('FFmpeg is required to publish the generated audio library')
    rows, _ = export_rows()
    audio_urls = {}
    for key, (row, source) in rows.items():
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if digest != row['mp3_sha256']:
            raise ValueError('Output MP3 hash mismatch: '+row['path'])
        target = audio_dir/('-'.join(key)+'-'+digest[:16]+'.mp3')
        if not target.exists():
            shutil.copyfile(source, target)
        audio_urls[key] = '/published/audio/'+target.name

    jobs = []
    for record in (ROOT/'data/jobs').glob('*.json'):
        job = json.loads(record.read_text('utf-8'))
        if job.get('status') != 'completed':
            continue
        audio = job.get('audio', '')
        if not audio.startswith('/outputs/'):
            continue
        source = (ROOT/'outputs'/Path(audio).name).resolve()
        if source.parent != (ROOT/'outputs').resolve() or not source.is_file():
            continue
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        target = audio_dir/(job['id']+'-'+digest[:16]+'.mp3')
        if not target.exists():
            subprocess.run([ffmpeg, '-v', 'error', '-nostdin', '-y', '-i', str(source),
                            '-map_metadata', '-1', '-codec:a', 'libmp3lame', '-b:a', '128k', str(target)], check=True)
        job = present_job(copy.deepcopy(job))
        public = {k:job[k] for k in ('id','model','text','prepared_text','char_count','device',
                    'created','started','finished','status') if k in job}
        public['audio'] = '/published/audio/'+target.name
        public['audio_format'] = 'mp3'
        public['profile'] = {k:job['profile'][k] for k in ('id','name','synthesis_mode','weight_variant',
                    'voice_conversion','voxcpm_adapter') if k in job['profile']}
        public['settings'] = {k:job['settings'][k] for k in ('synthesis_mode','weight_variant','speed',
                    'cfg','steps','seed','postprocess') if k in job.get('settings',{})}
        public['metrics'] = {k:job['metrics'][k] for k in ('duration','sample_rate','generation_seconds',
                    'elapsed','device','timing_basis') if k in job.get('metrics',{})}
        audit = job.get('word_audit',{})
        if audit.get('status') == 'completed' and audit.get('result'):
            public['word_audit'] = dict(status='completed', result={k:v for k,v in audit['result'].items()
                if k in ('expected','transcript','wer','cer','word','char','asr_model','model',
                         'tokenizer','tokenizer_version','normalizer','elapsed_seconds','device')})
        jobs.append(public)
    jobs.sort(key=lambda j:j['created'], reverse=True)

    catalogs, details = {}, {}
    for asr in ('turbo','thai-large-v3'):
        catalog = output_catalog(asr)
        catalog['readonly'] = True
        for row in catalog['files']:
            key = (row['model'],row['mode'],row['profile_id'])
            row['audio'] = audio_urls[key]
            detail = output_wer_detail(*key, asr=asr)
            if detail:
                details[asr+':'+':'.join(key)] = detail
        catalogs[asr] = catalog
    profiles = base_profiles()
    for profile in profiles:
        for key in ('reference','reference_text','reference_source','reference_metadata'):
            profile.pop(key,None)
        profile['subtitle'] = 'เสียงตัวอย่างที่บันทึกไว้'
    state = dict(profiles=profiles, models=[dict(id=k,**v,downloaded=True,tested=True) for k,v in MODELS.items()],
                 voices=[],speech_defaults=SPEECH_DEFAULTS,word_audit=dict(ready=False),
                 voxcpm_adapters=[],weight_catalog={},synthesis_catalog={},
                 model_defaults={m:{k:RECIPES[m][k] for k in ('cfg','steps')} for m in ('f5','thonburian','voxcpm')},
                 jobs=jobs[:100])
    snapshot = dict(version=1,readonly=True,state=state,jobs=jobs,catalogs=catalogs,wer_details=details)
    write_json(destination/'site.json', snapshot)
    print(f'Published {len(rows)} Output MP3s and {len(jobs)} library recordings')
    print('Original Output MP3 bytes preserved; library WAVs encoded to 128 kbps MP3 for delivery')
    print('No source/reference recordings or model weights published')
    return snapshot


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination',type=Path)
    publish(parser.parse_args().destination)
