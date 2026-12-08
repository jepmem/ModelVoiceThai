"""Check actual role inputs, decoded audio and approximate voiced pitch.

Pitch estimates are acoustic checks, not a gender/age classifier or listening score.
"""
import sys,json,hashlib,subprocess,shutil,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,base_profiles
from synthesis_modes import ORIGINAL_REVISION,original_description
from scripts.render_character_sets import ENGINE_FOLDERS
from scripts.import_clone_voices import write_json

def estimate_pitch(path):
    import numpy as np,soundfile as sf
    from scipy.signal import resample_poly,correlate,find_peaks
    a,sr=sf.read(path,dtype='float32');a=resample_poly(a,16000,sr);sr=16000;values=[]
    for start in range(0,len(a)-1024,320):
        frame=a[start:start+1024];frame=frame-frame.mean()
        if np.sqrt(np.mean(frame*frame))<.015:continue
        window=frame*np.hanning(len(frame));ac=correlate(window,window,mode='full',method='fft')[1023:]
        lo,hi=int(sr/500),int(sr/65);peaks,_=find_peaks(ac[lo:hi])
        if len(peaks):
            best=lo+peaks[np.argmax(ac[lo:hi][peaks])]
            if ac[best]/max(ac[0],1e-9)>.55:values.append(sr/best)
    return round(float(np.median(values)),1) if values else None

def verify():
    report=dict(revision=ORIGINAL_REVISION,created=time.time(),human_listening_review=False,
      pitch_note='Approximate voiced F0 from 16 kHz windowed autocorrelation; not a gender/age or naturalness score',models={})
    encoder=shutil.which('ffmpeg');assert encoder
    roles={p['id']:p for p in base_profiles()}
    for engine,name in ENGINE_FOLDERS.items():
        folder=ROOT/'output_render'/name/'01_original'
        m=json.loads((folder/'manifest.json').read_text('utf-8'));rows=[]
        assert len(m['files'])==8 and m['status']=='completed'
        for row in m['files']:
            job=json.loads((ROOT/'data/jobs'/f"{row['job_id']}.json").read_text('utf-8'));p=job['profile']
            assert p['original_revision']==ORIGINAL_REVISION and p['weight_variant']=='base' and p['native_output']
            assert not p.get('voice_conversion') and p['effect']=='dry' and p['speed']==1
            assert all(p[k]==0 for k in ('pitch','gain','brightness','warmth'))
            role=roles[p['id']];assert p['voice']==role['voice']
            if engine in ('f5','thonburian'):
                assert p['reference']==f"original-stock-{p['id']}.wav" and p['reference_origin']=='synthetic-stock-wayu'
            else:assert not p.get('reference')
            if engine=='voxcpm':assert p['description']==original_description(role)
            mp3=folder/row['filename'];wave=ROOT/'outputs'/f"{row['job_id']}.wav"
            assert hashlib.sha256(mp3.read_bytes()).hexdigest()==row['mp3_sha256']
            assert hashlib.sha256(wave.read_bytes()).hexdigest()==row['wav_sha256']
            subprocess.run([encoder,'-v','error','-i',str(mp3),'-f','null','-'],check=True,capture_output=True)
            rows.append(dict(profile_id=p['id'],job_id=row['job_id'],audio=mp3.relative_to(ROOT).as_posix(),
                expected_role_voice=role['voice'],reference=p.get('reference'),description=p.get('description'),
                estimated_median_f0_hz=estimate_pitch(wave),wav_sha256=row['wav_sha256']))
        male=next(r for r in rows if r['profile_id']=='hero');female=next(r for r in rows if r['profile_id']=='heroine')
        assert male['wav_sha256']!=female['wav_sha256'],'Hero and heroine waveforms are identical'
        report['models'][engine]=dict(files=8,hero_heroine_identical=False,unique_wav_hashes=len({r['wav_sha256'] for r in rows}),
          limitation='Only two original speaker identities, male/female; ages share a speaker' if engine=='pythai' else None,results=rows)
    report['verified_files']=40;write_json(ROOT/'output_render/original_role_audit.json',report)
    print(json.dumps({e:{'unique_waves':v['unique_wav_hashes'],'pitch_hz':{r['profile_id']:r['estimated_median_f0_hz'] for r in v['results']}} for e,v in report['models'].items()},ensure_ascii=False))

if __name__=='__main__':verify()
