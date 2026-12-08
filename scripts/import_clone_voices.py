"""Prepare eight named local recordings; never edits the source folder.

Preparation writes a reviewable manifest. --apply requires the studio to be stopped,
backs up profiles, and installs references without overwriting previous WAV files.
"""
import argparse
import hashlib
import json
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local_config import ROOT

MAPPING = {
    'hero': 'พระเอก.mp3', 'heroine': 'นางเอก.mp3',
    'boy': 'เด็กผู้ชาย.mp3', 'girl': 'เด็กผู้หญิง.mp3',
    'man': 'วัยกลางคนชาย.mp3', 'woman': 'วัยกลางคนหญิง.mp3',
    'grandpa': 'สูงอายุชาย.mp3', 'grandma': 'สูงอายุหญิง.mp3',
}


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    for attempt in range(20):
        try:
            tmp.replace(path)
            return
        except PermissionError:
            if attempt==19:raise
            time.sleep(.05)


def choose_excerpt(result, length):
    """Prefer complete ASR segments over arbitrary cuts through a syllable."""
    segments = [s for s in result['segments'] if s['text'].strip() and s.get('no_speech_prob', 0) < .6]
    choices = []
    for i, first in enumerate(segments):
        for last in segments[i:]:
            start, end = max(0, first['start']-.12), min(length, last['end']+.16)
            if end-start > 7.8:
                break
            if end-start < 3:
                continue
            selected = [s for s in segments[i:] if s['start'] <= last['start']]
            text = ''.join(s['text'] for s in selected).strip()
            if not 15 <= len(text) <= 160:
                continue
            confidence = sum(s.get('avg_logprob', -1) for s in selected)/len(selected)
            score = confidence + .05*min(end-start, 6) - .002*start
            choices.append((score, start, end, text))
    if not choices:
        # Whisper's word boundaries are a fallback when one segment is long.
        words = [w for s in segments for w in s.get('words', []) if w['word'].strip()]
        for i, first in enumerate(words):
            selected = []
            for word in words[i:]:
                if word['end']-first['start'] > 7.4:
                    break
                selected.append(word)
            if selected and selected[-1]['end']-first['start'] >= 3:
                text = ''.join(w['word'] for w in selected).strip()
                choices.append((sum(w.get('probability', 0) for w in selected)/len(selected),
                                max(0, first['start']-.12), min(length, selected[-1]['end']+.16), text))
    if not choices:
        raise ValueError('No usable 3–8 second speech excerpt; select a clip manually.')
    _, start, end, text = max(choices)
    return round(start, 3), round(end, 3), text


def apply_manifest(manifest):
    with socket.socket() as sock:
        sock.settimeout(1)
        if sock.connect_ex(('127.0.0.1', 7860)) == 0:
            raise RuntimeError('Stop the studio on port 7860 before applying profiles.')
    path = ROOT/'data/profiles.json'
    profiles = json.loads(path.read_text(encoding='utf-8'))
    incoming = {r['profile_id']: r for r in manifest['voices']}
    if len(manifest['voices']) != 8 or set(incoming) != set(MAPPING) or not set(incoming).issubset({p['id'] for p in profiles}):
        raise ValueError('The manifest must contain all eight existing profile IDs exactly once.')
    # Validate every reference before changing any profile.
    import soundfile as sf
    for row in incoming.values():
        reference = ROOT/'data/references'/row['reference']
        if reference.parent != ROOT/'data/references' or not reference.is_file():
            raise ValueError('Invalid local reference path')
        if not 2 <= sf.info(reference).duration <= 8 or not row['reference_text'].strip():
            raise ValueError('Invalid reference duration or transcript')
    backup = ROOT/'data/backups'/f"profiles-before-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    backup.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, backup)
    for profile in profiles:
        row = incoming.get(profile['id'])
        if not row:
            continue
        profile.update(reference=row['reference'], reference_text=row['reference_text'],
                       reference_source='ไฟล์ของคุณ · '+row['source_filename'],
                       reference_reviewed=False, reference_metadata=row,
                       quality_mode='recommended', voxcpm_mode='clone', voxcpm_use_transcript=True,
                       subtitle='อ้างอิง: '+Path(row['source_filename']).stem)
        # The old +2 st merely simulated children from teen preset voices.
        # The new child recordings already contain their intended pitch.
        if profile['id'] in ('boy', 'girl') and profile['pitch'] == 2:
            profile['pitch'] = 0
    write_json(path, profiles)
    return str(backup.relative_to(ROOT))


def prepare(source):
    import numpy as np
    import soundfile as sf
    import torch
    import whisper
    torch.set_num_threads(4)
    files = [(pid, source/filename) for pid, filename in MAPPING.items()]
    for _, file in files:
        if not file.is_file():
            raise FileNotFoundError(file)
    hashes = {pid: hashlib.sha256(file.read_bytes()).hexdigest() for pid, file in files}
    batch = 'named-'+hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:12]
    folder = ROOT/'data/clone_imports'/batch
    folder.mkdir(parents=True, exist_ok=True)
    sources = ROOT/'data/voice_sources'
    sources.mkdir(parents=True, exist_ok=True)
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = whisper.load_model('turbo', device=device, download_root=str(ROOT/'models/asr'))
    manifest = dict(batch=batch, source_directory=str(source), ignored=['นางเอกแนวหวาน.mp3'],
                    transcript_method='Whisper large-v3-turbo Thai, no text prompt; needs human review', voices=[])
    for pid, file in files:
        digest = hashes[pid][:12]
        original = sources/f'{pid}-{digest}.mp3'
        if not original.exists():
            shutil.copy2(file, original)
        full = folder/f'{pid}-full.wav'
        if not full.exists():
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(original),
                            '-ac', '1', '-ar', '24000', '-c:a', 'pcm_s16le', str(full)], check=True)
        audio, sr = sf.read(full, dtype='float32')
        cache = folder/f'{pid}-transcript.json'
        if cache.exists():
            result = json.loads(cache.read_text(encoding='utf-8'))
        else:
            result = model.transcribe(str(full), language='th', temperature=0, beam_size=5,
                                      condition_on_previous_text=False, word_timestamps=True,
                                      verbose=None, fp16=device == 'cuda')
            write_json(cache, result)
        start, end, transcript = choose_excerpt(result, len(audio)/sr)
        clip = audio[round(start*sr):round(end*sr)]
        peak = float(np.max(np.abs(clip)))
        if not np.isfinite(clip).all() or peak < .005:
            raise ValueError(f'{pid}: reference has no usable speech')
        # Attenuate clipping only; never pitch-shift, stretch, denoise or reverberate.
        if peak > .97:
            clip = clip*(.97/peak)
        name = f'{pid}-user-{digest}-{round(start*1000)}.wav'
        reference = ROOT/'data/references'/name
        if not reference.exists():
            sf.write(reference, clip, sr, subtype='PCM_16')
        row = dict(profile_id=pid, source_filename=file.name, source_sha256=hashes[pid],
                   archived_source=str(original.relative_to(ROOT)), full_duration=round(len(audio)/sr, 3),
                   start=start, end=end, duration=round(len(clip)/sr, 3), sample_rate=sr,
                   reference=name, reference_text=transcript, transcript_review='asr_draft',
                   peak=round(float(np.max(np.abs(clip))), 4),
                   rms=round(float(np.sqrt(np.mean(clip**2))), 4), batch=batch)
        manifest['voices'].append(row)
        write_json(folder/'manifest.json', manifest)
        print(json.dumps(row, ensure_ascii=True), flush=True)
    write_json(ROOT/'data/clone-import.json', manifest)
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--manifest', type=Path, help='Apply an already prepared manifest; do not run ASR again')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if args.manifest:
        manifest = json.loads(args.manifest.read_text(encoding='utf-8-sig'))
    elif args.source:
        manifest = prepare(args.source.resolve())
    else:
        parser.error('Use --source or --manifest')
    if args.apply:
        backup = apply_manifest(manifest)
        print('Applied all eight references. Backup:', backup, flush=True)
