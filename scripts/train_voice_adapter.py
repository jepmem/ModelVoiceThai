"""Experimental, local DiT-only VoxCPM2 LoRA for the 12 GB workstation.

Keeps the base checkpoint unchanged. Draft ASR labels require an explicit flag.
Frozen LM weights use BF16; trainable LoRA and the AudioVAE retain FP32.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT, configure_vendor
import argparse
import hashlib
import json
import os
import runpy
import time


def train(preflight=False,steps=None,allow_asr_draft=False,experiment=None,dataset_name='voice-refresh-20261130'):
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    configure_vendor()
    import torch
    import yaml
    from voxcpm.model.voxcpm2 import VoxCPM2Model
    from voxcpm.training.tracker import TrainingTracker
    torch.set_num_threads(4)
    if not torch.cuda.is_available():raise ValueError('This training preset requires CUDA')
    dataset=(ROOT/'data/training'/dataset_name).resolve()
    if dataset.parent!=(ROOT/'data/training').resolve():raise ValueError('Invalid dataset name')
    ready=json.loads((dataset/'readiness.json').read_text(encoding='utf-8'))
    if ready['human_reviewed_samples']==0 and not allow_asr_draft:
        raise ValueError('Transcripts are ASR drafts; review them or explicitly use --allow-asr-draft for an experiment')
    name=(experiment or 'voice-refresh-20261130')+('-preflight' if preflight else '')
    if Path(name).name!=name:raise ValueError('Invalid experiment name')
    target=(ROOT/'models/adapters'/name).resolve()
    if not target.is_relative_to((ROOT/'models/adapters').resolve()):raise ValueError('Invalid checkpoint directory')
    if (target/'latest').exists() and not (target/'latest').resolve().is_relative_to(target):
        raise ValueError('Checkpoint latest must stay inside the experiment directory')
    target.mkdir(parents=True,exist_ok=True)
    if (target/'run-status.json').exists():
        old_status=json.loads((target/'run-status.json').read_text(encoding='utf-8'))
        if old_status.get('status')=='completed':raise FileExistsError('Completed experiment exists; use a new experiment name before retraining')
    total_steps=2 if preflight else (steps or ready['train_samples'])
    config=dict(pretrained_path=str(ROOT/'models/voxcpm'),train_manifest=str(dataset/'train.jsonl'),
                val_manifest=str(dataset/'val.jsonl'),sample_rate=16000,out_sample_rate=48000,
                batch_size=1,grad_accum_steps=1,num_workers=0,preprocessing_num_workers=1,
                num_iters=total_steps,max_steps=total_steps,max_batch_tokens=512,
                learning_rate=5e-5,weight_decay=.01,warmup_steps=min(10,max(1,total_steps//5)),max_grad_norm=1.0,
                log_interval=1 if preflight else 5,valid_interval=max(1,total_steps//2),
                save_interval=max(1,total_steps//2),save_path=str(target),tensorboard=str(target/'logs'),
                lora=dict(enable_lm=False,enable_dit=True,enable_proj=False,r=8,alpha=8,dropout=0.0))
    (target/'run-config.yaml').write_text(yaml.safe_dump(config,allow_unicode=True),encoding='utf-8')
    status=dict(status='running',started=time.time(),preflight=preflight,steps=total_steps,
                precision='frozen LM BF16 / LoRA FP32 / VAE FP32',train_samples=ready['train_samples'],
                validation_samples=ready['val_samples'],labels='ASR drafts, not human-reviewed')
    def save_status():
        (target/'run-status.json').write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf-8')
    save_status()
    original_load=VoxCPM2Model.from_local.__func__
    def low_memory_load(cls,*args,**kwargs):
        model=original_load(cls,*args,**kwargs)
        if kwargs.get('training'):
            for pname,param in model.named_parameters():
                if not param.requires_grad and not pname.startswith('audio_vae.'):
                    param.data=param.data.to(torch.bfloat16)
            status['trainable_parameters']=sum(p.numel() for p in model.parameters() if p.requires_grad)
            save_status()
        return model
    VoxCPM2Model.from_local=classmethod(low_memory_load)
    original_log=TrainingTracker.log_metrics
    def log_metrics(self,metrics,split='train',**kwargs):
        record=dict(step=self.step,split=split,metrics={k:float(v) for k,v in metrics.items()})
        with (target/'metrics.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(record)+'\n')
        return original_log(self,metrics,split=split,**kwargs)
    TrainingTracker.log_metrics=log_metrics
    native=runpy.run_path(str(ROOT/'vendor/VoxCPM/scripts/train_voxcpm_finetune.py'),run_name='_kickl_native_train')
    # Validation loss is retained. Audio is evaluated after training in separate
    # inference processes, so validation does not compete with training VRAM.
    native['validate'].__globals__['generate_sample_audio']=lambda *args,**kwargs:None
    try:
        native['train'](**config)
        checkpoint=target/f'step_{total_steps:07d}'/'lora_weights.safetensors'
        if not checkpoint.is_file():raise RuntimeError('Training did not produce a LoRA checkpoint')
        from safetensors.torch import load_file
        weights=load_file(checkpoint,device='cpu')
        if not all(torch.isfinite(v).all() for v in weights.values()):raise ValueError('Non-finite LoRA weights')
        magnitude=sum(float(v.abs().sum()) for k,v in weights.items() if 'lora_B' in k)
        if not magnitude>0:raise ValueError('Adapter weights did not learn an update')
        status.update(status='completed',checkpoint=str(checkpoint.parent.relative_to(ROOT)),
                      sha256=hashlib.sha256(checkpoint.read_bytes()).hexdigest(),lora_B_l1=magnitude)
    except Exception as exc:
        status.update(status='failed',error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        status.update(finished=time.time(),peak_cuda_gb=round(torch.cuda.max_memory_allocated()/1024**3,3))
        save_status()
    print(json.dumps(status,ensure_ascii=False),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--preflight',action='store_true')
    parser.add_argument('--steps',type=int);parser.add_argument('--allow-asr-draft',action='store_true')
    parser.add_argument('--experiment');parser.add_argument('--dataset',default='voice-refresh-20261130')
    args=parser.parse_args();train(args.preflight,args.steps,args.allow_asr_draft,args.experiment,args.dataset)
