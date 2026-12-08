"""Verify trained decoder tensors, ONNX merge, role offsets and paired outputs."""
import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,configure_vendor
configure_vendor()
from scripts.import_clone_voices import write_json

def run():
    import numpy as np,soundfile as sf,torch,onnx
    from onnx import numpy_helper
    from safetensors.numpy import load_file
    from kokoro import KModel
    from tuning_layers import load_adapter,LinearAdapter
    from model_tuning import tuning_info,VARIANT
    torch.set_num_threads(4)
    manifest=json.loads((ROOT/'output_render/manifest.json').read_text('utf-8'))
    report=dict(method='Independent tensor/ONNX/runtime-loader and existing lossless waveform audit; no retraining',
      human_listening_review=False,models={})
    for engine in ('wayu','pythai'):
        info=tuning_info(engine,VARIANT,verify=True);folder=Path(info['folder'])
        status=json.loads((folder/'run-status.json').read_text('utf-8'))
        cfg=json.loads((folder/'adapter-config.json').read_text('utf-8'))
        metrics=[json.loads(s) for s in (folder/'metrics.jsonl').read_text('utf-8').splitlines()]
        weights=load_file(folder/'adapter.safetensors');offsets=load_file(folder/'speaker-offsets.safetensors')
        assert len(metrics)==198 and [r['step'] for r in metrics]==list(range(1,199))
        assert all(r['grad_norm']>0 and np.isfinite(r['loss']) for r in metrics)
        assert set(offsets)==set(cfg['roles']) and all(np.isfinite(v).all() and np.linalg.norm(v)>0 for v in offsets.values())
        changes=[]
        if engine=='wayu':
            model=KModel(config=str(ROOT/'models/wayu/config.json'),model=str(ROOT/'models/wayu/model.pth')).eval()
            load_adapter(model.decoder,folder)
            for name in cfg['targets']:
                layer=model.decoder.get_submodule(name);assert isinstance(layer,LinearAdapter)
                assert np.array_equal(layer.a.detach().numpy(),weights[name+'.a'])
                assert np.array_equal(layer.b.detach().numpy(),weights[name+'.b'])
                delta=weights[name+'.b']@weights[name+'.a'];base=layer.base.weight.detach().numpy()
                changes.append(dict(layer=name,delta_norm=float(np.linalg.norm(delta)),relative_norm=float(np.linalg.norm(delta)/np.linalg.norm(base))))
            del model
            runtime='All 58 trained LinearAdapter layers loaded on CPU and exactly matched saved A/B tensors'
        else:
            original=onnx.load(str(ROOT/'models/pythai/makham/fastthaig2p_model/kokoro_thai.onnx'))
            base={t.name:numpy_helper.to_array(t).copy() for t in original.graph.initializer};del original
            trained=onnx.load(str(folder/'model.onnx'));target={t.name:numpy_helper.to_array(t) for t in trained.graph.initializer}
            for name in cfg['targets']:
                key='kmodel.decoder.'+name+'.weight';delta=weights[name+'.b']@weights[name+'.a']
                assert np.array_equal(target[key],(base[key]+delta).astype(np.float32))
                assert not np.array_equal(target[key],base[key])
                changes.append(dict(layer=name,delta_norm=float(np.linalg.norm(delta)),relative_norm=float(np.linalg.norm(delta)/np.linalg.norm(base[key]))))
            for role in cfg['roles']:
                p=next(r for r in manifest['files'] if r['model']==engine and r['mode']=='lora' and r['profile_id']==role)
                job=json.loads((ROOT/'data/jobs'/f"{p['job_id']}.json").read_text('utf-8'))
                sex='male' if job['profile']['voice'].startswith('m_') else 'female'
                pack=np.load(folder/f'voicepacks/{role}.npy');stock=np.load(ROOT/f'models/pythai/makham/fastthaig2p_model/newvoice_{sex}.npy')
                expected=stock.copy();expected[:,:,:128]+=offsets[role].reshape(1,1,-1)
                assert np.array_equal(pack,expected)
            del base,target,trained
            runtime='All 58 ONNX decoder weight updates exactly matched W+B@A; all 8 exported voicepacks matched stock+trained offset'
        pairs=[]
        for role in cfg['roles']:
            rows={mode:next(r for r in manifest['files'] if r['model']==engine and r['mode']==mode and r['profile_id']==role) for mode in ('original','lora')}
            waves=[]
            for mode,row in rows.items():
                path=ROOT/'outputs'/f"{row['job_id']}.wav";assert hashlib.sha256(path.read_bytes()).hexdigest()==row['wav_sha256']
                job=json.loads((ROOT/'data/jobs'/f"{row['job_id']}.json").read_text('utf-8'))
                if mode=='lora':assert job['profile']['weight_sha256']==info['sha256'] and job['profile']['weight_variant']==VARIANT
                a,sr=sf.read(path,dtype='float32');waves.append((a,sr))
            (a,sr),(b,sr2)=waves;assert sr==sr2
            n=min(len(a),len(b));aa=a[:n].astype(float);bb=b[:n].astype(float)
            scale=np.dot(aa,bb)/max(np.dot(aa,aa),1e-12);noise=bb-scale*aa
            pairs.append(dict(profile_id=role,original_samples=len(a),lora_samples=len(b),
              original_wav_sha256=rows['original']['wav_sha256'],lora_wav_sha256=rows['lora']['wav_sha256'],
              identical=np.array_equal(a,b),rms_normalized_correlation=float(np.corrcoef(aa,bb)[0,1]),
              scale_aligned_residual_snr_db=float(10*np.log10(max(np.dot(bb,bb),1e-12)/max(np.dot(noise,noise),1e-12)))))
        report['models'][engine]=dict(steps=len(metrics),train_samples=status['train_samples'],validation_samples=status['validation_samples'],
          trainable_parameters=status['trainable_parameters'],rank=cfg['rank'],adapted_layers=len(changes),
          validation_before=status['validation_before'],validation_after=status['validation_after'],
          validation_loss_drop_percent=round(100*(1-status['validation_after']/status['validation_before']),2),
          adapter_sha256=info['sha256'],runtime_verification=runtime,
          median_relative_weight_change_percent=100*float(np.median([r['relative_norm'] for r in changes])),
          layers=changes,speaker_offsets={k:dict(l2_norm=float(np.linalg.norm(v)),mean_abs=float(np.mean(np.abs(v)))) for k,v in offsets.items()},
          paired_audio=pairs,scope='Decoder AdaIN layers and role offsets only; G2P, duration/prosody, F0 prediction and text backbone frozen')
    write_json(ROOT/'output_render/training_verification.json',report)
    print(json.dumps({k:{f:v[f] for f in ('steps','train_samples','adapted_layers','median_relative_weight_change_percent','validation_loss_drop_percent','runtime_verification','paired_audio')} for k,v in report['models'].items()},ensure_ascii=False))

if __name__=='__main__':run()
