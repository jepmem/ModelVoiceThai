"""Allowlisted model-specific trained weights and presentation evidence."""
import json,time,hashlib
from pathlib import Path
from local_config import ROOT,MODELS
from voice_adapters import adapter_info,ADAPTER_ID

VARIANT='finetuned-20261201'


def tuning_info(engine,variant='base',verify=False):
    if engine not in MODELS:raise ValueError('Unknown model')
    if variant=='base':return dict(id='base',name='โมเดลเดิม',experimental=False)
    if variant=='voxcpm-20261130' and engine=='voxcpm':
        old=adapter_info(ADAPTER_ID)
        return dict(old,id=variant,name='LoRA · ชุด 30 พ.ย. (ทดลอง)',folder=old['checkpoint'])
    if variant!=VARIANT:raise ValueError('Unknown trained-weight variant')
    folder=ROOT/'models/adapters'/f'{engine}-20261201'
    status=json.loads((folder/'run-status.json').read_text(encoding='utf-8'))
    if status.get('status')!='completed':raise ValueError('Training is not complete')
    if engine=='voxcpm':
        checkpoint=(ROOT/status['checkpoint']).resolve();weight=checkpoint/'lora_weights.safetensors'
        if not checkpoint.is_relative_to(folder.resolve()):raise ValueError('Invalid checkpoint')
    else:checkpoint=folder;weight=folder/'adapter.safetensors'
    if not weight.is_file():raise ValueError('Trained weights missing')
    if engine=='pythai' and (not (folder/'model.onnx').is_file() or not status.get('onnx_sha256')):raise ValueError('ONNX export not ready')
    if verify and hashlib.sha256(weight.read_bytes()).hexdigest()!=status['sha256']:raise ValueError('Trained-weight checksum mismatch')
    if verify:
        for relative,digest in status.get('artifacts_sha256',{}).items():
            path=(folder/relative).resolve()
            if not path.is_relative_to(folder.resolve()):raise ValueError('Invalid trained artifact path')
            with path.open('rb') as stream:actual=hashlib.file_digest(stream,'sha256').hexdigest()
            if actual!=digest:raise ValueError('Trained artifact checksum mismatch')
    return dict(id=VARIANT,name='ฝึกเพิ่ม · 8 ตัวละคร (ทดลอง)',experimental=True,folder=str(checkpoint),
                sha256=status['sha256'],note='ฝึกจากเสียง 8 ตัวละคร · ข้อความ ASR ยังไม่ตรวจโดยคน · ควรฟังเทียบโมเดลเดิม')


def tuning_catalog():
    result={}
    for engine in MODELS:
        values=[tuning_info(engine)]
        for variant in ([VARIANT,'voxcpm-20261130'] if engine=='voxcpm' else [VARIANT]):
            try:values.append({k:v for k,v in tuning_info(engine,variant).items() if k not in ('folder','checkpoint','config')})
            except (OSError,ValueError,KeyError):pass
        result[engine]=values
    return result


def training_report():
    rows=[]
    for engine,model in MODELS.items():
        path=ROOT/'models/adapters'/f'{engine}-20261201/run-status.json'
        status=json.loads(path.read_text(encoding='utf-8')) if path.is_file() else dict(status='not_started')
        metrics=path.with_name('metrics.jsonl')
        curve=[]
        if metrics.exists():
            for line in metrics.read_text(encoding='utf-8').splitlines():
                try:
                    row=json.loads(line);values=row.get('metrics',{})
                    value=row.get('loss',values.get('loss/total',sum(values[k] for k in ('loss/diff','loss/stop') if k in values)))
                    curve.append(dict(step=row['step'],loss=value,split=row.get('split','train')))
                except (ValueError,KeyError):pass
        status['loss_curve']=curve
        if engine=='voxcpm':
            vals=[r for r in curve if r['split']=='val']
            status['native_validation']=vals
        rows.append(dict(id=engine,name=model['name'],**status))
    data=ROOT/'data/training/voice-refresh-20261201/readiness.json'
    evaluation=ROOT/'data/training/evaluation-20261201.json'
    return dict(models=rows,dataset=json.loads(data.read_text(encoding='utf-8')) if data.exists() else {},
                evaluation=json.loads(evaluation.read_text(encoding='utf-8')) if evaluation.exists() else {},
                human_listening_review=False)
