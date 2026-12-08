"""Allowlisted local LoRA checkpoints; clients never supply filesystem paths."""
import hashlib
import json
from local_config import ROOT

ADAPTER_ID='voice-refresh-20261130'


def adapter_info(adapter_id='base',root=ROOT):
    if adapter_id=='base':return dict(id='base',name='โมเดลเดิม',experimental=False)
    if adapter_id!=ADAPTER_ID:raise ValueError('Unknown VoxCPM2 adapter')
    folder=(root/'models/adapters'/ADAPTER_ID).resolve()
    status=json.loads((folder/'run-status.json').read_text(encoding='utf-8'))
    if status.get('status')!='completed' or status.get('preflight'):raise ValueError('Adapter training is not complete')
    checkpoint=(root/status['checkpoint']).resolve()
    if not checkpoint.is_relative_to(folder):raise ValueError('Invalid adapter checkpoint path')
    weights=checkpoint/'lora_weights.safetensors'
    if hashlib.sha256(weights.read_bytes()).hexdigest()!=status['sha256']:raise ValueError('Adapter checksum mismatch')
    config=json.loads((checkpoint/'lora_config.json').read_text(encoding='utf-8'))['lora_config']
    return dict(id=ADAPTER_ID,name='LoRA เสียงใหม่ · ทดลอง',experimental=True,
                checkpoint=str(checkpoint),config=config,sha256=status['sha256'],
                note='ฝึก 7 ตัวละคร · ข้อความ ASR ยังไม่ตรวจด้วยคน · ควรฟังเทียบโมเดลเดิม')


def adapter_catalog():
    result=[adapter_info()]
    try:
        info=adapter_info(ADAPTER_ID)
        result.append({k:v for k,v in info.items() if k not in ('checkpoint','config')})
    except (OSError,ValueError,KeyError):pass
    return result
