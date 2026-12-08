"""Render eight named characters per engine/mode through the real studio worker."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,configure_vendor,base_profiles
configure_vendor()
import argparse,json,time,uuid,hashlib,subprocess,shutil
from scripts.import_clone_voices import write_json
from quality_policy import resolve_profile
from speech_tools import SPEECH_DEFAULTS,prepare_for_model
from generation_settings import settings_for

TEXT='ไม่ว่าหนทางข้างหน้าจะยากเพียงใด ฉันจะไม่ทิ้งเธอไว้ข้างหลัง เราจะผ่านเรื่องนี้ไปด้วยกัน'
MODE_FOLDERS={'original':'01_original','zero-shot':'02_zero_shot','lora':'03_lora_latest'}
ENGINE_FOLDERS={'wayu':'Wayu','pythai':'PyThaiTTS','f5':'F5-TTS_Thai','thonburian':'ThonburianTTS','voxcpm':'VoxCPM2'}
FILENAMES={'hero':'พระเอก','heroine':'นางเอก','boy':'เด็กชาย','girl':'เด็กหญิง','man':'ชายวัยกลางคน',
           'woman':'หญิงวัยกลางคน','grandpa':'ชายสูงวัย','grandma':'หญิงสูงวัย'}
DEST=ROOT/'output_render'

def digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def run(engine,mode,only=None,replace=False,retake=False):
    from synthesis_modes import ORIGINAL_REVISION
    if replace and mode!='original':raise ValueError('Replacement is limited to the authorized Original set')
    if retake and not (replace and only):raise ValueError('Retakes require --replace and specific --profile roles')
    import worker,soundfile as sf,numpy as np
    # Reuse one instance only within an engine/mode process; no cross-mode state.
    if engine=='wayu':
        from wayu_tts import ThaiTTS
        owner,name=ThaiTTS,'from_pretrained'
    elif engine in ('f5','thonburian'):
        import model_adapters
        owner,name=model_adapters,'load_thai_flow_model'
    elif engine=='voxcpm':
        from voxcpm import VoxCPM
        owner,name=VoxCPM,'from_pretrained'
    else:owner=None
    if owner:
        original=getattr(owner,name);cache=[]
        def cached(*args,**kwargs):
            if not cache:cache.append(original(*args,**kwargs))
            return cache[0]
        setattr(owner,name,cached)
    folder=DEST/ENGINE_FOLDERS[engine]/MODE_FOLDERS[mode];folder.mkdir(parents=True,exist_ok=True)
    manifest_path=folder/'manifest.json'
    manifest=json.loads(manifest_path.read_text('utf-8')) if manifest_path.exists() else dict(
        model=engine,mode=mode,text=TEXT,created=time.time(),files=[])
    if manifest['text']!=TEXT:raise ValueError('Existing render uses another script; choose a new output root')
    profiles=json.loads((ROOT/'data/profiles.json').read_text('utf-8'))
    native_voices={p['id']:p['voice'] for p in base_profiles()}
    encoder=shutil.which('ffmpeg')
    if not encoder:raise FileNotFoundError('FFmpeg not found')
    for profile in profiles:
        pid=profile['id']
        if only and pid not in ([only] if isinstance(only,str) else only):continue
        target=folder/(FILENAMES[pid]+'.mp3')
        previous=next((r for r in manifest['files'] if r['profile_id']==pid and r.get('status')=='completed'),None)
        current=previous and previous.get('settings',{}).get('original_revision')==ORIGINAL_REVISION and not retake
        if previous and target.exists() and digest(target)==previous['mp3_sha256'] and (not replace or current):
            print('RESUME',engine,mode,pid,flush=True);continue
        if target.exists() and not (replace and previous and digest(target)==previous['mp3_sha256']):
            raise FileExistsError(f'Untracked output will not be overwritten: {target}')
        p=resolve_profile(engine,{**SPEECH_DEFAULTS,**profile,'synthesis_modes':{engine:mode},
            'quality_mode':'recommended','model_speeds':{},'model_pronunciation':{},'pronunciation':''})
        # Comparison export deliberately holds playback treatment constant.
        p.update(speed=1,pitch=0,gain=0,brightness=0,warmth=0,effect='dry',delivery='neutral',seed=42)
        if mode!='original':p['description']=''
        if mode=='original':p['voice']=native_voices[pid]
        prepared,chunks=(TEXT,[TEXT]) if p.get('native_output') else prepare_for_model(TEXT,p,engine)
        jid=uuid.uuid4().hex;started=time.time();wave=ROOT/'outputs'/f'{jid}.wav'
        job=dict(id=jid,model=engine,profile=p,text=TEXT,prepared_text=prepared,char_count=len(TEXT),
          device='cuda',created=started,started=started,status='running',settings=settings_for(engine,p),
          render_export=str(target.relative_to(ROOT)))
        row=dict(profile_id=pid,character=FILENAMES[pid],job_id=jid,filename=target.name,
                 mode=mode,weight_variant=p.get('weight_variant'),weight_sha256=p.get('weight_sha256'))
        try:
            had_cached_model=bool(owner and cache)
            metrics=worker.synthesize(dict(model=engine,profile=p,text=TEXT,device='cuda',output=str(wave)))
            metrics['generation_seconds']=round(time.time()-started,2)
            metrics['timing_basis']='warm' if had_cached_model else 'cold'
            audio,sr=sf.read(wave,dtype='float32')
            if not np.isfinite(audio).all() or np.max(np.abs(audio))<1e-5:raise ValueError('Invalid or silent waveform')
            temp=target.with_suffix('.tmp.mp3')
            result=subprocess.run([encoder,'-hide_banner','-loglevel','error','-y','-i',str(wave),'-vn',
              '-codec:a','libmp3lame','-q:a','2','-metadata',f'title={FILENAMES[pid]}',
              '-metadata',f'artist=KICKL Local Voice / {engine} / {mode}',str(temp)],capture_output=True,text=True)
            if result.returncode:raise RuntimeError(result.stderr[-1500:])
            # Decode the MP3 as a real verification, not only a file-exists check.
            decoded=subprocess.run([encoder,'-hide_banner','-loglevel','error','-i',str(temp),'-f','null','-'],capture_output=True)
            if decoded.returncode:raise ValueError('Exported MP3 failed to decode')
            # Windows media/indexer readers can briefly deny FILE_SHARE_DELETE.
            for attempt in range(40):
                try:
                    temp.replace(target);break
                except PermissionError:
                    if attempt==39:
                        if not (replace and previous):raise
                        # Some Windows audio players allow writes but deny rename/delete.
                        # User authorized replacing this tracked export. Retain recovery
                        # bytes, acquire write access without truncation, then overwrite.
                        old_bytes=target.read_bytes();payload=temp.read_bytes()
                        if digest(target)!=previous['mp3_sha256']:raise ValueError('Output changed while waiting for replacement')
                        backup=ROOT/'.cache'/f"original-recovery-{previous['job_id']}.mp3"
                        if not backup.exists():backup.write_bytes(old_bytes)
                        with target.open('r+b') as handle:
                            try:
                                handle.write(payload);handle.truncate();handle.flush()
                            except BaseException:
                                handle.seek(0);handle.write(old_bytes);handle.truncate();handle.flush();raise
                        if digest(target)!=digest(temp):raise ValueError('Replacement did not match encoded MP3')
                        temp.unlink();break
                    time.sleep(.25)
            if replace and previous:
                old_path=ROOT/'data/jobs'/f"{previous['job_id']}.json"
                old_job=json.loads(old_path.read_text('utf-8'))
                old_job['superseded_by']=jid;old_job.pop('render_export',None);write_json(old_path,old_job)
            job.update(status='completed',audio=f'/outputs/{jid}.wav',clean_audio=metrics['clean_audio'],metrics=metrics,finished=time.time())
            row.update(status='completed',duration=metrics['duration'],sample_rate=sr,mp3_sha256=digest(target),
              wav_sha256=digest(wave),generation_seconds=metrics['generation_seconds'],settings=job['settings'])
        except Exception as exc:
            job.update(status='failed',error=f'{type(exc).__name__}: {exc}',finished=time.time())
            row.update(status='failed',error=job['error'])
            raise
        finally:
            write_json(ROOT/'data/jobs'/f'{jid}.json',job)
            if row.get('status')=='failed' and previous:
                manifest.setdefault('failed_replacements',[]).append(row)
            else:
                manifest['files']=[r for r in manifest['files'] if r['profile_id']!=pid]+[row]
            write_json(manifest_path,manifest)
        print(json.dumps(dict(model=engine,mode=mode,role=pid,duration=row.get('duration'),status=row['status']),ensure_ascii=False),flush=True)
    manifest['status']='completed' if len([r for r in manifest['files'] if r['status']=='completed'])==8 else 'partial'
    write_json(manifest_path,manifest)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--engine',required=True,choices=ENGINE_FOLDERS);p.add_argument('--mode',required=True,choices=MODE_FOLDERS);p.add_argument('--profile',choices=FILENAMES,nargs='+');p.add_argument('--replace',action='store_true');p.add_argument('--retake',action='store_true')
    a=p.parse_args();run(a.engine,a.mode,a.profile,a.replace,a.retake)
