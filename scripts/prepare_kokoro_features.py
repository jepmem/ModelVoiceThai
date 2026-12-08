"""Cache the frozen backbone's actual decoder inputs for acoustic adaptation."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local_config import ROOT,configure_vendor
configure_vendor()
from scripts.import_clone_voices import write_json
import json


class CapturedDecoder(Exception):pass


def prepare(engine):
    import numpy as np,torch,onnxruntime as ort
    data=ROOT/'data/training/voice-refresh-20261201'
    out=data/f'{engine}-features';out.mkdir(exist_ok=True)
    review=json.loads((data/'review.json').read_text(encoding='utf-8'))
    roles={r['audio']:r['profile_id'] for r in review}
    profiles={p['id']:p for p in json.loads((ROOT/'data/profiles.json').read_text(encoding='utf-8'))}
    torch.set_num_threads(4)
    captured=[]
    if engine=='wayu':
        from wayu_tts import ThaiTTS
        tts=ThaiTTS.from_pretrained(ROOT/'models/wayu',device='cpu')
        def hook(module,args):
            captured[:]=[x.detach().cpu().numpy() for x in args]
            raise CapturedDecoder()
        tts.model.decoder.register_forward_pre_hook(hook)
    else:
        import onnx
        from pythaitts.pretrained.fastthaig2p.g2p import G2P
        from pythaitts.pretrained.fastthaig2p.kokoro import ipa_to_kokoro
        base=ROOT/'models/pythai/makham/fastthaig2p_model'
        graph=onnx.load(str(base/'kokoro_thai.onnx'))
        names=['/MatMul_1_output_0','/If_output_0','/If_1_output_0','/Slice_2_output_0']
        graph.graph.ClearField('output')
        graph.graph.output.extend([onnx.helper.make_tensor_value_info(n,onnx.TensorProto.FLOAT,None) for n in names])
        options=ort.SessionOptions();options.intra_op_num_threads=4;options.inter_op_num_threads=1
        session=ort.InferenceSession(graph.SerializeToString(),sess_options=options,providers=['CPUExecutionProvider'])
        del graph
        config=json.loads((base/'config.json').read_text(encoding='utf-8'));vocab=config['vocab']
        g2p=G2P();voices={sex:np.load(base/f'newvoice_{sex}.npy') for sex in ('male','female')}
    summary=[]
    for split in ('train','val'):
        rows=[json.loads(s) for s in (data/f'{split}.jsonl').read_text(encoding='utf-8').splitlines()]
        for i,row in enumerate(rows):
            pid=roles[row['audio']];path=out/f'{split}-{i}.npz'
            if not path.exists():
                if engine=='wayu':
                    phonemes=tts.phonemize(row['text'])
                    if len(phonemes)!=1:
                        print('SKIP context',engine,split,i,flush=True);continue
                    style=tts.load_voice(profiles[pid]['voice']).style(tts.g2p.count_tokens(phonemes[0]))
                    try:tts.model(phonemes[0],style,speed=tts.config.voice_speed(profiles[pid]['voice']))
                    except CapturedDecoder:pass
                    arrays=captured
                else:
                    phones=ipa_to_kokoro(g2p.convert(row['text']))
                    ids=[vocab[c] for c in phones if c in vocab]
                    if len(ids)+2>512:
                        print('SKIP context',engine,split,i,flush=True);continue
                    sex='male' if profiles[pid]['voice'].startswith('m_') else 'female'
                    style=voices[sex][min(len(phones)-1,len(voices[sex])-1)]
                    arrays=session.run(None,dict(input_ids=np.array([[0,*ids,0]],dtype=np.int64),ref_s=style.astype(np.float32),speed=np.ones(1,dtype=np.float32)))
                np.savez_compressed(path,asr=arrays[0].astype(np.float16),f0=arrays[1].astype(np.float16),
                                    noise=arrays[2].astype(np.float16),style=arrays[3].astype(np.float32))
            summary.append(dict(split=split,profile_id=pid,features=str(path.relative_to(ROOT)),**row))
            if i%30==0:print(engine,split,i,flush=True)
    write_json(out/'manifest.json',summary)
    print('FEATURES READY',engine,len(summary),flush=True)


if __name__=='__main__':prepare(sys.argv[1])
