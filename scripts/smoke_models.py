"""Exercise all five real models via the local HTTP API. Server must be running."""
import json
import sys
import time
from urllib.request import urlopen, Request
BASE='http://127.0.0.1:7860'
def get(path):
    with urlopen(BASE+path, timeout=15) as response:
        return json.load(response)

if __name__=='__main__':
    models=sys.argv[1:] or ['wayu','f5','thonburian','pythai','voxcpm']
    body=json.dumps(dict(profile_id='hero', models=models,
         text='สวัสดีครับ วันนี้เราจะออกเดินทางไปด้วยกัน',device='auto'),ensure_ascii=False).encode('utf-8')
    with urlopen(Request(BASE+'/api/generate',body,{'Content-Type':'application/json'}),timeout=15) as response:
        submitted=json.load(response)
    pending={j['id'] for j in submitted}
    failures=[]
    deadline=time.time()+7200
    print('Submitted:', ', '.join(models), flush=True)
    while pending and time.time()<deadline:
        for job in get('/api/state')['jobs']:
            if job['id'] in pending and job['status'] in ('completed','failed'):
                pending.remove(job['id'])
                print(job['model'],job['status'],job.get('metrics',job.get('error')),flush=True)
                if job['status']=='failed': failures.append(job['model'])
        if pending:time.sleep(3)
    sys.exit(bool(failures or pending))
