"""Pin F5 architecture behavior explicitly; matching tensor shapes is not enough."""
F5_CLASSIC = dict(dim=1024,depth=22,heads=16,ff_mult=2,text_dim=512,
                  text_mask_padding=False,conv_layers=4,pe_attn_head=1)
F5_V1 = dict(F5_CLASSIC,text_mask_padding=True,pe_attn_head=None)


def load_thai_flow_model(checkpoint,vocab_file,vocoder_path,device,architecture='classic'):
    from flowtts.load_flowtts import FlowTTS
    from flowtts.infer.utils_infer import load_model
    from f5_tts.model import DiT
    config=F5_CLASSIC if architecture=='classic' else F5_V1
    class LocalFlowTTS(FlowTTS):
        def load_ema_model(self,model_type,checkpoint,vocoder_name,vocab_file,ode_method,use_ema,hf_cache_dir=None):
            self.ema_model=load_model(DiT,config,checkpoint,mel_spec_type=vocoder_name,
                                     vocab_file=vocab_file,ode_method=ode_method,use_ema=use_ema,device=self.device)
    return LocalFlowTTS(model_type='F5',checkpoint=str(checkpoint),vocab_file=str(vocab_file),
                         device=device,language='th',local_path=str(vocoder_path))
