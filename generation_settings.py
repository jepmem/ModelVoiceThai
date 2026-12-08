"""Record only the controls consumed by the selected speech engine."""
from speech_tools import DELIVERY_PROMPTS

def settings_for(model, profile, *, legacy=False):
    p = profile
    post = dict(pitch=p['pitch'], gain=p['gain'])
    for key in ('brightness','warmth'):
        if key in p:post[key]=p[key]
    if model=='voxcpm' or (model=='pythai' and p.get('pythai_engine','makham_paradee')!='makham'):
        post['speed'] = p['speed']
        if 'tempo_method' in p:post['tempo_method']=p['tempo_method']
    settings = {'postprocess': post}
    for key in ('synthesis_mode','native_output','voice_conversion','reference_origin','original_revision'):
        if key in p:settings[key]=p[key]
    if 'weight_variant' in p:settings['weight_variant']=p['weight_variant']
    if 'weight_sha256' in p:settings['weight_sha256']=p['weight_sha256']
    if 'quality_mode' in p:settings['quality_mode']=p['quality_mode']
    if 'effect' in p:
        post.update(effect=p['effect'],effect_strength=p['effect_strength'])
    if 'pronunciation' in p:
        settings['text_processing']=dict(pronunciation=p['pronunciation'],normalize_numbers=p['normalize_numbers'],
                                         split_sentences=True if model=='pythai' else p['split_sentences'],chunk_chars=min(p['chunk_chars'],140) if model=='pythai' else p['chunk_chars'],pause_ms=p['pause_ms'])
    if model == 'wayu':
        settings.update(speaker=p['voice'], speed=p['speed'], seed=p['seed'])
    elif model == 'pythai':
        if p.get('pythai_engine')=='makham':
            settings.update(checkpoint='MakHam Kokoro Thai · 82M',speaker='newvoice_male' if p['voice'].startswith('m_') else 'newvoice_female',speed=p['speed'])
        else:
            settings['checkpoint'] = 'MakHam Paradee · เสียงหญิงเดี่ยว'
    elif model in ('f5', 'thonburian'):
        settings.update(reference=p.get('reference'), reference_text=p.get('reference_text', ''),
                        reference_source=p.get('reference_source'), speed=p['speed'],
                        cfg=p['cfg'], steps=p['steps'], seed=p['seed'])
        if 'f5_sway' in p:
            settings.update(sway=p['f5_sway'],target_rms=p['f5_target_rms'],crossfade=p['f5_crossfade'])
        if 'f5_architecture' in p:settings['architecture']=p['f5_architecture']
    elif model == 'voxcpm':
        # Old jobs always passed their reference, before a mode selector existed.
        mode = p.get('voxcpm_mode', 'clone' if legacy and p.get('reference') else 'design')
        settings.update(mode=mode, description=p['description'], cfg=p['cfg'],
                        steps=p['steps'], seed=p['seed'])
        if 'voxcpm_adapter' in p:
            settings['adapter']=p['voxcpm_adapter']
        if p.get('weight_variant')=='finetuned-20261201':settings['adapter']='finetuned-20261201'
        if 'voxcpm_adapter_sha256' in p:
            settings['adapter_sha256']=p['voxcpm_adapter_sha256']
        if 'delivery' in p:
            settings['description']=', '.join(s for s in [p['description'].strip(),DELIVERY_PROMPTS[p['delivery']]] if s)
            settings.update(delivery=p['delivery'],retry_badcase=p['voxcpm_retry'])
            if p['voxcpm_retry']: settings['max_attempts']=p['voxcpm_retry_attempts']
        if mode == 'clone':
            settings.update(reference=p.get('reference'), reference_source=p.get('reference_source'))
            if p.get('voxcpm_use_transcript'):
                settings.update(reference_text=p.get('reference_text'),use_reference_transcript=True)
    if settings.get('reference') and 'reference_reviewed' in p:
        settings['reference_reviewed']=p['reference_reviewed']
    return settings


def present_job(job):
    """Annotate historical jobs without changing their saved profile or audio."""
    job.setdefault('settings', settings_for(job['model'], job['profile'], legacy=True))
    job.setdefault('char_count', len(job['text']))
    if job.get('metrics'):
        metrics = job['metrics']
        metrics.setdefault('generation_seconds', round(job['finished']-job['started'], 2)
                           if job.get('finished') and job.get('started') else metrics['elapsed'])
    return job
