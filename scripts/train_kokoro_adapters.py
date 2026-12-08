"""Gradient fine-tuning of the shipped neural decoder + eight learned speaker offsets.

The text/prosody backbone stays frozen. Loss compares time-aligned log-mel
spectra, not waveform phase. This acoustic adaptation does not retrain G2P.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,configure_vendor
configure_vendor()
from scripts.import_clone_voices import write_json
import argparse,json,hashlib,time


def train(engine,steps=198,preflight=False):
    import torch,numpy as np,soundfile as sf,librosa
    from tuning_layers import attach,adapter_state
    from safetensors.torch import save_file
    from torchaudio.transforms import MelSpectrogram
    torch.set_num_threads(4);torch.manual_seed(42)
    data=ROOT/'data/training/voice-refresh-20261201'
    folder=ROOT/'models/adapters'/f'{engine}-20261201'
    if preflight:folder=folder.with_name(folder.name+'-preflight');steps=2
    if (folder/'run-status.json').exists():raise FileExistsError(folder)
    folder.mkdir(parents=True,exist_ok=True)
    rows=json.loads((data/f'{engine}-features/manifest.json').read_text(encoding='utf-8'))
    trainrows=[r for r in rows if r['split']=='train'];valrows=[r for r in rows if r['split']=='val']
    roles=sorted({r['profile_id'] for r in rows})
    status=dict(status='running',model=engine,method='Acoustic decoder AdaIN LoRA + learned role offsets',steps=steps,
                roles=roles,train_samples=len(trainrows),validation_samples=len(valrows),started=time.time(),labels='ASR drafts; not human reviewed')
    write_json(folder/'run-status.json',status)
    try:
        if engine=='wayu':
            from kokoro import KModel
            base=KModel(config=str(ROOT/'models/wayu/config.json'),model=str(ROOT/'models/wayu/model.pth'))
            decoder=base.decoder;del base
        else:
            from scripts.inspect_makham_decoder import recover_decoder
            decoder,graph=recover_decoder()
            del graph
        decoder=decoder.cuda().eval()
        for p in decoder.parameters():p.requires_grad_(False)
        targets=[n for n,m in decoder.named_modules() if isinstance(m,torch.nn.Linear) and n.endswith('.fc')]
        if not targets:raise ValueError('No AdaIN affine targets')
        attach(decoder,targets,4)
        offsets=torch.nn.Parameter(torch.zeros(len(roles),128,device='cuda'))
        params=[p for p in decoder.parameters() if p.requires_grad]+[offsets]
        status['trainable_parameters']=sum(p.numel() for p in params);status['targets']=targets
        transforms=[MelSpectrogram(sample_rate=24000,n_fft=n,hop_length=n//4,n_mels=80,power=1).cuda() for n in (512,1024)]
        cache={}
        def example(row):
            if row['features'] not in cache:
                with np.load(ROOT/row['features']) as f:features=[torch.from_numpy(f[key].astype(np.float32)).cuda() for key in ('asr','f0','noise','style')]
                wav,sr=sf.read(row['audio'],dtype='float32');wav=librosa.resample(wav,orig_sr=sr,target_sr=24000)
                tensor=torch.from_numpy(wav).cuda().unsqueeze(0)
                targets=[t(tensor).clamp_min(1e-5).log().detach() for t in transforms]
                cache[row['features']]=(features,targets)
            return cache[row['features']]
        def loss(row):
            torch.manual_seed(42)
            (asr,f0,noise,style),target=example(row)
            style=style+offsets[roles.index(row['profile_id'])].unsqueeze(0)
            prediction=decoder(asr,f0,noise,style).reshape(1,-1)
            if not torch.isfinite(prediction).all():raise ValueError('Non-finite waveform')
            losses=[]
            for transform,expected in zip(transforms,target):
                mel=transform(prediction).clamp_min(1e-5).log()
                mel=torch.nn.functional.interpolate(mel,size=expected.shape[-1],mode='linear',align_corners=False)
                losses.append(torch.nn.functional.l1_loss(mel,expected))
            return sum(losses)/len(losses)+.01*offsets.square().mean()
        def validation():
            with torch.no_grad():return sum(float(loss(r)) for r in valrows)/len(valrows)
        status['validation_before']=validation();write_json(folder/'run-status.json',status)
        optimizer=torch.optim.AdamW(params,lr=1e-4,weight_decay=.01)
        for step in range(steps):
            optimizer.zero_grad(set_to_none=True);value=loss(trainrows[step%len(trainrows)])
            if not torch.isfinite(value):raise ValueError('Non-finite acoustic loss')
            value.backward();norm=torch.nn.utils.clip_grad_norm_(params,1)
            optimizer.step()
            metrics=dict(step=step+1,loss=float(value.detach()),grad_norm=float(norm),lr=1e-4)
            with (folder/'metrics.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(metrics)+'\n')
            if step%10==0:print(json.dumps(metrics),flush=True)
        status['validation_after']=validation()
        weights=adapter_state(decoder)
        magnitude=sum(float(t.abs().sum()) for n,t in weights.items() if n.endswith('.b'))
        if not magnitude>0 or not all(torch.isfinite(t).all() for t in weights.values()):raise ValueError('Invalid learned weights')
        save_file(weights,str(folder/'adapter.safetensors'))
        save_file({pid:offsets[i].detach().cpu() for i,pid in enumerate(roles)},str(folder/'speaker-offsets.safetensors'))
        write_json(folder/'adapter-config.json',dict(model=engine,targets=targets,rank=4,roles=roles,decoder_only=True))
        status.update(status='completed',learned_update_l1=magnitude,speaker_offset_l1=float(offsets.detach().abs().sum()),
                      checkpoint=str(folder.relative_to(ROOT)),sha256=hashlib.sha256((folder/'adapter.safetensors').read_bytes()).hexdigest())
    except Exception as exc:
        status.update(status='failed',error=f'{type(exc).__name__}: {exc}');raise
    finally:
        status.update(finished=time.time(),peak_cuda_gb=round(torch.cuda.max_memory_allocated()/1024**3,3))
        write_json(folder/'run-status.json',status)
    print(json.dumps(status),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('engine',choices=['wayu','pythai']);p.add_argument('--steps',type=int,default=198);p.add_argument('--preflight',action='store_true')
    a=p.parse_args();train(a.engine,a.steps,a.preflight)
