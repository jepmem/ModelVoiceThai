"""Conservative engine-specific recipes. Custom mode preserves saved controls."""
from copy import deepcopy

RECIPES = {
    'f5':dict(cfg=2.0,steps=48,f5_sway=-1.0,f5_architecture='classic'),
    'thonburian':dict(cfg=2.0,steps=48,f5_sway=-1.0,f5_architecture='v1'),
    'wayu':dict(wayu_frontend='tltk'),
    'pythai':dict(pythai_engine='makham'),
    'voxcpm':dict(cfg=2.0,steps=16,voxcpm_retry=True,voxcpm_retry_attempts=2),
}


def resolve_profile(model,profile):
    p=deepcopy(profile)
    p['weight_variant']=p.get('weight_variants',{}).get(model,
        'voxcpm-20261130' if model=='voxcpm' and p.get('voxcpm_adapter','base')!='base' else 'base')
    if model=='voxcpm':p['voxcpm_adapter']='voice-refresh-20261130' if p['weight_variant']=='voxcpm-20261130' else 'base'
    p['speed']=p.get('model_speeds',{}).get(model,p['speed'])
    model_rules=p.get('model_pronunciation',{}).get(model,'').strip()
    if model_rules:
        p['pronunciation']='\n'.join(s for s in (p.get('pronunciation','').strip(),model_rules) if s)
    if model in ('f5','thonburian'):
        p.setdefault('f5_architecture','classic' if model=='f5' else 'v1')
    if model=='pythai':p.setdefault('pythai_engine','makham')
    if model=='voxcpm':p['tempo_method']='ffmpeg-atempo'
    mode=p.get('quality_mode','recommended')
    if mode in ('recommended','studio'):
        p.update(RECIPES[model])
        if model=='voxcpm' and p.get('reference'):
            # Continuation requires a verified transcript. ASR drafts may contain
            # wrong words; reference-only cloning still works without the draft.
            p.update(voxcpm_mode='clone',description='',
                     voxcpm_use_transcript=bool(p.get('voxcpm_use_transcript') and
                                               p.get('reference_reviewed') and p.get('reference_text','').strip()))
        if mode=='studio' and model in ('f5','thonburian','voxcpm'):
            # Keep the model's architecture/sampling/voice wiring, but never
            # silently override the CFG and Steps shown in the studio.
            p.update(p.get('model_settings',{}).get(model,{}))
    from synthesis_modes import apply_mode
    return apply_mode(model,p,profile)
