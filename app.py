import copy
import json
import re
import subprocess
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from speech_tools import SPEECH_DEFAULTS, parse_pronunciation, prepare_for_model, apply_effect
from local_config import ROOT, MODELS, base_profiles, model_dir
from generation_settings import settings_for, present_job
from quality_policy import resolve_profile, RECIPES
from voice_adapters import adapter_catalog, adapter_info
from model_tuning import tuning_catalog,tuning_info,training_report
from synthesis_modes import MODES,mode_catalog

@asynccontextmanager
async def lifespan(application):
    for j in jobs.values():
        if j['status'] in ('queued','running'):
            j.update(status='failed',error='เซิร์ฟเวอร์หยุดก่อนงานเสร็จ กรุณาสร้างใหม่')
            write_json(ROOT/'data/jobs'/f"{j['id']}.json",j)
        if j.get('word_audit',{}).get('status') in ('queued','running'):
            j['word_audit'].update(status='failed',error='เซิร์ฟเวอร์หยุดระหว่างตรวจคำ กดตรวจใหม่ได้')
            write_json(ROOT/'data/jobs'/f"{j['id']}.json",j)
    yield


app = FastAPI(title='KICKL Local Voice', docs_url='/api/docs',lifespan=lifespan)
pool = ThreadPoolExecutor(max_workers=1)
lock = threading.RLock()
jobs = {}
profiles_path = ROOT/'data/profiles.json'
profiles = json.loads(profiles_path.read_text(encoding='utf-8')) if profiles_path.exists() else base_profiles()

def write_json(path, data):
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    # Windows readers may briefly hold the destination without FILE_SHARE_DELETE.
    for attempt in range(20):
        try:
            temp.replace(path)
            return
        except PermissionError:
            if attempt==19:raise
            time.sleep(.05)

def persist_profiles():
    write_json(profiles_path, profiles)

for f in (ROOT/'data/jobs').glob('*.json'):
    try:
        j = json.loads(f.read_text(encoding='utf-8'))
        jobs[j['id']] = j
    except (ValueError, KeyError):
        pass

@app.middleware('http')
async def local_only(request: Request, call_next):
    # Reject drive-by cross-site mutations and DNS rebinding against local files.
    from urllib.parse import urlparse
    if request.url.hostname not in ('127.0.0.1', 'localhost', 'testserver'):
        from fastapi.responses import JSONResponse
        return JSONResponse({'detail':'Local access only'}, status_code=403)
    origin = request.headers.get('origin')
    if request.method not in ('GET', 'HEAD') and origin and origin != str(request.base_url).rstrip('/'):
        from fastapi.responses import JSONResponse
        return JSONResponse({'detail':'Cross-origin request rejected'}, status_code=403)
    response=await call_next(request)
    if request.url.path=='/' or request.url.path.endswith(('.html','.js','.css')):
        response.headers['Cache-Control']='no-store'
    return response

class EngineSettings(BaseModel):
    cfg: float = Field(ge=.5,le=5)
    steps: int = Field(ge=4,le=64)


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    voice: str
    description: str = Field(max_length=500)
    pitch: float = Field(ge=-8, le=8)
    speed: float = Field(ge=.5, le=1.6)
    cfg: float = Field(ge=.5, le=5)
    steps: int = Field(ge=4, le=64)
    seed: int = Field(ge=0, le=2147483647)
    gain: float = Field(ge=-12, le=6)
    brightness: float = Field(default=0,ge=-6,le=6)
    warmth: float = Field(default=0,ge=-6,le=6)
    reference_text: str = Field(default='', max_length=1500)
    reference_reviewed: bool = False
    voxcpm_mode: str = Field(default='design', pattern='^(design|clone)$')
    quality_mode: str = Field(default='recommended',pattern='^(recommended|custom|studio)$')
    model_settings: dict[str,EngineSettings] = Field(default_factory=dict)
    pronunciation: str = Field(default='', max_length=12000)
    model_pronunciation: dict[str,str] = Field(default_factory=dict)
    model_speeds: dict[str,float] = Field(default_factory=dict)
    normalize_numbers: bool = False
    split_sentences: bool = True
    chunk_chars: int = Field(default=180, ge=60, le=300)
    pause_ms: int = Field(default=180, ge=0, le=1500)
    delivery: str = Field(default='neutral', pattern='^(neutral|narration|dramatic|gentle|whisper)$')
    f5_sway: float = Field(default=0, ge=-1, le=1)
    f5_target_rms: float = Field(default=.1, ge=.03, le=.3)
    f5_crossfade: float = Field(default=.15, ge=0, le=.5)
    voxcpm_retry: bool = True
    voxcpm_retry_attempts: int = Field(default=2, ge=1, le=3)
    voxcpm_use_transcript: bool = False
    voxcpm_adapter: str = Field(default='base',pattern='^(base|voice-refresh-20261130)$')
    weight_variants: dict[str,str] = Field(default_factory=dict)
    synthesis_modes: dict[str,str] = Field(default_factory=dict)

    @field_validator('synthesis_modes')
    @classmethod
    def valid_synthesis_modes(cls,value):
        if set(value)-set(MODELS) or any(mode not in MODES for mode in value.values()):
            raise ValueError('Unknown synthesis mode')
        return value

    @field_validator('weight_variants')
    @classmethod
    def valid_weight_variants(cls,value):
        if set(value)-set(MODELS):raise ValueError('Unknown weight model')
        for key,variant in value.items():
            if variant not in ('base','finetuned-20261201') and not (key=='voxcpm' and variant=='voxcpm-20261130'):
                raise ValueError('Unknown trained weights')
        return value
    effect: str = Field(default='dry', pattern='^(dry|narration|radio|tunnel|hall)$')
    effect_strength: float = Field(default=.5, ge=0, le=1)

    @field_validator('model_settings')
    @classmethod
    def valid_engine_settings(cls,value):
        if set(value)-{'f5','thonburian','voxcpm'}:
            raise ValueError('CFG / Steps ใช้ได้กับ F5, Thonburian และ VoxCPM2 เท่านั้น')
        return value

    @field_validator('pronunciation')
    @classmethod
    def valid_pronunciation(cls, value):
        parse_pronunciation(value)
        return value

    @field_validator('model_pronunciation')
    @classmethod
    def valid_model_pronunciation(cls,value):
        if set(value)-set(MODELS):raise ValueError('โมเดลของคำอ่านไม่ถูกต้อง')
        for rules in value.values():
            if len(rules)>12000:raise ValueError('คำอ่านเฉพาะโมเดลยาวเกิน 12,000 ตัวอักษร')
            parse_pronunciation(rules)
        return value

    @field_validator('model_speeds')
    @classmethod
    def valid_model_speeds(cls,value):
        if set(value)-set(MODELS) or any(not .5<=speed<=1.6 for speed in value.values()):
            raise ValueError('ความเร็วแต่ละโมเดลต้องอยู่ระหว่าง 0.5 ถึง 1.6')
        return value

VOICES = ['f_teen_bright','f_young_bright','f_young_clear','f_young_warm', 'f_mid_clear',
          'f_mid_warm','f_elderly_soft','f_elderly_low','m_teen_bright','m_young_clear','m_mid_warm','m_elderly_deep']

def find_profile(pid):
    p = next((p for p in profiles if p['id']==pid), None)
    if p is None:
        raise HTTPException(404, 'ไม่พบโปรไฟล์')
    return p


@app.get('/api/health')
def health():
    return dict(app='kickl-local-voice', status='ok')


def word_audit_availability():
    from importlib.util import find_spec
    from local_asr import preferred_asr,asr_ready,ASR_MODELS
    selected=preferred_asr();cfg=ASR_MODELS[selected]
    ready=asr_ready(selected) and find_spec('transformers' if selected=='thai-large-v3' else 'whisper') is not None
    return dict(ready=ready,model=cfg['label'],asr_id=selected,local=True)

@app.get('/api/state')
def state():
    with lock:
        catalog = []
        for key, model in MODELS.items():
            tested = any(j.get('model')==key and j['status']=='completed' for j in jobs.values())
            catalog.append(dict(id=key, **model, downloaded=(model_dir(key)/'downloaded.json').exists(), tested=tested))
        return dict(profiles=copy.deepcopy(profiles), models=catalog, voices=VOICES, speech_defaults=SPEECH_DEFAULTS,
                    word_audit=word_audit_availability(),voxcpm_adapters=adapter_catalog(),weight_catalog=tuning_catalog(),synthesis_catalog=mode_catalog(),
                    model_defaults={m:{k:RECIPES[m][k] for k in ('cfg','steps')} for m in ('f5','thonburian','voxcpm')},
                    jobs=[present_job(j) for j in sorted(copy.deepcopy(list(jobs.values())), key=lambda j:j['created'], reverse=True)[:100]])

@app.get('/api/library')
def library_page(page: int=Query(1,ge=1),size: int=Query(4,ge=1,le=20),q: str='',profile: str='',model: str=''):
    with lock:
        matches=[j for j in jobs.values() if (not profile or j['profile']['id']==profile) and
                 (not model or j['model']==model) and q.casefold() in
                 (j['text']+' '+j['profile']['name']+' '+MODELS[j['model']]['name']).casefold()]
        matches.sort(key=lambda j:j['created'],reverse=True)
        pages=max(1,(len(matches)+size-1)//size);page=min(page,pages)
        return dict(page=page,pages=pages,total=len(matches),completed=sum(j['status']=='completed' for j in jobs.values()),
                    jobs=[present_job(copy.deepcopy(j)) for j in matches[(page-1)*size:page*size]])


@app.get('/api/training-report')
def training_evidence():return training_report()


@app.get('/api/library/{jid}')
def library_job(jid: str):
    with lock:
        if jid not in jobs:raise HTTPException(404,'ไม่พบไฟล์เสียง')
        return present_job(copy.deepcopy(jobs[jid]))


@app.put('/api/profiles/{pid}')
def save_profile(pid: str, body: Profile):
    if body.voice not in VOICES:
        raise HTTPException(422, 'ไม่พบเสียง Wayu นี้')
    try:adapter_info(body.voxcpm_adapter)
    except (OSError,ValueError,KeyError):raise HTTPException(422,'น้ำหนัก LoRA นี้ยังไม่พร้อมใช้งาน')
    with lock:
        p = find_profile(pid)
        if body.reference_text != p.get('reference_text', ''):
            p['reference_reviewed'] = False
        p.update(body.model_dump())
        persist_profiles()
        return p

@app.post('/api/profiles/{pid}/reference')
async def upload_reference(pid: str, file: UploadFile = File(...)):
    find_profile(pid)
    content = await file.read(20*1024*1024 + 1)
    if len(content) > 20*1024*1024:
        raise HTTPException(413, 'ไฟล์ต้องไม่เกิน 20 MB')
    import io
    import soundfile as sf
    import numpy as np
    try:
        audio, sr = sf.read(io.BytesIO(content), dtype='float32')
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        if not 2 <= len(audio)/sr <= 15 or not np.isfinite(audio).all() or np.max(np.abs(audio))<.001:
            raise ValueError('ใช้เสียงพูดที่ชัดเจน ความยาว 2–15 วินาที (แนะนำ 2–8 วินาที)')
    except Exception as exc:
        raise HTTPException(422, str(exc))
    name = f'{pid}-{uuid.uuid4().hex[:10]}.wav'
    sf.write(ROOT/'data/references'/name, audio, sr)
    with lock:
        p = find_profile(pid)
        p.update(reference=name, reference_source='อัปโหลดเอง · '+Path(file.filename or 'reference.wav').name,
                 reference_text='', reference_reviewed=False)
        p.pop('reference_metadata', None)
        persist_profiles()
    return p

@app.get('/api/profiles/export')
def export_profiles():
    return profiles

class Generate(BaseModel):
    profile_id: str
    models: list[str] = Field(min_length=1, max_length=5)
    text: str = Field(min_length=1, max_length=1600)
    device: str = 'auto'

def update_job(j, **values):
    with lock:
        j.update(values)
        write_json(ROOT/'data/jobs'/f"{j['id']}.json", j)

def run_job(j):
    generation_start = time.perf_counter()
    log = ROOT/'outputs'/f"{j['id']}.log"
    try:
        update_job(j, status='running', started=time.time())
        if not (model_dir(j['model'])/'downloaded.json').exists():
            raise ValueError('ยังไม่ได้ดาวน์โหลดโมเดลนี้ ไปที่หน้าโมเดลแล้วดาวน์โหลดก่อน')
        request_path = ROOT/'outputs'/f"{j['id']}.request.json"
        write_json(request_path, dict(model=j['model'], text=j['text'], profile=j['profile'],
                                     device=j['device'], output=str(ROOT/'outputs'/f"{j['id']}.wav")))
        with log.open('w', encoding='utf-8') as stream:
            result = subprocess.run([sys.executable, '-u', str(ROOT/'worker.py'), str(request_path)],
                                    cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, timeout=1800,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode:
            lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
            raise RuntimeError('\n'.join(lines[-8:]))
        metrics = json.loads((ROOT/'outputs'/f"{j['id']}.metrics.json").read_text(encoding='utf-8'))
        metrics['generation_seconds'] = round(time.perf_counter()-generation_start, 2)
        update_job(j, status='completed', audio=f"/outputs/{j['id']}.wav", clean_audio=metrics.get('clean_audio'), metrics=metrics, finished=time.time())
    except Exception as exc:
        update_job(j, status='failed', error=str(exc), finished=time.time())

@app.post('/api/generate', status_code=202)
def generate(body: Generate):
    if not re.search(r'[\u0e01-\u0e5b]', body.text) or not body.text.strip():
        raise HTTPException(422, 'กรุณาใส่ข้อความภาษาไทย')
    if body.device not in ('auto','cpu','cuda') or any(m not in MODELS for m in body.models):
        raise HTTPException(422, 'โมเดลหรืออุปกรณ์ไม่ถูกต้อง')
    with lock:
        if sum(j['status'] in ('queued','running') for j in jobs.values()) + len(set(body.models)) > 15:
            raise HTTPException(429, 'คิวเต็ม กรุณารอให้งานเดิมเสร็จ')
        p = {**SPEECH_DEFAULTS, **copy.deepcopy(find_profile(body.profile_id))}
        p.setdefault('voxcpm_mode', 'design')
        plans=[]
        for m in dict.fromkeys(body.models):
            try:effective=resolve_profile(m,p)
            except (OSError,ValueError,KeyError) as exc:raise HTTPException(422,str(exc))
            try:variant=tuning_info(m,effective['weight_variant'])
            except (OSError,ValueError,KeyError):raise HTTPException(422,'น้ำหนักที่ฝึกเพิ่มยังไม่พร้อมใช้งาน')
            if variant.get('sha256'):effective['weight_sha256']=variant['sha256']
            if m=='voxcpm':
                try:adapter=adapter_info(effective.get('voxcpm_adapter','base'))
                except (OSError,ValueError,KeyError):raise HTTPException(422,'น้ำหนัก LoRA นี้ยังไม่พร้อมใช้งาน กรุณาเลือกโมเดลเดิม')
                effective['voxcpm_adapter']=adapter['id']
                if adapter.get('sha256'):effective['voxcpm_adapter_sha256']=adapter['sha256']
            if m=='voxcpm' and effective['voxcpm_mode']=='clone':
                if not effective.get('reference'):
                    raise HTTPException(422, 'โหมดโคลนเสียง VoxCPM2 ต้องมีไฟล์เสียงอ้างอิงก่อน')
                if effective['voxcpm_use_transcript'] and not effective.get('reference_text','').strip():
                    raise HTTPException(422, 'โหมดใช้ข้อความอ้างอิงของ VoxCPM2 ต้องกรอกข้อความตรงตามเสียง')
            if MODELS[m]['reference'] and (not effective.get('reference') or not effective['reference_text'].strip()):
                raise HTTPException(422, f"{MODELS[m]['name']} ต้องมีเสียงอ้างอิงและข้อความในโปรไฟล์ก่อน")
            try:
                prepared,chunks=(body.text.strip(),[body.text.strip()]) if effective.get('native_output') else prepare_for_model(body.text.strip(),effective,m)
            except ValueError as exc:
                raise HTTPException(422,str(exc))
            plans.append((m,effective,prepared,chunks))
        result = []
        for m,effective,prepared,chunks in plans:
            j = dict(id=uuid.uuid4().hex, model=m, text=body.text.strip(), profile=effective,
                     device=body.device, created=time.time(), status='queued',
                     char_count=len(body.text.strip()), settings=settings_for(m, effective),
                     prepared_text=prepared, chunks=chunks)
            jobs[j['id']] = j
            update_job(j)
            pool.submit(run_job, j)
            result.append(copy.deepcopy(j))
        return result


@app.get('/api/quality-report')
def quality_report():
    path=ROOT/'data/quality-report.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else dict(models=[])


@app.get('/api/clone-library')
def clone_library():
    report_path=ROOT/'data/clone-comparison.json'
    report=json.loads(report_path.read_text(encoding='utf-8')) if report_path.exists() else dict(results=[])
    # Always read current profiles; an old import manifest must not replace a later upload.
    with lock:
        voices=[]
        imported=(ROOT/'data/clone-import.json').exists()
        for p in profiles:
            if not p.get('reference') or not (imported or p.get('reference_metadata')):continue
            metadata=p.get('reference_metadata')
            if not metadata:
                import soundfile as sf
                reference=ROOT/'data/references'/p['reference']
                metadata=dict(source_filename=p.get('reference_source') or p['reference'],
                              duration=sf.info(reference).duration if reference.is_file() else None)
            voices.append(dict(id=p['id'],name=p['name'],reference=p['reference'],
                               reference_source=p.get('reference_source'),reference_text=p.get('reference_text',''),
                               reference_reviewed=p.get('reference_reviewed',False),metadata=metadata))
    return dict(voices=voices,comparison=report)


@app.get('/cloning-guide')
def cloning_guide():
    from fastapi.responses import HTMLResponse
    from html import escape
    path=ROOT/'CLONING_GUIDE.md'
    if not path.exists():raise HTTPException(404,'คู่มือยังไม่พร้อม')
    text=path.read_text(encoding='utf-8')
    try:
        from markdown_it import MarkdownIt
        content=MarkdownIt('commonmark',{'html':False}).enable('table').render(text)
    except ImportError:
        content='<pre>'+escape(text)+'</pre>'
    # Render only this bundled guide; no external fonts, scripts or services.
    return HTMLResponse('<!doctype html><html lang="th"><meta charset="utf-8"><title>คู่มือโคลนเสียง KICKL</title>'
                        '<meta name="viewport" content="width=device-width,initial-scale=1">'
                        '<style>body{background:#101513;color:#e2eadb;margin:30px auto;padding:0 24px;max-width:1000px;font:16px/1.9 system-ui,sans-serif}'
                        'pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#1c251d;padding:16px;border-radius:8px}'
                        'code{font-size:14px}h1,h2,h3{line-height:1.5;margin-top:1.8em}a{color:#d7ef9d}'
                        'table{display:block;overflow-x:auto;border-collapse:collapse}td,th{border:1px solid #46543f;padding:10px;text-align:left}</style>'
                        '<a href="/#models">กลับไปฟังเทียบเสียง</a>'+content+'</html>')

@app.get('/api/jobs/{jid}/log')
def job_log(jid: str):
    if jid not in jobs:
        raise HTTPException(404)
    path = ROOT/'outputs'/f'{jid}.log'
    return dict(log=path.read_text(encoding='utf-8', errors='replace')[-10000:] if path.exists() else '')


def run_word_audit(j):
    jid = j['id']
    audit = dict(j['word_audit'])
    log = ROOT/'outputs'/f'{jid}.audit.log'
    request_path = ROOT/'outputs'/f'{jid}.audit.request.json'
    report_path = ROOT/'outputs'/f'{jid}.audit.json'
    try:
        audit.update(status='running', started=time.time())
        update_job(j, word_audit=dict(audit))
        expected = j.get('prepared_text') or j['text']
        write_json(request_path, dict(audio=str(ROOT/'outputs'/f'{jid}.wav'),
                                      audio_url=j['audio'], expected=expected,
                                      reference_basis='prepared_text' if j.get('prepared_text') else 'original_text',
                                      report=str(report_path)))
        with log.open('w', encoding='utf-8') as stream:
            result = subprocess.run([sys.executable, '-u', str(ROOT/'audit_worker.py'), str(request_path)],
                                    cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT, timeout=1800,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode:
            lines = log.read_text(encoding='utf-8', errors='replace').splitlines()
            raise RuntimeError('\n'.join(lines[-8:]))
        report = json.loads(report_path.read_text(encoding='utf-8'))
        audit.update(status='completed', result=report, finished=time.time())
        update_job(j, word_audit=audit)
    except Exception as exc:
        audit.update(status='failed', error=str(exc), finished=time.time())
        update_job(j, word_audit=audit)


@app.post('/api/jobs/{jid}/word-audit', status_code=202)
def enqueue_word_audit(jid: str):
    with lock:
        j = jobs.get(jid)
        if not j or j['status'] != 'completed':
            raise HTTPException(404, 'ไม่พบไฟล์เสียงที่สร้างเสร็จแล้ว')
        if j.get('word_audit',{}).get('status') in ('queued','running','completed'):
            return copy.deepcopy(j['word_audit'])
        if any(item['status'] in ('queued','running') or
               item.get('word_audit',{}).get('status') in ('queued','running') for item in jobs.values()):
            raise HTTPException(409, 'รอการสร้างเสียงหรือตรวจคำปัจจุบันเสร็จก่อน')
        if not word_audit_availability()['ready']:
            raise HTTPException(503, 'ยังไม่มี Whisper local สำหรับตรวจคำ ดูวิธีติดตั้งใน README')
        if not re.fullmatch(r'[a-f0-9]{32}',jid) or not (ROOT/'outputs'/f'{jid}.wav').is_file():
            raise HTTPException(404, 'ไม่พบไฟล์ WAV ในเครื่อง')
        audit = dict(status='queued', created=time.time())
        update_job(j, word_audit=audit)
        try:
            pool.submit(run_word_audit, j)
        except Exception:
            update_job(j, word_audit=dict(status='failed', error='ยังเริ่มตรวจคำไม่ได้ กรุณาลองใหม่'))
            raise HTTPException(503, 'ยังเริ่มตรวจคำไม่ได้ กรุณาลองใหม่')
        return copy.deepcopy(audit)


class ScriptPreview(BaseModel):
    text: str = Field(max_length=1600)
    model: str
    pronunciation: str = Field(default='', max_length=12000)
    normalize_numbers: bool = False
    split_sentences: bool = True
    chunk_chars: int = Field(default=180, ge=60, le=300)


@app.post('/api/script-preview')
def script_preview(body: ScriptPreview):
    if body.model not in MODELS: raise HTTPException(422,'ไม่พบโมเดล')
    try:
        text,chunks=prepare_for_model(body.text,body.model_dump(),body.model)
    except ValueError as exc:
        raise HTTPException(422,str(exc))
    return dict(text=text,chunks=chunks,char_count=len(text))


class AudioEffect(BaseModel):
    effect: str = Field(default='dry', pattern='^(dry|narration|radio|tunnel|hall)$')
    strength: float = Field(default=.5, ge=0, le=1)


@app.post('/api/jobs/{jid}/effects')
def effect_preview(jid: str, body: AudioEffect):
    with lock:
        j=copy.deepcopy(jobs.get(jid))
    if not j or j['status']!='completed': raise HTTPException(404,'ไม่พบงานเสียงที่สร้างเสร็จแล้ว')
    import hashlib
    import soundfile as sf
    clean=j.get('clean_audio') or j['audio']
    path=ROOT/'outputs'/Path(clean).name
    wav,sr=sf.read(path,dtype='float32')
    if body.effect=='dry': return dict(audio=clean,duration=len(wav)/sr,effect='dry')
    name=hashlib.sha256(f'{jid}:{body.effect}:{body.strength}'.encode()).hexdigest()[:32]+'.wav'
    target=ROOT/'outputs'/name
    if not target.exists():
        wav=apply_effect(wav,sr,body.effect,body.strength)
        sf.write(target,wav,sr,subtype='PCM_16')
    return dict(audio='/outputs/'+name,duration=sf.info(target).duration,effect=body.effect)

@app.get('/api/render-outputs')
def rendered_output_catalog(asr: str|None=None):
    from render_outputs import output_catalog
    try:return output_catalog(asr)
    except ValueError as exc:raise HTTPException(422,str(exc))

@app.get('/render-outputs/{model}/{mode}/{profile_id}.mp3')
def rendered_output_file(model: str,mode: str,profile_id: str):
    from render_outputs import export_rows
    found=export_rows()[0].get((model,mode,profile_id))
    if not found:raise HTTPException(404)
    row,path=found
    return FileResponse(path,media_type='audio/mpeg',filename=path.name,content_disposition_type='inline',
                        headers={'Cache-Control':'no-cache'})

@app.get('/api/render-outputs/wer/{model}/{mode}/{profile_id}')
def rendered_output_wer(model: str,mode: str,profile_id: str,asr: str|None=None):
    from render_outputs import output_wer_detail
    try:detail=output_wer_detail(model,mode,profile_id,asr)
    except ValueError as exc:raise HTTPException(422,str(exc))
    if detail is None:raise HTTPException(404,'ยังไม่มีผล WER ที่ตรงกับไฟล์เสียงปัจจุบัน')
    return detail

class RenderWerReview(BaseModel):
    transcript: str|None=Field(default=None,max_length=2000)
    mp3_sha256: str=Field(pattern=r'^[a-f0-9]{64}$')

@app.patch('/api/render-outputs/wer/{model}/{mode}/{profile_id}')
def review_rendered_output_wer(model: str,mode: str,profile_id: str,body: RenderWerReview,asr: str|None=None):
    from render_outputs import save_wer_review
    try:
        with lock:return save_wer_review(model,mode,profile_id,body.transcript,body.mp3_sha256,asr)
    except FileNotFoundError as exc:raise HTTPException(404,str(exc))
    except RuntimeError as exc:raise HTTPException(409,str(exc))
    except ValueError as exc:raise HTTPException(422,str(exc))

@app.get('/outputs/{name}')
def output_file(name: str):
    if not re.fullmatch(r'[a-f0-9]{32}(?:\.(?:clean|raw))?\.wav', name):
        raise HTTPException(404)
    path = ROOT/'outputs'/name
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type='audio/wav', filename=name)

@app.get('/references/{name}')
def reference_file(name: str):
    if Path(name).name != name or not name.endswith('.wav'):
        raise HTTPException(404)
    path = ROOT/'data/references'/name
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type='audio/wav')

app.mount('/', StaticFiles(directory=ROOT/'web', html=True), name='web')
