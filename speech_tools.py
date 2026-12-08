"""Local script preparation and audio effects, independent of model weights."""
import re
import unicodedata

SPEECH_DEFAULTS = dict(
    quality_mode='recommended',
    pronunciation='', normalize_numbers=False, split_sentences=True,
    chunk_chars=180, pause_ms=180, delivery='neutral',
    f5_sway=0.0, f5_target_rms=0.1, f5_crossfade=0.15,
    voxcpm_retry=True, voxcpm_retry_attempts=2, voxcpm_use_transcript=False,
    effect='dry', effect_strength=0.5, brightness=0.0, warmth=0.0,
)
DELIVERY_PROMPTS = {
    'neutral': '',
    'narration': 'Clear Central Thai audiobook narration, measured natural phrasing, expressive but restrained',
    'dramatic': 'Confident reassuring Thai dialogue, connected natural phrasing, expressive emphasis, close microphone dry speech',
    'gentle': 'Gentle reassuring Thai storytelling, soft clear articulation',
    'whisper': 'Quiet intimate Thai whisper, words remain intelligible',
}
EFFECT_NAMES = {'dry':'เสียงต้นฉบับ', 'narration':'บรรยาย · ปรับระดับความดัง',
                'radio':'วิทยุ', 'tunnel':'อุโมงค์', 'hall':'ห้องโถง'}


def parse_pronunciation(value):
    rules = {}
    for number, line in enumerate(value.splitlines(), 1):
        if not line.strip():
            continue
        if '=' not in line:
            raise ValueError(f'คำอ่านบรรทัด {number}: ใช้รูปแบบ คำเดิม=คำอ่าน')
        key, alias = (s.strip() for s in line.split('=', 1))
        if not key or not alias or len(key)>100 or len(alias)>200:
            raise ValueError(f'คำอ่านบรรทัด {number}: กรอกคำเดิมและคำอ่านให้ครบ (ไม่เกิน 100 / 200 ตัวอักษร)')
        rules[key] = alias
    if len(rules)>100:
        raise ValueError('พจนานุกรมรองรับไม่เกิน 100 คำต่อโปรไฟล์')
    return rules


def expand_thai_repetition(text):
    """Speak Maiyamok as words rather than leaving each TTS to guess.

    Repeat the previous token by default. Common address + particle forms,
    e.g. พี่ฮะๆ, repeat the address as a whole. Other ambiguous phrases can
    still be specified with the existing pronunciation dictionary.
    Preserve non-repeated source text and never repeat across a line or stop.
    """
    if 'ๆ' not in text:return text
    from pythainlp.tokenize import word_tokenize
    addresses={'พี่','น้อง','พ่อ','แม่','ลูก','ลุง','ป้า','น้า','อา','ตา','ยาย','ปู่','ย่า',
               'ครู','อาจารย์','คุณ','คุณพ่อ','คุณแม่','คุณตา','คุณยาย','คุณปู่','คุณย่า',
               'พี่ชาย','พี่สาว','น้องชาย','น้องสาว'}
    particles={'ฮะ','ฮับ','ครับ','คะ','ค่ะ','ขา','จ๊ะ','จ๋า'}
    def expand(match):
        prefix=text[:match.start()].rsplit('\n',1)[-1].rstrip(' \t')
        words=word_tokenize(prefix,keep_whitespace=False) if prefix else []
        if not words:return ''
        unit=words[-1].strip()
        # A detached mark following punctuation must not repeat an earlier word.
        if not re.fullmatch(r'[\u0e01-\u0e3a\u0e40-\u0e45\u0e47-\u0e4eA-Za-z]+',unit):return ''
        if unit in particles and len(words)>1 and words[-2] in addresses:
            unit=words[-2]+unit
        spoken=' '+' '.join([unit]*match.group().count('ๆ'))
        # Keep neighbouring Thai words apart in strings such as ไปๆมาๆ.
        if match.end()<len(text) and text[match.end()].isalnum():spoken+=' '
        return spoken
    return re.sub(r'[ \t]*ๆ(?:[ \t]*ๆ)*',expand,text)


def prepare_text(text, profile):
    text = unicodedata.normalize('NFC', text).replace('\r\n','\n').replace('\r','\n').strip()
    rules = parse_pronunciation(profile.get('pronunciation',''))
    if rules:
        # One pass, longest alias first: replacements never cascade.
        pattern = re.compile('|'.join(re.escape(k) for k in sorted(rules, key=len, reverse=True)))
        text = pattern.sub(lambda match:rules[match.group()], text)
    if profile.get('normalize_numbers',False):
        from pythainlp.util import num_to_thaiword
        digits = 'ศูนย์ หนึ่ง สอง สาม สี่ ห้า หก เจ็ด แปด เก้า'.split()
        def number(match):
            value = match.group().translate(str.maketrans('๐๑๒๓๔๕๖๗๘๙','0123456789')).replace(',','')
            whole, dot, fractional = value.partition('.')
            spoken = (' '.join(digits[int(d)] for d in whole) if len(whole)>15 or
                      (len(whole)>1 and whole.startswith('0')) else num_to_thaiword(int(whole)))
            return spoken + ('จุด' + ''.join(digits[int(d)] for d in fractional) if dot else '')
        text = re.sub(r'[0-9๐-๙]+(?:,[0-9๐-๙]{3})*(?:\.[0-9๐-๙]+)?',number,text)
    text=expand_thai_repetition(text)
    if len(text)>5000:
        raise ValueError('ข้อความหลังแทนคำอ่านยาวเกิน 5,000 ตัวอักษร กรุณาย่อคำอ่านหรือแบ่งบท')
    if not profile.get('split_sentences',True):
        return text, [text] if text else []
    from pythainlp.tokenize import word_tokenize
    import regex
    cap = profile.get('chunk_chars',180)
    chunks=[]
    for sentence in re.split(r'\n+|(?<=[!?。…])\s*|(?<=\.)\s+',text):
        if not sentence.strip():
            continue
        current=''
        for token in word_tokenize(sentence,keep_whitespace=True):
            units = [token] if len(token)<=cap else regex.findall(r'\X',token)
            for unit in units:
                if current and len(current)+len(unit)>cap:
                    if current.strip(): chunks.append(current.strip())
                    current=''
                current+=unit
        if current.strip(): chunks.append(current.strip())
    return text, chunks


def prepare_for_model(text, profile, model):
    if model=='pythai':
        profile=dict(profile,split_sentences=True,chunk_chars=min(profile.get('chunk_chars',180),140))
    return prepare_text(text,profile)


def apply_tone(audio, sample_rate, brightness=0.0, warmth=0.0):
    """Low/high shelving EQ, distinct from pitch, using RBJ's S=1 biquads.

    Coefficients: https://www.w3.org/TR/audio-eq-cookbook/
    Neutral EQ preserves samples exactly; clipping is handled by the worker.
    """
    import numpy as np
    from scipy.signal import sosfilt
    wav=np.asarray(audio,dtype=np.float32)
    if wav.ndim!=1 or not len(wav) or not np.isfinite(wav).all():
        raise ValueError('ข้อมูลเสียงไม่ถูกต้อง')
    if sample_rate<8000 or not -6<=brightness<=6 or not -6<=warmth<=6:
        raise ValueError('ความใสและเนื้อเสียงต้องอยู่ระหว่าง -6 ถึง 6 dB')
    result=wav.copy()
    for frequency,gain,high in [(250,warmth,False),(3000,brightness,True)]:
        if not gain:continue
        a=10**(gain/40)
        omega=2*np.pi*frequency/sample_rate
        cosine=np.cos(omega)
        beta=2*np.sqrt(a)*np.sin(omega)/np.sqrt(2)
        if high:
            b0=a*((a+1)+(a-1)*cosine+beta)
            b1=-2*a*((a-1)+(a+1)*cosine)
            b2=a*((a+1)+(a-1)*cosine-beta)
            a0=(a+1)-(a-1)*cosine+beta
            a1=2*((a-1)-(a+1)*cosine)
            a2=(a+1)-(a-1)*cosine-beta
        else:
            b0=a*((a+1)-(a-1)*cosine+beta)
            b1=2*a*((a-1)-(a+1)*cosine)
            b2=a*((a+1)-(a-1)*cosine-beta)
            a0=(a+1)+(a-1)*cosine+beta
            a1=-2*((a-1)+(a+1)*cosine)
            a2=(a+1)+(a-1)*cosine-beta
        result=sosfilt([[b0/a0,b1/a0,b2/a0,1,a1/a0,a2/a0]],result)
    return np.asarray(result,dtype=np.float32)


def change_tempo(audio, sample_rate, rate):
    """Speech tempo using FFmpeg atempo, preserving pitch without phase-vocoder stretch."""
    import shutil
    import subprocess
    import numpy as np
    wav=np.asarray(audio,dtype=np.float32)
    if wav.ndim!=1 or not len(wav) or not np.isfinite(wav).all():
        raise ValueError('ข้อมูลเสียงไม่ถูกต้อง')
    if not np.isfinite(rate) or not .5<=rate<=1.6 or sample_rate<8000:
        raise ValueError('ความเร็วต้องอยู่ระหว่าง 0.5 ถึง 1.6')
    if rate==1:
        return wav.copy()
    executable=shutil.which('ffmpeg')
    if not executable:
        raise ValueError('ต้องมี FFmpeg เพื่อปรับความเร็วเสียงโดยคงระดับเสียง')
    # Padding keeps the overlap windows away from initial/final consonants.
    padding=round(sample_rate*.12)
    padded=np.pad(wav,(padding,padding)).astype('<f4')
    command=[executable,'-hide_banner','-loglevel','error','-nostdin',
             '-f','f32le','-ar',str(sample_rate),'-ac','1','-i','pipe:0',
             '-af',f'atempo={rate:.8f}','-f','f32le','-c:a','pcm_f32le','pipe:1']
    result=subprocess.run(command,input=padded.tobytes(),capture_output=True,timeout=120,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:
        raise ValueError('ปรับความเร็วเสียงไม่สำเร็จ: '+result.stderr.decode('utf-8',errors='replace')[-400:])
    changed=np.frombuffer(result.stdout,dtype='<f4')
    start=round(padding/rate)
    count=round(len(wav)/rate)
    changed=changed[start:start+count].copy()
    if len(changed)<count:changed=np.pad(changed,(0,count-len(changed)))
    if not len(changed) or not np.isfinite(changed).all():raise ValueError('FFmpeg คืนข้อมูลเสียงไม่ถูกต้อง')
    return changed


def apply_effect(audio, sample_rate, effect='dry', strength=0.5):
    import numpy as np
    from scipy.signal import butter, sosfilt, lfilter, fftconvolve
    wav = np.asarray(audio,dtype=np.float32)
    if effect not in EFFECT_NAMES or not 0<=strength<=1:
        raise ValueError('เอฟเฟกต์หรือระดับเอฟเฟกต์ไม่ถูกต้อง')
    if wav.ndim!=1 or not len(wav) or not np.isfinite(wav).all():
        raise ValueError('ข้อมูลเสียงไม่ถูกต้อง')
    if effect=='dry' or strength==0:
        return wav.copy()
    def filt(values,cutoff,kind):
        return sosfilt(butter(3,cutoff,btype=kind,fs=sample_rate,output='sos'),values)
    if effect=='narration':
        wet=filt(wav,75,'highpass')
        alpha=np.exp(-1/(sample_rate*.018))
        envelope=lfilter([1-alpha],[1,-alpha],np.abs(wet))
        wet*=np.minimum(1,(.13/np.maximum(envelope,1e-6))**(1-1/2.8))
        rms=np.sqrt(np.mean(wet**2))
        if rms>1e-5: wet*=min(2.0,.11/rms)
        result=wav*(1-strength)+wet*strength
    elif effect=='radio':
        wet=filt(wav,[350,min(3300,sample_rate*.42)],'bandpass')
        wet=np.tanh(wet*2.3)/1.4
        result=wav*(1-strength)+wet*strength
    else:
        tail=1.5 if effect=='tunnel' else 2.2
        ir=np.zeros(int(tail*sample_rate),dtype=np.float32)
        taps=[(.065,.7),(.117,.52),(.203,.38),(.319,.26),(.481,.18),(.717,.11),(.99,.06)]
        if effect=='hall': taps=[(delay*1.3,gain*.8) for delay,gain in taps]
        for delay,gain in taps: ir[int(delay*sample_rate)]=gain
        rng=np.random.default_rng(2718)
        time=np.arange(len(ir))/sample_rate
        ir+=rng.normal(0,.0025,len(ir))*np.exp(-time/(.35 if effect=='tunnel' else .6))
        wet=filt(fftconvolve(wav,ir),3800,'lowpass')
        dry=np.pad(wav,(0,len(wet)-len(wav)))
        result=dry*(1-.2*strength)+wet*.65*strength
    peak=float(np.max(np.abs(result)))
    if peak>.98: result*=.98/peak
    return np.asarray(result,dtype=np.float32)
