"""Keep the failed outputs and publish an honest local A/B comparison."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,MODELS
import json
import shutil
import uuid

if __name__=='__main__':
    baseline=json.loads((ROOT/'.cache/quality/baseline.json').read_text(encoding='utf-8'))
    candidates=json.loads((ROOT/'.cache/quality/candidate-audit.json').read_text(encoding='utf-8'))
    before={r['model']:r for r in baseline if r['model']!='reference'}
    after={r['id']:r for r in candidates}
    picks={'wayu':None,'f5':'f5-classic-sway','thonburian':'thon-v1-sway',
           'pythai':'pythai-makham','voxcpm':'vox-clone-transcript'}
    notes={
        'wayu':'คงระบบแปลงเสียงเดิมไว้ ระบบทางเลือกที่ทดลองให้คำอ่านด้อยลงในบทนี้',
        'f5':'แก้สถาปัตยกรรมให้ตรงกับ checkpoint Thai classic และแก้ sampling ที่ทำให้เกิดคำซ้ำ',
        'thonburian':'คงสถาปัตยกรรม V1 และใช้ sampling แยกจาก F5 Thai ผลคำอ่านของบทนี้ยังใกล้เคียงเดิม',
        'pythai':'เปลี่ยนจาก Paradee INT8 เสียงหญิงเดียว เป็น MakHam 82M แบบเต็ม เลือกเสียงชายหรือหญิงตามตัวละคร',
        'voxcpm':'ใช้ไฟล์อ้างอิงและข้อความตรงกัน ลดคำสั่งบรรยายที่ไม่จำเป็น และแยกค่า inference ออกจาก F5',
    }
    rows=[]
    for key,choice in picks.items():
        original=before[key]
        chosen=after[choice] if choice else original
        filename=Path(original['audio']).name
        before_data=dict(audio='/outputs/'+filename,predicted=original['predicted'],cer=original['cer'])
        if choice:
            name=uuid.uuid5(uuid.NAMESPACE_URL,'kickl-quality-'+choice).hex+'.wav'
            shutil.copy2(chosen['audio'],ROOT/'outputs'/name)
            url='/outputs/'+name
        else:url=before_data['audio']
        rows.append(dict(model=key,expected=original['expected'],before=before_data,
                         after=dict(audio=url,predicted=chosen['predicted'],cer=chosen['cer']),
                         changed=choice is not None,note=notes[key]))
    report=dict(method='Whisper large-v3-turbo / Thai / no transcript prompt',
                limitation='ASR-assisted character error rate on one passage; not a listening-quality score.',models=rows)
    (ROOT/'data/quality-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    text=['# ผลตรวจคุณภาพเสียงและการแก้ไข','',
          'ตรวจจากบทล่าสุดของผู้ใช้ด้วย Whisper large-v3-turbo ภาษาไทยแบบ local โดยไม่ใส่บทต้นฉบับเป็น prompt ให้ ASR',
          'ตัวเลขด้านล่างเป็นความคลาดเคลื่อนตัวอักษรจาก ASR (CER) ไม่ใช่คะแนนความไพเราะ ASR อาจสะกดคำพ้องเสียง เช่น ข้า/ค่า หรือ ไห้/ให้ ผิดได้ จึงใช้เพื่อตรวจคำซ้ำ ขาดหาย และเปรียบเทียบบนบทเดียวกันเท่านั้น','',
          '| โมเดล | CER ก่อน | CER หลัง | สิ่งที่เปลี่ยน |','|---|---:|---:|---|']
    for row in rows:
        text.append(f"| {MODELS[row['model']]['name']} | {row['before']['cer']*100:.1f}% | {row['after']['cer']*100:.1f}% | {row['note']} |")
    heldout_path=ROOT/'.cache/quality/heldout-audit.json'
    if heldout_path.exists():
        heldout=json.loads(heldout_path.read_text(encoding='utf-8'))
        text+=['','## ตรวจซ้ำอีกบทผ่าน API จริง','',
               'บทที่ไม่ได้ใช้เลือกสูตร: “สวัสดีครับ วันนี้เราจะออกเดินทางไปด้วยกัน”',
               'สร้างครบทั้ง 5 โมเดลด้วยโหมดแนะนำ ผล ASR ด้านล่างเป็นเพียงบทสั้นอีกหนึ่งบท ไม่ใช่การวัดคุณภาพเสียงโดยผู้ฟัง','',
               '| โมเดล | CER | ข้อความที่ ASR ถอดได้ |','|---|---:|---|']
        for item in heldout:
            text.append(f"| {MODELS[item['model']]['name']} | {item['cer']*100:.1f}% | {item['predicted']} |")
    text+=['','ฟังก่อน–หลังได้ในหน้า **โมเดลในเครื่อง** ของเว็บ http://127.0.0.1:7860/#models',
           '','## การตรวจซ้ำ','',
           'ติดตั้ง dependencies เพิ่มด้วย `requirements-quality.txt` แล้วใช้ `scripts/audit_quality.py`',
           'ไฟล์ audit และรายการ candidates อยู่ใน `.cache/quality/` เสียงเก่าไม่ถูกเขียนทับ',
           '','## ขอบเขตของผล','',
           'ยังไม่ได้ประเมิน MOS โดยผู้ฟังหรือทดสอบทุกคำและทุกช่วงวัย ไม่รับรองว่าสูตรนี้ดีที่สุดกับทุกบท',
           'Wayu และ Thonburian ยังมีข้อจำกัดของเสียงและคำอ่านอยู่ ผลที่ระบบทางเลือกแย่ลงไม่ได้ถูกเลือกมาใช้',
           'การแก้ F5 เป็นทั้ง config ที่ตรงกับ checkpoint และ sampling ไม่ใช่การฝึกน้ำหนักใหม่',
           '','## แผงปรับเสียงแบบง่าย','',
           'ใช้ค่าที่แนะนำแยกตามโมเดลเป็นค่าเริ่มต้น เลือกตัวละคร ความเร็ว และบรรยากาศแล้วสร้างได้',
           'ค่าทางเทคนิค คำอ่าน และเสียงอ้างอิงเก็บไว้ใต้ “ปรับละเอียดด้วยตัวเอง”',
           'ทุ้ม–แหลมเปลี่ยน pitch; ความดังเปลี่ยน gain ทั้งสองอย่างแยกกันและไม่จำเป็นต้องปรับเพื่อเริ่มใช้']
    (ROOT/'QUALITY_REVIEW.md').write_text('\n'.join(text)+'\n',encoding='utf-8')
    print('Published five A/B comparisons',flush=True)
