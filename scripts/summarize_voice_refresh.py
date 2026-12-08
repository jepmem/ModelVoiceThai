"""Keep the evaluation auditable and compatible with the sound library."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from scripts.import_clone_voices import write_json
from word_audit import compare_transcript
from voice_adapters import ADAPTER_ID
import json


def summarize():
    report=json.loads((ROOT/'data/source_refresh/evaluation.json').read_text(encoding='utf-8'))
    results=report['results']
    if len(results)!=14 or any('recognized' not in r for r in results):raise ValueError('Need completed paired evaluation for all seven new roles')
    means={variant:{metric:sum(r[metric] for r in results if r['variant']==variant)/7 for metric in ('cer','wer')}
           for variant in ('base',ADAPTER_ID)}
    for row in results:
        path=ROOT/'data/jobs'/f"{row['job_id']}.json";job=json.loads(path.read_text(encoding='utf-8'))
        scores=compare_transcript(report['text'],row['recognized'])
        job['word_audit']=dict(status='completed',finished=job['finished'],result=dict(**scores,
            expected=report['text'],transcript=row['recognized'],reference_basis='prepared_text',audio=row['audio'],
            asr_model='openai/whisper-large-v3-turbo',language='th',device='cuda',beam_size=5,temperature=0,prompted_with_script=False))
        job['quality_review']='เทียบต้นแบบใหม่ · '+('โมเดลเดิม' if row['variant']=='base' else 'LoRA ทดลอง')+' · จับเวลาเมื่อโหลดโมเดลไว้แล้ว · ยังรอฟังประเมินความเป็นธรรมชาติ'
        write_json(path,job)
    report.update(mean_scores=means,default_adapter='base',human_listening_review=False,
                  conclusion='Experimental LoRA has not established a general improvement; keep base as default. ASR does not measure naturalness.')
    write_json(ROOT/'data/source_refresh/evaluation.json',report)
    print(json.dumps(means,indent=2))


if __name__=='__main__':summarize()
