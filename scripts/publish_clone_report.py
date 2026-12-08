"""Publish measured clone checks and five ordered cast reels without grading timbre."""
import argparse
import json
import sys
import uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT, MODELS
from audio_assembly import assemble_jobs
from scripts.import_clone_voices import MAPPING, write_json


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit',type=Path)
    args=parser.parse_args()
    report_path=ROOT/'data/clone-comparison.json'
    report=json.loads(report_path.read_text(encoding='utf-8'))
    profiles={p['id']:p for p in json.loads((ROOT/'data/profiles.json').read_text(encoding='utf-8'))}
    audit={r['id']:r for r in json.loads(args.audit.read_text(encoding='utf-8'))} if args.audit else {}
    for row in report['results']:
        if row['job_id'] in audit:
            measured=audit[row['job_id']]
            row.update(cer=measured['cer'],predicted=measured['predicted'])
        if row.get('cer',0)>.25:
            row['warning']='ASR พบคำต่างจากบทมาก ควรตรวจฟังหรือเปลี่ยนช่วงอ้างอิงก่อนใช้'
    repair_path=ROOT/'data/clone-repair-audit.json'
    if repair_path.exists():
        report['repair_trials']=json.loads(repair_path.read_text(encoding='utf-8'))
    reels=[]
    for model in MODELS:
        rows=[next((r for r in report['results'] if r['model']==model and r['profile_id']==pid and r['status']=='completed'),None) for pid in MAPPING]
        if any(r is None for r in rows):continue
        tracks=[dict(job_id=r['job_id'],gap_after_ms=650,clean=True) for r in rows]
        name=uuid.uuid5(uuid.NAMESPACE_URL,'kickl-cast:'+':'.join(r['job_id'] for r in rows)).hex+'.wav'
        target=ROOT/'outputs'/name
        if target.exists():
            timeline=json.loads(target.with_suffix('.timeline.json').read_text(encoding='utf-8'))
        else:
            timeline=assemble_jobs(ROOT,tracks,target)
        write_json(ROOT/'data/scenes'/f'cast-{model}.json',dict(tracks=tracks))
        reels.append(dict(model=model,audio='/outputs/'+name,duration=timeline['duration'],
                          order=list(MAPPING),kind='preset_baseline' if model in ('wayu','pythai') else 'clone'))
    report['reels']=reels
    report['asr_method']='Whisper large-v3-turbo, Thai, no transcript prompt' if audit else None
    write_json(report_path,report)
    completed=sum(r['status']=='completed' for r in report['results'])
    lines=['# ผลนำเข้าและทดสอบเสียงตัวละคร 8 คน','',
           'วันที่ 25 พฤศจิกายน 2026 · ประมวลผล local ทั้งหมด · เว้นนางเอกแนวหวานตามคำขอ','',
           f'สร้างเสร็จ {completed}/40 งาน: โคลน 3 โมเดล × 8 คน และ baseline เสียงสำเร็จรูป 2 โมเดล × 8 คน',
           'ทุกรายการเป็นบทสั้นเดียวกัน ไม่ใช่การประเมินนิยายทั้งตอนหรือทุกอารมณ์',
           '','## ไฟล์ที่จับคู่','',
           '| ตัวละคร | ต้นฉบับ | Reference WAV | ช่วงต้นฉบับ (วินาที) |','|---|---|---|---|']
    for pid,filename in MAPPING.items():
        p=profiles[pid];m=p['reference_metadata']
        lines.append(f"| {p['name']} | {filename} | {p['reference']} | {m['start']:.2f}–{m['end']:.2f} |")
    lines+=['','## ตัวอย่างที่สร้างจริง','',f"บท: {report['text']}",'',
            '| ตัวละคร | Wayu (สำเร็จรูป) | MakHam (สำเร็จรูป) | F5 (โคลน) | Thonburian (โคลน) | VoxCPM2 (โคลน) |',
            '|---|---|---|---|---|---|']
    for pid in MAPPING:
        cells=[]
        for model in ('wayu','pythai','f5','thonburian','voxcpm'):
            row=next((r for r in report['results'] if r['profile_id']==pid and r['model']==model),None)
            if not row:cells.append('ยังไม่ทดสอบ');continue
            if row['status']!='completed':cells.append('ไม่สำเร็จ');continue
            label=f"CER {row['cer']*100:.1f}%" if 'cer' in row else 'สร้างสำเร็จ'
            cells.append(f"[{label}](http://127.0.0.1:7860{row['audio']})")
        lines.append('| '+profiles[pid]['name']+' | '+' | '.join(cells)+' |')
    lines+=['','CER = ความคลาดเคลื่อนตัวอักษรจาก ASR เทียบกับบทใหม่ ไม่นับช่องว่างและเครื่องหมายวรรคตอน',
            'ค่าศูนย์หมายถึง ASR ถอดตรงในบทนี้เท่านั้น ไม่ได้แปลว่าเสียงเหมือนต้นแบบหรือไม่มีข้อบกพร่อง',
            'ยังไม่ได้ฟังประเมินด้วยหู / MOS / speaker similarity และ transcript อ้างอิงทั้ง 8 ยังเป็น ASR draft ให้ผู้ใช้ตรวจในเว็บ',
            '','## ไฟล์ต่อเรียงครบ 8 คน','',
            'ลำดับ: พระเอก → นางเอก → เด็กชาย → เด็กหญิง → ชายกลางคน → หญิงกลางคน → ชายสูงวัย → หญิงสูงวัย',
            'ใช้บทสั้นเดียวกันซ้ำคนละเสียงเพื่อเทียบ ไม่ใช่บทนิยายที่แต่งใหม่ เว้น 650 ms ระหว่างคน']
    for reel in reels:
        lines.append(f"- [{MODELS[reel['model']]['name']} · {reel['duration']:.2f} วินาที](http://127.0.0.1:7860{reel['audio']})")
    lines+=['','ทุก reel มี `.timeline.json` ใน outputs ระบุผู้พูดและตำแหน่งเวลา และไฟล์ลำดับใน `data/scenes/cast-<model>.json`',
            'วิธีสร้างบทใหม่ที่แต่ละคนพูดต่างกัน: ดู `data/scene-template.json` และ `scripts/render_dialogue.py` ใน [CLONING_GUIDE.md](CLONING_GUIDE.md)',
            '','สำรองโปรไฟล์ก่อนนำเข้าไว้ใน `data/backups/` สำเนาต้นฉบับใน `data/voice_sources/` และรายละเอียดการตัดใน `data/clone-import.json`']
    if report.get('repair_trials'):
        lines+=['','## กรณีที่ยังไม่ผ่านการตรวจคำอ่าน','',
                'Thonburian หญิงสูงวัยดึงคำท้าย reference มาปนในบทใหม่ (seed 42: CER 72.2%) ลอง seed เพิ่มสองค่าแล้วยังมีปัญหา จึงไม่เปลี่ยนค่าเริ่มต้นเป็นสูตรที่อ้างว่าดีที่สุดและไม่ซ่อนผลเดิม',
                'สำหรับเสียงหญิงสูงวัยในบทสั้นนี้ F5 และ VoxCPM2 ได้ ASR ตรงบทกว่า ให้ฟังความเหมือนเสียงแยกอีกครั้ง หรือตัด reference คนเดิมช่วงใหม่และตรวจ transcript ก่อนลอง Thonburian ซ้ำ','']
        for trial in report['repair_trials']:
            lines.append(f"- Thonburian / grandma / seed {trial['seed']}: CER {trial['cer']*100:.1f}% · [{trial['predicted']}](http://127.0.0.1:7860/outputs/{trial['id']}.wav)")
    (ROOT/'CLONE_IMPORT_REPORT.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('Published',completed,'jobs and',len(reels),'cast reels',flush=True)
