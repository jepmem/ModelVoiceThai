"""ASR-assisted WER for the actual 120 delivered MP3s, with SHA-bound results."""
import sys,json,time,hashlib,subprocess,shutil,argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from word_audit import compare_transcript,NORMALIZER
from local_asr import LocalASR,ASR_MODELS
from scripts.import_clone_voices import write_json

def run(asr='turbo'):
    import torch,numpy as np
    torch.set_num_threads(4)
    manifest=json.loads((ROOT/'output_render/manifest.json').read_text('utf-8'))
    config=ASR_MODELS[asr]
    path=ROOT/'output_render'/config['report']
    report=json.loads(path.read_text('utf-8')) if path.exists() else dict(
      model=config['model'],asr_id=asr,engine=config['engine'],language='th',device='cuda',beam_size=5,temperature=0,
      prompted_with_reference=False,audio_basis='Current exported MP3 after loudness adjustment',
      limitation='ASR-assisted word accuracy estimate, not a speaker similarity/naturalness score. ASR can make mistakes.',files=[])
    expected=manifest['text'];ffmpeg=shutil.which('ffmpeg');assert ffmpeg
    model=None;decoded_cache={}
    for row in manifest['files']:
        source=(ROOT/row['path']).resolve();assert source.is_relative_to((ROOT/'output_render').resolve())
        digest=hashlib.sha256(source.read_bytes()).hexdigest();assert digest==row['mp3_sha256']
        previous=next((r for r in report['files'] if r['path']==row['path'] and r['mp3_sha256']==digest and r['expected']==expected),None)
        if previous and previous['result'].get('normalizer')==NORMALIZER:continue
        started=time.time()
        decoded=subprocess.run([ffmpeg,'-v','error','-i',str(source),'-ac','1','-ar','16000','-f','f32le','pipe:1'],capture_output=True,check=True)
        decoded_sha=hashlib.sha256(decoded.stdout).hexdigest();reused=decoded_cache.get(decoded_sha)
        if previous:transcript=previous['transcript'] # Re-score stored ASR text when only normalization changes.
        elif reused:transcript=reused
        else:
            if model is None:model=LocalASR(asr,device='cuda')
            samples=np.frombuffer(decoded.stdout,dtype=np.float32).copy()
            transcript=model.transcribe(samples)
            decoded_cache[decoded_sha]=transcript
        result=compare_transcript(expected,transcript);word=result['word']
        errors=sum(word[k] for k in ('substitutions','deletions','insertions'))
        item=dict(path=row['path'],model=row['model'],mode=row['mode'],profile_id=row['profile_id'],character=row['character'],
          mp3_sha256=digest,decoded_audio_sha256=decoded_sha,expected=expected,transcript=transcript,
          wer=result['wer'],wer_percent=round(result['wer']*100,2),errors=errors,reference_words=word['reference_count'],
          substitutions=word['substitutions'],deletions=word['deletions'],insertions=word['insertions'],
          result=result,asr_id=asr,asr_model=config['model'],elapsed_seconds=round(time.time()-started,2),finished=time.time(),identical_audio_cache_used=bool(reused))
        report['files']=[r for r in report['files'] if r['path']!=row['path']]+[item]
        report['completed']=len(report['files']);write_json(path,report)
        print(json.dumps({k:item[k] for k in ('model','mode','profile_id','wer_percent','errors','reference_words')},ensure_ascii=False),flush=True)
    report['completed']=len(report['files']);report['summary']=[]
    for engine in dict.fromkeys(r['model'] for r in report['files']):
        for mode in ('original','zero-shot','lora'):
            rows=[r for r in report['files'] if r['model']==engine and r['mode']==mode]
            words=sum(r['reference_words'] for r in rows);errors=sum(r['errors'] for r in rows)
            report['summary'].append(dict(model=engine,mode=mode,files=len(rows),errors=errors,reference_words=words,
              corpus_wer_percent=round(100*errors/words,2) if words else None))
    report.update(finished=time.time(),model=config['model'],asr_id=asr,engine=config['engine'],normalizer=NORMALIZER);write_json(path,report)
    print(json.dumps(report['summary'],ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--asr',choices=ASR_MODELS,default='turbo')
    run(parser.parse_args().asr)
