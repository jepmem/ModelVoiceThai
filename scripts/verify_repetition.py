"""Reproduce the reported boy/VoxCPM2 example and audit the new output locally."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from scripts.import_clone_voices import write_json
import app
import time


if __name__=='__main__':
    job=app.generate(app.Generate(profile_id='boy',models=['voxcpm'],text='พี่ฮะๆ พี่มาทำอะไรหรอ ฮะ',device='cuda'))[0]
    current=app.jobs[job['id']]
    app.update_job(current,quality_review='ทดสอบแก้ไม้ยมก · พี่ฮะๆ → พี่ฮะ พี่ฮะ · โมเดลเดิม')
    while current['status'] in ('queued','running'):time.sleep(1)
    if current['status']!='completed':raise RuntimeError(current.get('error','Generation failed'))
    print('TTS completed',current['id'],current['prepared_text'],flush=True)
    app.update_job(current,word_audit=dict(status='queued',created=time.time()))
    app.run_word_audit(current)
    write_json(ROOT/'data/diagnostics/repetition-20261201.json',current)
    print('Audit',current['word_audit'],flush=True)
