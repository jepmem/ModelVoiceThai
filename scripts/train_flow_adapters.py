"""Real LoRA gradient updates using each installed F5 family's CFM training loss."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,configure_vendor,model_dir
configure_vendor()
import argparse,json,random,time,hashlib
from scripts.import_clone_voices import write_json


def train(engine,steps=192,preflight=False):
    import torch,numpy as np,soundfile as sf,librosa
    from tuning_layers import attach,adapter_state
    from model_adapters import load_thai_flow_model
    from safetensors.torch import save_file
    torch.set_num_threads(4);torch.manual_seed(42);random.seed(42)
    output=ROOT/'models/adapters'/f'{engine}-20261201'
    if preflight:output=output.with_name(output.name+'-preflight');steps=2
    if (output/'run-status.json').is_file():raise FileExistsError(output)
    output.mkdir(parents=True,exist_ok=True)
    data=ROOT/'data/training/voice-refresh-20261201'
    rows=[json.loads(s) for s in (data/'train.jsonl').read_text(encoding='utf-8').splitlines()]
    validation=[json.loads(s) for s in (data/'val.jsonl').read_text(encoding='utf-8').splitlines()]
    status=dict(status='running',model=engine,method='CFM loss + attention LoRA',steps=steps,
                train_samples=len(rows),validation_samples=len(validation),labels='ASR drafts; not human reviewed',started=time.time())
    write_json(output/'run-status.json',status)
    try:
        ckpt,vocab=('model_1000000.pt','vocab.txt') if engine=='f5' else ('megaF5/mega_f5_last.safetensors','megaF5/mega_vocab.txt')
        wrapper=load_thai_flow_model(model_dir(engine)/ckpt,model_dir(engine)/vocab,ROOT/'models/vocos','cuda','classic' if engine=='f5' else 'v1')
        model=wrapper.ema_model
        for param in model.parameters():param.requires_grad_(False)
        names=[n for n,m in model.named_modules() if isinstance(m,torch.nn.Linear) and n.endswith(('.to_q','.to_k','.to_v'))]
        if not names:raise ValueError('No attention targets found')
        attach(model,names,4)
        model.transformer.checkpoint_activations=True
        for name,p in model.named_parameters():
            if not p.requires_grad:p.data=p.data.to(torch.bfloat16)
        # FFT/mel frontend stays FP32. Input mel features are computed independently.
        model.mel_spec=model.mel_spec.float()
        params=[p for p in model.parameters() if p.requires_grad]
        status['trainable_parameters']=sum(p.numel() for p in params)
        status['targets']=names
        write_json(output/'run-status.json',status)
        optimizer=torch.optim.AdamW(params,lr=5e-5,weight_decay=.01)
        cache={}
        def example(row):
            if row['audio'] not in cache:
                wav,sr=sf.read(row['audio'],dtype='float32');wav=librosa.resample(wav,orig_sr=sr,target_sr=24000)
                wav=wav*.1/max(float(np.sqrt(np.mean(wav**2))),1e-6)
                with torch.no_grad():mel=model.mel_spec(torch.from_numpy(wav).unsqueeze(0).cuda()).transpose(1,2).detach()
                cache[row['audio']]=mel
            return cache[row['audio']]
        def loss(row,seed):
            torch.manual_seed(seed);random.seed(seed)
            with torch.autocast('cuda',dtype=torch.bfloat16):return model(example(row),[row['text']])[0]
        def validate():
            model.eval()
            with torch.no_grad():return sum(float(loss(row,1000+i)) for i,row in enumerate(validation))/len(validation)
        # Zero-initialized B is exactly the pretrained model before any updates.
        baseline=validate();status['validation_before']=baseline
        write_json(output/'run-status.json',status)
        for step in range(steps):
            model.train();optimizer.zero_grad(set_to_none=True)
            value=loss(rows[step%len(rows)],42+step)
            if not torch.isfinite(value):raise ValueError('Non-finite CFM training loss')
            value.backward();norm=torch.nn.utils.clip_grad_norm_(params,1.0)
            optimizer.step()
            record=dict(step=step+1,loss=float(value.detach()),grad_norm=float(norm),lr=optimizer.param_groups[0]['lr'])
            with (output/'metrics.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(record)+'\n')
            if step%10==0:print(json.dumps(record),flush=True)
        after=validate();weights=adapter_state(model)
        if not all(torch.isfinite(t).all() for t in weights.values()):raise ValueError('Non-finite adapter')
        magnitude=sum(float(t.abs().sum()) for n,t in weights.items() if n.endswith('.b'))
        if not magnitude>0:raise ValueError('No learned update')
        save_file(weights,str(output/'adapter.safetensors'))
        write_json(output/'adapter-config.json',dict(model=engine,targets=names,rank=4,base_checkpoint=ckpt,architecture='classic' if engine=='f5' else 'v1'))
        status.update(status='completed',validation_after=after,validation_before=baseline,learned_update_l1=magnitude,
                      checkpoint=str(output.relative_to(ROOT)),sha256=hashlib.sha256((output/'adapter.safetensors').read_bytes()).hexdigest())
    except Exception as exc:
        status.update(status='failed',error=f'{type(exc).__name__}: {exc}');raise
    finally:
        status.update(finished=time.time(),peak_cuda_gb=round(torch.cuda.max_memory_allocated()/1024**3,3))
        write_json(output/'run-status.json',status)
    print(json.dumps(status),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('engine',choices=['f5','thonburian']);p.add_argument('--steps',type=int,default=192);p.add_argument('--preflight',action='store_true')
    a=p.parse_args();train(a.engine,a.steps,a.preflight)
