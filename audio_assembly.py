"""Join completed local speech jobs in order, without overlapping spoken words."""
import json
import math
import re
from pathlib import Path


def assemble_jobs(root, tracks, output, sample_rate=48000):
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly
    root=Path(root)
    output=Path(output)
    if not tracks or len(tracks)>200:
        raise ValueError('Use 1–200 tracks per scene')
    if sample_rate not in (24000,48000):
        raise ValueError('Use 24000 or 48000 Hz')
    if output.exists() or output.with_suffix('.timeline.json').exists():
        raise FileExistsError('Choose a new output filename; existing scenes are preserved')
    pieces=[];timeline=[];cursor=0
    for index,track in enumerate(tracks):
        jid=track['job_id']
        if not re.fullmatch(r'[a-f0-9]{32}',jid):raise ValueError('Invalid job ID')
        gap=track.get('gap_after_ms',300)
        gain=track.get('gain_db',0)
        if not 0<=gap<=5000 or not -12<=gain<=6:raise ValueError('Invalid gap or gain')
        job=json.loads((root/'data/jobs'/f'{jid}.json').read_text(encoding='utf-8'))
        if job['status']!='completed':raise ValueError(f'Job {jid} is not completed')
        # Derive the audio path from the validated ID, never from caller-supplied paths.
        clean=bool(track.get('clean',True))
        source=root/'outputs'/(jid+'.clean.wav' if clean and job.get('clean_audio') else jid+'.wav')
        wav,sr=sf.read(source,dtype='float32',always_2d=False)
        if wav.ndim>1:wav=wav.mean(axis=1)
        if not len(wav) or not np.isfinite(wav).all():raise ValueError('Invalid audio samples')
        if sr!=sample_rate:
            divisor=math.gcd(sr,sample_rate)
            wav=resample_poly(wav,sample_rate//divisor,sr//divisor).astype(np.float32)
        wav=wav.copy()*10**(gain/20)
        # Eight millisecond fades remove boundary clicks; no speech crossfade.
        fade=min(round(.008*sample_rate),len(wav)//2)
        if fade:
            ramp=np.linspace(0,1,fade,dtype=np.float32)
            wav[:fade]*=ramp;wav[-fade:]*=ramp[::-1]
        timeline.append(dict(index=index+1,job_id=jid,profile_id=job['profile']['id'],
                             model=job['model'],text=job['text'],start=round(cursor/sample_rate,6),
                             duration=round(len(wav)/sample_rate,6),clean=clean,gain_db=gain,
                             gap_after_ms=gap if index<len(tracks)-1 else 0))
        pieces.append(wav);cursor+=len(wav)
        if index<len(tracks)-1:
            silence=np.zeros(round(gap*sample_rate/1000),dtype=np.float32)
            pieces.append(silence);cursor+=len(silence)
        if cursor>sample_rate*3600:raise ValueError('A scene is limited to one hour')
    result=np.concatenate(pieces)
    peak=float(np.max(np.abs(result)))
    limiter_gain=min(1,.98/peak) if peak else 1
    result*=limiter_gain
    output.parent.mkdir(parents=True,exist_ok=True)
    sf.write(output,result,sample_rate,subtype='PCM_16')
    report=dict(audio=str(output),duration=len(result)/sample_rate,sample_rate=sample_rate,
                peak_gain=limiter_gain,tracks=timeline)
    output.with_suffix('.timeline.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report
