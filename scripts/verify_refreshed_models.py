"""Exercise the two other clone-capable engines with newly installed references."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT
from scripts.import_clone_voices import write_json
import time
import app


def verify():
    rows=[]
    for pid,model in (('heroine','f5'),('boy','thonburian')):
        job=app.generate(app.Generate(profile_id=pid,models=[model],text='สวัสดี วันนี้เราจะออกเดินทางไปด้วยกัน',device='cuda'))[0]
        app.update_job(app.jobs[job['id']],quality_review='ทดสอบสร้างด้วยเสียงต้นแบบใหม่ · ยังรอฟังประเมินความเป็นธรรมชาติ')
        while app.jobs[job['id']]['status'] in ('queued','running'):time.sleep(1)
        result=app.jobs[job['id']]
        rows.append(dict(profile_id=pid,model=model,job_id=result['id'],status=result['status'],error=result.get('error'),
                         reference=result['profile']['reference'],audio=result.get('audio'),metrics=result.get('metrics')))
        write_json(ROOT/'data/source_refresh/other-engines.json',dict(results=rows))
        print(model,result['status'],result.get('error',''),flush=True)
        if result['status']!='completed':raise RuntimeError(result.get('error','Generation failed'))


if __name__=='__main__':verify()
