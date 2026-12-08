"""Measure and raise quiet MP3 exports using their original lossless WAVs.

Only delivery loudness changes. Source WAVs, models, role settings and user
reference audio remain untouched. All 120 files have a before/after record.
"""
import sys,json,re,hashlib,subprocess,shutil,time,math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from scripts.import_clone_voices import write_json

EXPORT=ROOT/'output_render'
WORK=ROOT/'.cache/loudness-20261208'
TARGET=-18.0
THRESHOLD=-19.0
PEAK=-2.0 # Additional headroom for MP3 reconstruction overshoot.

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def measure(path):
    result=subprocess.run(['ffmpeg','-hide_banner','-nostats','-i',str(path),'-af',
      f'loudnorm=I={TARGET}:TP={PEAK}:LRA=11:print_format=json','-f','null','-'],
      capture_output=True,text=True,encoding='utf-8',errors='replace',check=True)
    raw=json.loads(re.findall(r'\{\s*"input_i".*?\}',result.stderr,re.S)[-1])
    return {k:float(v) if k!='normalization_type' else v for k,v in raw.items()}

def replace_tracked(temp,target,expected):
    assert target.resolve().is_relative_to(EXPORT.resolve())
    if sha(target)!=expected:raise ValueError('Export changed during processing: '+str(target))
    for attempt in range(8):
        try:temp.replace(target);return
        except PermissionError:
            if attempt<7:time.sleep(.25);continue
            # Windows players may allow writes while denying rename/delete.
            # Acquire a write handle before changing any bytes; originals are backed up.
            old=target.read_bytes();new=temp.read_bytes()
            if hashlib.sha256(old).hexdigest()!=expected:raise ValueError('Export changed while waiting')
            with target.open('r+b') as f:
                try:f.write(new);f.truncate();f.flush()
                except BaseException:
                    f.seek(0);f.write(old);f.truncate();f.flush();raise
            if sha(target)!=sha(temp):raise ValueError('Replacement hash mismatch')
            temp.unlink();return

def run():
    import soundfile as sf
    baseline=json.loads((ROOT/'.cache/loudness-before-20261208.json').read_text('utf-8'))
    source={r['path']:r for r in baseline['files']}
    manifest_path=EXPORT/'manifest.json';manifest=json.loads(manifest_path.read_text('utf-8'))
    WORK.mkdir(parents=True,exist_ok=True)
    report_path=WORK/'progress.json'
    report=json.loads(report_path.read_text('utf-8')) if report_path.exists() else dict(
      date='2026-12-08',target_lufs=TARGET,quiet_threshold_lufs=THRESHOLD,normalizer_true_peak_dbtp=PEAK,
      max_allowed_encoded_true_peak_dbtp=-1.0,method='FFmpeg two-pass loudnorm; encode from original lossless WAV',
      scope='MP3 exports only; no model training, voice/tone/speed changes or source WAV modification',files=[])
    for row in manifest['files']:
        relative=row['path'];path=(ROOT/relative).resolve()
        assert path.is_relative_to(EXPORT.resolve()) and path.suffix=='.mp3'
        before=source[relative]
        previous=next((r for r in report['files'] if r['path']==relative),None)
        if previous:
            assert sha(path)==previous['after_sha256'];continue
        assert sha(path)==row['mp3_sha256']==before['sha256']
        record=dict(path=relative,model=row['model'],mode=row['mode'],character=row['character'],
          before_lufs=before['input_i'],before_true_peak_dbtp=before['input_tp'],before_sha256=before['sha256'],adjusted=False)
        if math.isfinite(before['input_i']) and before['input_i']<THRESHOLD:
            wave=ROOT/'outputs'/f"{row['job_id']}.wav"
            assert sha(wave)==row['wav_sha256'],'Original WAV changed'
            backup=WORK/'backups'/path.relative_to(EXPORT);backup.parent.mkdir(parents=True,exist_ok=True)
            if not backup.exists():shutil.copyfile(path,backup)
            assert sha(backup)==before['sha256']
            stats=measure(wave)
            normalizer=(f'loudnorm=I={TARGET}:TP={PEAK}:LRA=11:measured_I={stats["input_i"]}:'
              f'measured_TP={stats["input_tp"]}:measured_LRA={stats["input_lra"]}:'
              f'measured_thresh={stats["input_thresh"]}:offset={stats["target_offset"]}:linear=true:print_format=json')
            temp=WORK/f"{row['job_id']}.mp3"
            result=subprocess.run(['ffmpeg','-hide_banner','-nostats','-y','-i',str(wave),'-af',normalizer,
              '-ar',str(sf.info(wave).samplerate),'-codec:a','libmp3lame','-q:a','2',
              '-metadata',f'title={row["character"]}','-metadata',f'artist=KICKL Local Voice / {row["model"]} / {row["mode"]}',
              str(temp)],capture_output=True,text=True,encoding='utf-8',errors='replace',check=True)
            norm=json.loads(re.findall(r'\{\s*"input_i".*?\}',result.stderr,re.S)[-1])
            after=measure(temp)
            if not (-19.0<=after['input_i']<=-17.0):raise ValueError(f'Unexpected loudness for {relative}: {after}')
            if after['input_tp']>-1.0:raise ValueError(f'Encoded true peak exceeds ceiling for {relative}: {after}')
            subprocess.run(['ffmpeg','-v','error','-i',str(temp),'-f','null','-'],capture_output=True,check=True)
            record.update(adjusted=True,after_lufs=after['input_i'],after_true_peak_dbtp=after['input_tp'],
              loudness_increase_lu=round(after['input_i']-before['input_i'],2),normalization_type=norm['normalization_type'],after_sha256=sha(temp))
            # Journal the fully encoded result before the replacement for recovery.
            write_json(WORK/'pending.json',record)
            replace_tracked(temp,path,before['sha256'])
        else:
            record.update(after_lufs=before['input_i'],after_true_peak_dbtp=before['input_tp'],loudness_increase_lu=0,after_sha256=before['sha256'])
        report['files'].append(record);write_json(report_path,report)
        print(json.dumps(dict(file=relative,before=record['before_lufs'],after=record['after_lufs'],adjusted=record['adjusted']),ensure_ascii=False),flush=True)
    assert len(report['files'])==120
    indexed={r['path']:r for r in report['files']}
    # Update root and per-model manifests with actual delivery processing, retaining
    # the original synthesis settings and original lossless WAV hashes.
    for row in manifest['files']:
        record=indexed[row['path']];assert sha(ROOT/row['path'])==record['after_sha256']
        row['mp3_sha256']=record['after_sha256']
        row['export_loudness']=record
    for leaf in EXPORT.glob('*/*/manifest.json'):
        data=json.loads(leaf.read_text('utf-8'))
        for row in data['files']:
            path=(leaf.parent/row['filename']).relative_to(ROOT).as_posix();record=indexed[path]
            row['mp3_sha256']=record['after_sha256'];row['export_loudness']=record
        write_json(leaf,data)
    adjusted=[r for r in report['files'] if r['adjusted']]
    report['summary']=dict(total=120,adjusted=len(adjusted),unchanged=120-len(adjusted),
      adjusted_lufs_min=min(r['after_lufs'] for r in adjusted),adjusted_lufs_max=max(r['after_lufs'] for r in adjusted),
      adjusted_true_peak_max_dbtp=max(r['after_true_peak_dbtp'] for r in adjusted),
      per_model={e:sum(r['adjusted'] for r in report['files'] if r['model']==e) for e in sorted({r['model'] for r in report['files']})})
    manifest['delivery_loudness']=dict(report='output_render/loudness_report.json',date=report['date'],**report['summary'])
    manifest['total_mp3_bytes']=sum((ROOT/r['path']).stat().st_size for r in manifest['files'])
    manifest['native_limitations']+=' Export MP3s quieter than -19 LUFS were loudness-normalized on 2026-12-08; native source WAVs and model weights remain unchanged.'
    write_json(manifest_path,manifest);write_json(EXPORT/'loudness_report.json',report)
    print(json.dumps(report['summary'],ensure_ascii=False))

if __name__=='__main__':run()
