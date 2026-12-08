"""One model per process, with sentence-level generation and local audio effects."""
import json
import os
import sys
import time
from pathlib import Path
from local_config import ROOT, model_dir, configure_vendor
from speech_tools import SPEECH_DEFAULTS, DELIVERY_PROMPTS, prepare_for_model, apply_effect, apply_tone, change_tempo
os.environ['HF_HUB_OFFLINE']='1'
os.environ['TRANSFORMERS_OFFLINE']='1'
configure_vendor()


def synthesize(request):
    import numpy as np
    import soundfile as sf
    import torch
    torch.set_num_threads(4)
    key=request['model']
    p={**SPEECH_DEFAULTS,**request['profile']}
    text,chunks=(request['text'].strip(),[request['text'].strip()]) if p.get('native_output') else prepare_for_model(request['text'],p,key)
    if not chunks: raise ValueError('ไม่มีข้อความสำหรับสร้างเสียง')
    output=Path(request['output'])
    device=request.get('device','auto')
    device=('cuda' if torch.cuda.is_available() else 'cpu') if device=='auto' else device
    ref=ROOT/'data/references'/p['reference'] if p.get('reference') else None
    start=time.perf_counter()
    seeds=[]
    from model_tuning import tuning_info
    trained=tuning_info(key,p.get('weight_variant','base'),verify=True)
    trained_folder=Path(trained['folder']) if trained['id']=='finetuned-20261201' else None
    if key=='wayu':
        from wayu_tts import ThaiTTS
        frontend={}
        if p.get('wayu_frontend')=='fastthaig2p':
            from pythaitts.pretrained.fastthaig2p.g2p import G2P
            frontend['thai']=G2P().convert
        model=ThaiTTS.from_pretrained(model_dir(key),device=device,**frontend)
        if trained_folder:
            from tuning_layers import load_adapter
            from safetensors.torch import load_file
            from wayu_tts.voices import Voice
            load_adapter(model.model.decoder,trained_folder)
            offsets=load_file(trained_folder/'speaker-offsets.safetensors',device=device)
            if p['id'] not in offsets:raise ValueError('No trained speaker for this role')
            speaker=model.load_voice(p['voice'])
            if not hasattr(model,'_original_styles'):model._original_styles={}
            original=model._original_styles.setdefault(p['voice'],speaker.styles.clone())
            styles=original.clone();styles[:,:,:128]+=offsets[p['id']].reshape(1,1,-1)
            model._loaded[p['voice']]=Voice(p['voice'],styles)
        sr=model.sample_rate
        def render(chunk,seed):
            return model(chunk,voice=p['voice'],speed=p['speed'],seed=seed)
    elif key=='pythai':
        from pythaitts import TTS
        engine=p.get('pythai_engine','makham_paradee')
        speaker='newvoice_male' if p['voice'].startswith('m_') else 'newvoice_female'
        if engine=='makham':
            assets=model_dir(key)/'makham/fastthaig2p_model'
            model=TTS(pretrained='makham',model_path=trained_folder/'model.onnx' if trained_folder else assets/'kokoro_thai.onnx',
                      config_path=assets/'config.json',voicepack_path=trained_folder/'voicepacks'/f"{p['id']}.npy" if trained_folder else assets/f'{speaker}.npy',
                      speaker_idx=speaker,intra_op_threads=4)
        else:
            model=TTS(pretrained='makham_paradee',intra_op_threads=4)
        sr=24000
        def render(chunk,seed):
            return model.tts(chunk,return_type='waveform',speaker_idx=speaker,speed=p['speed'] if engine=='makham' else 1.0)
    elif key in ('f5','thonburian'):
        if not ref or not ref.is_file() or not p.get('reference_text','').strip():
            raise ValueError('โมเดลนี้ต้องมีเสียงอ้างอิงและข้อความตรงตามเสียง')
        from model_adapters import load_thai_flow_model
        ckpt,vocab=('model_1000000.pt','vocab.txt') if key=='f5' else ('megaF5/mega_f5_last.safetensors','megaF5/mega_vocab.txt')
        architecture=p.get('f5_architecture','classic' if key=='f5' else 'v1')
        model=load_thai_flow_model(model_dir(key)/ckpt,model_dir(key)/vocab,ROOT/'models/vocos',device,architecture)
        if trained_folder:
            from tuning_layers import load_adapter
            load_adapter(model.ema_model,trained_folder)
        sr=24000
        def render(chunk,seed):
            wav,_,_=model.infer(ref_file=str(ref),ref_text=p['reference_text'],gen_text=chunk,
                               target_rms=p['f5_target_rms'],cross_fade_duration=p['f5_crossfade'],
                               nfe_step=p['steps'],cfg_strength=p['cfg'],sway_sampling_coef=p['f5_sway'],
                               speed=p['speed'],seed=seed)
            return wav
    elif key=='voxcpm':
        from voxcpm import VoxCPM
        from voice_adapters import adapter_info
        adapter=adapter_info(p.get('voxcpm_adapter','base'))
        adapter_kwargs={}
        if trained_folder:
            from voxcpm.model.voxcpm2 import LoRAConfig
            cfg=json.loads((trained_folder/'lora_config.json').read_text(encoding='utf-8'))['lora_config']
            adapter_kwargs=dict(lora_config=LoRAConfig(**cfg),lora_weights_path=str(trained_folder))
        if adapter['id']!='base':
            from voxcpm.model.voxcpm2 import LoRAConfig
            adapter_kwargs=dict(lora_config=LoRAConfig(**adapter['config']),lora_weights_path=adapter['checkpoint'])
        model=VoxCPM.from_pretrained(str(model_dir(key)),load_denoiser=False,optimize=False,
                                    device=device,local_files_only=True,**adapter_kwargs)
        sr=model.tts_model.sample_rate
        description=', '.join(s for s in [p['description'].strip(),DELIVERY_PROMPTS[p['delivery']]] if s)
        def render(chunk,seed):
            kwargs=dict(text=f'({description}){chunk}' if description else chunk,cfg_value=p['cfg'],
                        inference_timesteps=p['steps'],seed=seed,retry_badcase=p['voxcpm_retry'],
                        retry_badcase_max_times=p['voxcpm_retry_attempts'])
            if p.get('voxcpm_mode','design')=='clone':
                if not ref or not ref.is_file(): raise ValueError('โหมดโคลนเสียงต้องมีไฟล์อ้างอิง')
                kwargs['reference_wav_path']=str(ref)
                if p['voxcpm_use_transcript']:
                    if not p.get('reference_text','').strip(): raise ValueError('กรุณากรอกข้อความเสียงอ้างอิง')
                    kwargs.update(prompt_wav_path=str(ref),prompt_text=p['reference_text'])
            result=model.generate(**kwargs)
            seeds.append(getattr(model.tts_model,'last_successful_seed',seed))
            return result
    else:
        raise ValueError('Unknown model')
    clips=[];raw_clips=[]
    post_tempo=key=='voxcpm' or (key=='pythai' and p.get('pythai_engine')!='makham')
    for index,chunk in enumerate(chunks):
        print(f'Generating chunk {index+1}/{len(chunks)}: {len(chunk)} characters',flush=True)
        wav=np.asarray(render(chunk,p['seed']),dtype=np.float32)
        if wav.ndim>1: wav=wav.mean(axis=-1)
        if not len(wav) or not np.isfinite(wav).all(): raise ValueError('โมเดลคืนเสียงว่างหรือข้อมูลไม่ถูกต้อง')
        raw_clips.append(wav.copy())
        if p['pitch'] and not p.get('voice_conversion'):
            import librosa
            wav=librosa.effects.pitch_shift(wav,sr=sr,n_steps=p['pitch'])
        if post_tempo and p['speed']!=1:
            wav=change_tempo(wav,sr,p['speed'])
        clips.append(wav)
        if index<len(chunks)-1:
            pause=np.zeros(int(sr*p['pause_ms']/1000),dtype=np.float32)
            clips.append(pause);raw_clips.append(pause.copy())
    raw=np.concatenate(raw_clips)
    raw_peak=float(np.max(np.abs(raw)))
    raw_path=output.with_suffix('.raw.wav')
    sf.write(raw_path,raw if p.get('native_output') else raw*min(1,.99/max(raw_peak,1e-9)),sr,subtype='PCM_16')
    native_sr=sr
    clean=output.with_suffix('.clean.wav')
    if p.get('native_output'):
        sf.write(clean,raw,sr,subtype='PCM_16');sf.write(output,raw,sr,subtype='PCM_16')
        return dict(duration=round(len(raw)/sr,3),clean_duration=round(len(raw)/sr,3),sample_rate=sr,
            elapsed=round(time.perf_counter()-start,2),device='cpu' if key=='pythai' else device,
            clean_audio=f'/outputs/{clean.name}',chunk_count=len(chunks),spoken_text=text,chunks=chunks,
            actual_seeds=seeds,raw_audio=f'/outputs/{raw_path.name}',raw_duration=round(len(raw)/sr,3),
            tempo_method='model-native',processing_bypassed=True,synthesis_mode='original')
    if p.get('voice_conversion'):
        if not ref or not ref.is_file():raise ValueError('Voice conversion requires a reference recording')
        from voice_conversion import convert_voice
        wav,sr=convert_voice(raw_path,ref,output.with_suffix('.converted.wav'),device='cpu')
        if p['pitch']:
            import librosa
            wav=librosa.effects.pitch_shift(wav,sr=sr,n_steps=p['pitch'])
    else:wav=np.concatenate(clips)
    wav=apply_tone(wav,sr,p['brightness'],p['warmth'])
    wav*=10**(p['gain']/20)
    peak=float(np.max(np.abs(wav)))
    if peak>.99: wav*=.99/peak
    sf.write(clean,wav,sr,subtype='PCM_16')
    clean_duration=len(wav)/sr
    wav=apply_effect(wav,sr,p['effect'],p['effect_strength'])
    sf.write(output,wav,sr,subtype='PCM_16')
    return dict(duration=round(len(wav)/sr,3),clean_duration=round(clean_duration,3),sample_rate=sr,
                elapsed=round(time.perf_counter()-start,2),device='cpu' if key=='pythai' else device,
                clean_audio=f'/outputs/{clean.name}',chunk_count=len(chunks),spoken_text=text,
                chunks=chunks,actual_seeds=seeds,raw_audio=f'/outputs/{raw_path.name}',
                raw_duration=round(len(raw)/native_sr,3),tempo_method='ffmpeg-atempo' if post_tempo else 'model-native',
                native_sample_rate=native_sr,voice_conversion='OpenVoice V2' if p.get('voice_conversion') else None,
                synthesis_mode=p.get('synthesis_mode'))


if __name__=='__main__':
    req=json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    result=synthesize(req)
    Path(req['output']).with_suffix('.metrics.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False),flush=True)
