"""ASR word-preservation check on actual MP3 conversions vs their source WAVs."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
import json,subprocess,shutil,time
from scripts.import_clone_voices import write_json
from word_audit import compare_transcript

def run():
    import whisper,torch,numpy as np
    torch.set_num_threads(4)
    source=json.loads((ROOT/'output_render/manifest.json').read_text('utf-8'))
    path=ROOT/'output_render/voice_conversion_audit.json'
    report=json.loads(path.read_text('utf-8')) if path.exists() else dict(
      purpose='ASR word preservation, not speaker similarity or naturalness',human_listening_review=False,results=[])
    rows=[r for r in source['files'] if r['mode']=='zero-shot' and r['model'] in ('wayu','pythai')]
    asr=whisper.load_model(str(ROOT/'models/asr/large-v3-turbo.pt'),device='cuda')
    ffmpeg=shutil.which('ffmpeg')
    def transcribe(audio):
        result=subprocess.run([ffmpeg,'-v','error','-i',str(audio),'-ac','1','-ar','16000','-f','f32le','pipe:1'],capture_output=True,check=True)
        wav=np.frombuffer(result.stdout,dtype=np.float32).copy()
        return asr.transcribe(wav,language='th',temperature=0,beam_size=5,condition_on_previous_text=False,
                 initial_prompt=None,verbose=None,fp16=True)['text'].strip()
    for row in rows:
        if any(r['job_id']==row['job_id'] for r in report['results']):continue
        jobpath=ROOT/'data/jobs'/f"{row['job_id']}.json";job=json.loads(jobpath.read_text('utf-8'))
        expected=job['prepared_text'];started=time.time()
        before=transcribe(ROOT/job['metrics']['raw_audio'].lstrip('/'))
        after=transcribe(ROOT/row['path'])
        a=compare_transcript(expected,before);b=compare_transcript(expected,after)
        result=dict(model=row['model'],profile_id=row['profile_id'],job_id=row['job_id'],expected=expected,
          source_transcript=before,converted_transcript=after,source_wer=a['wer'],converted_wer=b['wer'],
          source_cer=a['cer'],converted_cer=b['cer'],audio=row['path'])
        report['results'].append(result)
        job['word_audit']=dict(status='completed',finished=time.time(),result=dict(**b,expected=expected,transcript=after,
          asr_model='openai/whisper-large-v3-turbo',device='cuda',elapsed_seconds=round(time.time()-started,2),
          reference_basis='prepared_text',audio=row['path'],audio_basis='exported MP3',prompted_with_script=False))
        write_json(jobpath,job);write_json(path,report)
        print(json.dumps({k:result[k] for k in ('model','profile_id','source_cer','converted_cer')},ensure_ascii=False),flush=True)
    report['summary']={}
    for engine in ('wayu','pythai'):
        found=[r for r in report['results'] if r['model']==engine]
        report['summary'][engine]={k:sum(r[k] for r in found)/len(found) for k in ('source_wer','converted_wer','source_cer','converted_cer')}
    write_json(path,report)

if __name__=='__main__':run()
