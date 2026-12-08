"""Allowlisted local ASR backends; transcription never receives the reference text."""
from local_config import ROOT

ASR_MODELS={
    'turbo':dict(label='Whisper Turbo · เดิม',model='openai/whisper-large-v3-turbo',
      checkpoint='models/asr/large-v3-turbo.pt',report='wer_report.json',engine='openai-whisper'),
    'thai-large-v3':dict(label='Whisper Thai Large-v3 · Biodatlab',model='biodatlab/whisper-th-large-v3-combined',
      checkpoint='models/asr/whisper-th-large-v3-combined',report='wer_report_thai_large_v3.json',engine='transformers'),
}

def asr_ready(asr):
    cfg=ASR_MODELS[asr];path=ROOT/cfg['checkpoint']
    return path.is_file() if asr=='turbo' else all((path/f).is_file() for f in ('model.safetensors','config.json','tokenizer_config.json','preprocessor_config.json'))

def preferred_asr():return 'thai-large-v3' if asr_ready('thai-large-v3') else 'turbo'

class LocalASR:
    def __init__(self,asr=None,device=None):
        import torch
        self.asr=asr or preferred_asr()
        if self.asr not in ASR_MODELS:raise ValueError('Unknown ASR model')
        self.config=ASR_MODELS[self.asr]
        if not asr_ready(self.asr):raise ValueError('ยังไม่พบโมเดล ASR นี้ในเครื่อง')
        self.device=device or ('cuda' if torch.cuda.is_available() else 'cpu')
        torch.set_num_threads(4)
        checkpoint=ROOT/self.config['checkpoint']
        if self.asr=='turbo':
            import whisper
            self.model=whisper.load_model(str(checkpoint),device=self.device)
        else:
            from transformers import WhisperProcessor,WhisperForConditionalGeneration
            self.dtype=torch.float16 if self.device=='cuda' else torch.float32
            self.processor=WhisperProcessor.from_pretrained(str(checkpoint),local_files_only=True)
            self.model=WhisperForConditionalGeneration.from_pretrained(str(checkpoint),local_files_only=True,
              dtype=self.dtype).to(self.device).eval()
            self.model.generation_config.forced_decoder_ids=None

    def transcribe(self,audio):
        """audio: mono float samples at 16 kHz. No script/prompt argument exists."""
        if self.asr=='turbo':
            return self.model.transcribe(audio,language='th',task='transcribe',temperature=0,
              condition_on_previous_text=False,initial_prompt=None,verbose=None,beam_size=5,
              fp16=self.device=='cuda')['text'].strip()
        import torch
        long_form=len(audio)>30*16000
        inputs=self.processor(audio,sampling_rate=16000,return_tensors='pt',return_attention_mask=True,
          truncation=not long_form,padding='longest' if long_form else 'max_length')
        options=dict(language='th',task='transcribe',num_beams=5,do_sample=False,return_timestamps=long_form)
        if long_form:options['condition_on_prev_tokens']=False
        else:options['max_new_tokens']=192
        with torch.inference_mode():
            tokens=self.model.generate(input_features=inputs.input_features.to(self.device,dtype=self.dtype),
              attention_mask=inputs.attention_mask.to(self.device),**options)
        return self.processor.batch_decode(tokens,skip_special_tokens=True)[0].strip()
