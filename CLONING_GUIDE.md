# คู่มือโคลนและเชื่อมเสียงตัวละคร — KICKL Local Voice

จัดเตรียมจากโฟลเดอร์ `C:\Study\projectจบ\voice_for_clone` อัปเดตเสียงใหม่วันที่ 30 พฤศจิกายน 2026
ทุกขั้นตอนประมวลผลในเครื่อง ไม่มีการส่งเสียงไปบริการคลาวด์

## เสียงใหม่และ LoRA ทดลอง · 30 พฤศจิกายน 2026

นำไฟล์ใหม่จากโฟลเดอร์ตัวละครมาใช้ 7 คน: นางเอก เด็กชาย เด็กหญิง ชายกลางคน หญิงกลางคน ชายสูงวัย และหญิงสูงวัย พระเอกไม่มีไฟล์ใหม่จึงคงต้นแบบสั้นที่ปรับไว้แล้ว รวมเป็น base 8 เสียงเช่นเดิม ไม่ใช้ไฟล์นางเอกแนวหวาน

- ตัดต้นแบบใหม่คนละ 4.48–5.10 วินาทีจากวลีภาษาไทย ตรวจซ้ำด้วย Whisper บนท่อนที่ตัดจริง ข้อความตรงกับผล ASR ซ้ำทุกท่อน แต่ยังไม่ได้ตรวจฟังและยืนยันโดยคน
- ผูกต้นแบบให้ F5, Thonburian และ VoxCPM2 ทันที ค่าความเร็ว CFG/Steps เอฟเฟกต์และโทนที่บันทึกไว้ยังคงอยู่ Wayu และ PyThaiTTS เป็นเสียงสำเร็จรูปตามรุ่นที่ติดตั้ง จึงไม่ใช้ไฟล์เหล่านี้โคลนเสียง
- เสียงอ้างอิงอยู่ใน `data/references/` พร้อมประวัติต้นทางและช่วงเวลาที่ตัดใน `data/source_refresh/references.json` ต้นฉบับไม่ถูกแก้ไข สำรองโปรไฟล์และ manifest เดิมใน `data/backups/voice-refresh-20261130-*`

**ฝึกน้ำหนักจริง:** VoxCPM2 ใช้ LoRA เฉพาะ DiT (rank 8, alpha 8) ปรับ 835,584 พารามิเตอร์ จาก 192 ท่อนฝึกและ 28 ท่อนตรวจ ฝึกหนึ่งรอบ 192 optimizer steps, batch 1, learning rate 0.00005 พร้อม warmup/cosine decay ใช้ frozen LM เป็น BF16, LoRA/VAE เป็น FP32 บน RTX 3060 ใช้ VRAM สูงสุดประมาณ 7.69 GB โมเดลต้นฉบับไม่ถูกเขียนทับ น้ำหนักใหม่อยู่ที่ `models/adapters/voice-refresh-20261130/step_0000192/`

เลือกใช้ในเว็บ: เลือกตัวละคร → VoxCPM2 → ช่อง **น้ำหนักโมเดล** → **LoRA เสียงใหม่ · ทดลอง** → สร้างเสียง แล้วไปคลังเสียงเลือกฟังเทียบกับ **โมเดลเดิม** ปุ่มเอฟเฟกต์มีไอคอนและชื่อไทย: ต้นฉบับ บรรยาย วิทยุ อุโมงค์ ห้องโถง ใช้กับตัวอย่างเก่าได้โดยไม่ต้องสร้าง TTS ใหม่

LoRA ชุดนี้ยังเป็นการทดลอง เนื่องจาก transcript ของชุดฝึกเป็น ASR draft ทั้งหมด ชุดตรวจใช้ช่วงเสียงแยกจากชุดฝึกในไฟล์ต้นฉบับเดียวกัน จึงยังไม่ใช่การทดสอบกับการอัดคนละชุด และการฝึกเฉพาะ DiT เน้นการสร้างเสียง ไม่รับประกันว่าจะแก้คำอ่านไทยผิดได้ ค่า validation loss ระหว่างขั้นฝึกมีความสุ่ม จึงไม่ควรใช้ตัวเลขรอบเดียวตัดสินความเป็นธรรมชาติ เก็บโมเดลเดิมเป็นค่าเริ่มต้นจนกว่าจะฟังเทียบ

ชุดทดสอบ A/B ใช้บทใหม่ที่ไม่มีในชุดฝึก เสียงอ้างอิง Seed CFG/Steps เท่ากัน ปิด Pitch/EQ/เอฟเฟกต์และใช้ความเร็ว 1× เพื่อเทียบเฉพาะน้ำหนัก บันทึกเสียงไว้ในคลังพร้อมชื่อ **โมเดลเดิม / LoRA ทดลอง** และผลตรวจคำใน `data/source_refresh/evaluation.json` WER/CER จาก Whisper ใช้ตรวจความตรงบท ไม่วัดความเหมือนผู้พูดหรือความเป็นธรรมชาติ ผู้ช่วยยังไม่ได้ฟังด้วยหู

ผลทดสอบหนึ่งบทกับ 7 ตัวละคร: CER เฉลี่ยโมเดลเดิม 5.15% เทียบ LoRA 4.92%; WER เฉลี่ยเท่ากันประมาณ 10.08% ต่างกันน้อยและบางตัวละครแย่ลง จึงยังไม่มีหลักฐานเพียงพอว่า LoRA ดีขึ้นโดยรวม ทดสอบสร้างด้วยต้นแบบใหม่ผ่าน F5 และ Thonburian ได้จริงอีกอย่างละหนึ่งตัวอย่าง และกดสร้าง VoxCPM2 + LoRA ผ่านหน้าเว็บได้สำเร็จ

หากต้องการฝึกต่อให้เหมาะกับนิยาย ให้ฟังท่อนใน `data/training/voice-refresh-20261130/review.json` แก้ข้อความให้ตรงเสียงจริง ตัดท่อนที่ผิดสำเนียง/มีเสียงแทรกออก แล้วเตรียม manifest ใหม่ แยกบททดสอบคนละการอัดก่อนเริ่มรอบใหม่ ไม่ควรฝึกซ้ำหลายรอบบนข้อความ ASR ที่ยังผิด

เครื่องมือที่ใช้ (รันเมื่อปิดเซิร์ฟเวอร์และไม่มีงาน GPU อื่น):

```powershell
# เตรียมเสียง/ข้อความใหม่ จะไม่แก้ต้นฉบับ
.venv\Scripts\python.exe scripts\refresh_voice_sources.py --source "C:\Study\projectจบ\voice_for_clone"
.venv\Scripts\python.exe scripts\prepare_voice_refresh.py
.venv\Scripts\python.exe scripts\apply_voice_refresh.py

# ทดลองฝึกชุดปัจจุบันที่ transcript ยังเป็น ASR draft
.venv\Scripts\python.exe scripts\train_voice_adapter.py --allow-asr-draft
.venv\Scripts\python.exe scripts\evaluate_voice_refresh.py
```

สคริปต์ฝึกต้องใช้ `tensorboardX` ตาม `requirements-training.txt` นอกเหนือจาก dependencies โมเดลที่ติดตั้งแล้ว สคริปต์จะไม่เขียนทับรอบที่ฝึกเสร็จแล้ว ให้เปลี่ยนชื่อชุดทดลองและเพิ่ม allowlist ของ adapter ก่อนฝึกรอบใหม่ การนำเข้าไฟล์ที่เคยเก็บไว้แล้วจะข้ามไฟล์เดิมโดยไม่สลับกลับไปต้นแบบเก่า วิธีฝึกอ้างอิง [คู่มือ VoxCPM ทางการ](https://voxcpm.readthedocs.io/en/latest/finetuning/finetune.html)

## 1. จับคู่ไฟล์กับตัวละครเดิมทั้ง 8

| ตัวละครในเว็บ | ID สำหรับโค้ด | ไฟล์ต้นฉบับ | ช่วงที่คัดมา (วินาที) | ความยาว reference |
|---|---|---|---|---|
| ตัวเอกชาย | hero | พระเอก.mp3 | 0.00–7.74 | 7.74 วินาที |
| ตัวเอกหญิง | heroine | นางเอก.mp3 | 0.00–6.36 | 6.36 วินาที |
| เด็กชาย | boy | เด็กผู้ชาย.mp3 | 24.56–31.14 | 6.58 วินาที |
| เด็กหญิง | girl | เด็กผู้หญิง.mp3 | 0.00–6.12 | 6.12 วินาที |
| ชายวัยกลางคน | man | วัยกลางคนชาย.mp3 | 3.54–10.52 | 6.98 วินาที |
| หญิงวัยกลางคน | woman | วัยกลางคนหญิง.mp3 | 0.00–7.16 | 7.16 วินาที |
| ชายสูงวัย | grandpa | สูงอายุชาย.mp3 | 3.96–10.32 | 6.36 วินาที |
| หญิงสูงวัย | grandma | สูงอายุหญิง.mp3 | 0.00–7.08 | 7.08 วินาที |

**ไม่ได้ใช้ `นางเอกแนวหวาน.mp3`** ไม่ได้คัดลอกมาฝึกหรือใช้เป็น reference และไม่ได้เพิ่มตัวละครที่เก้า

ต้นฉบับในโฟลเดอร์ของคุณไม่ถูกแก้ไข สำเนา MP3 ของ 8 ไฟล์อยู่ใน `data/voice_sources/` ส่วนเสียงอ้างอิงเป็น WAV mono 24 kHz PCM16 อยู่ใน `data/references/` การแปลงจาก MP3 เป็น WAV ไม่ได้กู้รายละเอียดเสียงที่ MP3 บีบอัดไปแล้ว แต่ทำให้โมเดลรับไฟล์ในรูปแบบเดียวกัน

คัดช่วงด้วยขอบเขตคำ/ท่อนจาก Whisper และข้อมูลความเชื่อมั่น ไม่ได้ใช้การประเมินด้วยหู จึงยังต้องฟังว่ามีดนตรี เสียงคนอื่น หรือตัดกลางพยางค์หรือไม่ ไม่มีการใส่ reverb, pitch shift, time stretch หรือ denoise ลง reference ปรับลด peak เฉพาะเมื่อจำเป็น

ข้อความ reference ถอดด้วย Whisper large-v3-turbo ภาษาไทยแบบ local โดยไม่ป้อนบทเฉลยเป็น prompt เป็น **ฉบับร่างจาก ASR** ไม่ใช่ transcript ที่มนุษย์ตรวจแล้ว ตัวอย่างคำผิดอาจเป็น ข้า/ค่า, ลูก/ลูป หรือการแยกคำผิด ต้องฟังและแก้ในเว็บให้ตรงเสียงจริงก่อนใช้กับนิยายฉบับเผยแพร่ การทดลองรันได้ไม่ได้รับรองความเหมือนเสียงหรือความถูกต้องทุกคำ

## 2. โมเดลทั้ง 5 ใช้เสียงของคุณอย่างไร

| โมเดล | รับไฟล์ของคุณเพื่อโคลนไหม | สิ่งที่ระบบส่งเข้าไป |
|---|---|---|
| F5-TTS Thai | ได้ | WAV reference + ข้อความที่พูดใน WAV + บทใหม่ |
| Thonburian TTS | ได้ | WAV reference + ข้อความที่พูดใน WAV + บทใหม่ |
| VoxCPM2 | ได้ | WAV เดียวกันเป็น reference และ prompt + transcript + บทใหม่ |
| Wayu Paxa Edge | ไม่ได้ในรุ่นที่ติดตั้ง | บทใหม่ + speaker สำเร็จรูปตามโปรไฟล์ ไม่ส่ง reference |
| PyThaiTTS / MakHam 82M | ไม่ได้ใน adapter ที่ติดตั้ง | บทใหม่ + voicepack ชายหรือหญิง ไม่ส่ง reference |

การจับคู่ไฟล์ไว้ในโปรไฟล์เดียวกันไม่ได้ทำให้สองโมเดลท้ายโคลนได้ การเปลี่ยน pitch ของเสียงสำเร็จรูปก็ไม่เท่ากับการโคลน ผู้พูด Wayu ยังเป็นค่าที่คุณเคยเลือกไว้ ส่วน MakHam เลือกชาย/หญิงจากกลุ่มผู้พูดในโปรไฟล์ จึงยังไม่ได้แยกเด็ก/กลางคน/สูงอายุเป็นเสียงคนละคน

นี่คือ **reference conditioning ขณะสร้างเสียง** น้ำหนักโมเดลเดิมไม่เปลี่ยน ไม่มีไฟล์ checkpoint ใหม่ 8 ตัวเกิดขึ้น การฝึก fine-tune จริงเป็นอีกงานหนึ่งและยังไม่ได้ทำในรอบนี้

## 3. วิธีใช้บนเว็บทีละขั้น

1. เปิด `start.bat` แล้วเข้า `http://127.0.0.1:7860` ถ้าเปิดอยู่ให้กด Ctrl+F5
2. เลือกหนึ่งตัวละครจาก 8 การ์ด แล้วเลือกหนึ่งโมเดล ระบบใช้ไฟล์ต้นแบบและผู้พูดที่ผูกไว้ให้
3. ฟังไฟล์ต้นแบบ หากต้องแก้ transcript/เปลี่ยนไฟล์ กด **จัดการเสียงต้นแบบ** เพื่อไปหน้า **โมเดลในเครื่อง**
4. ปรับ **Pitch** (สูง–ต่ำ), **ความใส** (ย่านแหลม), **เนื้อเสียง** (ย่านต่ำ), **ความเร็ว** และ **ความดัง** ได้ทั้ง 5 โมเดล ความใสและเนื้อเสียงเป็น EQ ไม่ได้เปลี่ยน pitch
5. เลือกเอฟเฟกต์ เช่น เสียงต้นฉบับ วิทยุ อุโมงค์ หรือห้องโถง พร้อมระดับเอฟเฟกต์
6. ถ้าเลือก F5 / Thonburian / VoxCPM2 จะมี CFG / Steps ของโมเดลนั้นแสดงให้ปรับ ส่วน Wayu / MakHam ไม่รับสองค่านี้ใน API รุ่นที่ติดตั้ง จึงไม่แสดงช่องที่ไม่มีผล
7. กด **สร้างเสียง** เพื่อสร้างครั้งละหนึ่งไฟล์ ระหว่างทำงานปุ่มสร้างจะรอจนไฟล์ปัจจุบันเสร็จ การรัน CLI แบบ batch สำหรับทดสอบยังใช้ API เดิมได้
8. ผลล่าสุดอยู่ในสตูดิโอ และทุกรายการอยู่ใน **คลังเสียง** กรองตามตัวละคร/โมเดล หรือค้นบทพูด แล้วกด **เลือกฟังเทียบ** ได้สูงสุด 5 ไฟล์ การเลือกฟังเทียบไม่สร้างเสียงใหม่ กดเล่นเพื่อฟังสลับกัน

ค่าปรับบันทึกแยกตามตัวละคร ส่วน CFG / Steps เก็บแยกตามโมเดลด้วย งานเก่าเก็บค่าที่ใช้สร้างเดิมไว้ ไม่เปลี่ยนตามค่าที่ปรับใหม่
Pitch ใช้การเลื่อนระดับเสียงโดยคงความเร็ว ส่วน EQ เนื้อเสียง/ความใสใช้ low/high shelf ตาม [W3C Audio EQ Cookbook](https://www.w3.org/TR/audio-eq-cookbook/) การสร้าง WAV และการวัดสัญญาณไม่ใช่การประเมินความเหมือนเสียงด้วยหู

## 4. การเชื่อมต่อภายในระบบ

```text
เลือกตัวละคร (hero / heroine / ...)
    → data/profiles.json
      reference = ชื่อ WAV ภายใน data/references
      reference_text = คำพูดใน WAV นั้น
    → POST /api/generate
    → quality_policy.resolve_profile() เลือกสูตรของโมเดลนั้น
    → คิว → worker.py (หนึ่งโมเดลต่อหนึ่ง subprocess)
    → เตรียมคำอ่านและแบ่งบทใหม่เป็นท่อน
    → สร้างเสียงแต่ละท่อนด้วย reference เดิมของตัวละคร
    → ปรับ pitch / ความเร็วหลังสร้างในรุ่นที่ใช้ / gain
    → ใส่ช่องว่างพักระหว่างท่อน
    → บันทึก clean.wav → เอฟเฟกต์ → WAV สำหรับฟัง
```

ไฟล์สำคัญ: `app.py` รับคำขอและจัดคิว, `quality_policy.py` เลือกสูตร, `model_adapters.py` ระบุสถาปัตยกรรม F5, `worker.py` เชื่อม API แต่ละโมเดล, `speech_tools.py` แบ่งบท/เอฟเฟกต์, `generation_settings.py` บันทึกค่าที่ใช้จริง

อย่าเอา output ของ Wayu ไปป้อน F5 แล้วต่อเข้า VoxCPM2 เป็นทอด ๆ เพื่อหวังเพิ่มคุณภาพ ในรอบนี้โมเดลโคลนทั้งสามรับ WAV ที่คัดจากไฟล์ของคุณโดยตรงและทำงานแยกกัน การต่อโมเดลหลายทอดอาจสะสมเสียงเพี้ยน

### F5-TTS Thai

ใช้ checkpoint `model_1000000.pt` และ vocabulary ที่มากับโมเดล โครงสร้าง Thai classic: `text_mask_padding=False`, `pe_attn_head=1` ต้องตรงกับ checkpoint ไม่ใช่เพียงโหลด tensor ได้สำเร็จ

สูตรแนะนำในแอป: CFG 2, Steps 48, Sway −1, Target RMS 0.1, crossfade ภายในโมเดล 0.15 วินาที ความเร็วจากโปรไฟล์

```python
# ใจความของการเชื่อมใน worker.py (ตัวอย่างอธิบาย ไม่ใช่สคริปต์แยก)
model.infer(
    ref_file="data/references/<ไฟล์ของตัวละคร>.wav",
    ref_text="คำพูดที่ตรงกับเสียงในไฟล์อ้างอิง",
    gen_text="บทพูดใหม่ที่ต้องการ",
    cfg_strength=2, nfe_step=48, sway_sampling_coef=-1,
    target_rms=0.1, cross_fade_duration=0.15, speed=1.0, seed=42,
)
```

### Thonburian TTS

ใช้ `megaF5/mega_f5_last.safetensors` กับ `mega_vocab.txt` และ Thai script pipeline โครงสร้าง V1 (`text_mask_padding=True`, `pe_attn_head=None`) แตกต่างจาก F5 Thai แม้เรียก `infer` คล้ายกัน สูตรแนะนำ CFG 2, Steps 48, Sway −1

ทั้ง F5 และ Thonburian ต้องมี transcript ของ reference ที่ตรงเสียง การยัดไฟล์เต็มหนึ่งนาทีเข้าไปไม่ได้แปลว่าจะโคลนดีกว่า ในเว็บจำกัด upload reference 2–15 วินาที และชุดนี้คัดให้ไม่เกิน 8 วินาทีเพื่อใช้ร่วมกัน

### VoxCPM2

โหมดแนะนำส่ง WAV เดียวกันเป็นทั้ง reference และ prompt ตามแนวทาง cloning พร้อม transcript:

```python
model.generate(
    text="บทพูดใหม่",
    reference_wav_path="data/references/<ไฟล์ของตัวละคร>.wav",
    prompt_wav_path="data/references/<ไฟล์ของตัวละคร>.wav",
    prompt_text="คำพูดที่ตรงกับเสียงในไฟล์อ้างอิง",
    cfg_value=2, inference_timesteps=16, seed=42,
    retry_badcase=True, retry_badcase_max_times=2,
)
```

โหมดแนะนำไม่เพิ่มคำบรรยายเสียงล้วนทับเอกลักษณ์ reference หากต้องการสั่งอารมณ์ผ่านโค้ด ให้ใช้ API ตั้ง `quality_mode=custom` และทดลองคำบรรยายทีละอย่าง ค่า retry ช่วยกรณี output ยาวผิดปกติ ไม่ใช่ตัวตรวจว่าพูดตรงบทครบทุกคำ

### Wayu และ PyThaiTTS

Wayu เรียก `model(text, voice=..., speed=..., seed=...)` ด้วย 12 speaker ที่มีอยู่ ไม่รับ reference audio ส่วน MakHam เรียก voicepack `newvoice_male.npy` หรือ `newvoice_female.npy` กับ ONNX รุ่นเต็ม ไม่มีขั้นตอนแปลง WAV ของคุณเป็น voicepack ในระบบนี้ ห้ามแค่เปลี่ยนนามสกุล WAV เป็น `.npy` หรือ `.pt` แล้วถือว่าเป็นเสียงโคลน

ถ้าต้องการเอกลักษณ์ของไฟล์คุณจริง ให้ใช้สามโมเดลที่รับ reference การเพิ่มระบบ voice conversion หรือฝึก model/voicepack สำหรับอีกสองตัวเป็นการเพิ่มเครื่องมือใหม่ ยังไม่ได้ติดตั้งในงานนี้

## 5. สร้างเสียงผ่านโค้ด / PowerShell

เปิดเซิร์ฟเวอร์ไว้ก่อน คำสั่งต่อไปนี้รันในโฟลเดอร์โปรเจกต์:

```powershell
$payload = @{
  profile_id = 'hero'
  models = @('f5', 'thonburian', 'voxcpm')
  text = 'ไม่ว่าเส้นทางข้างหน้าจะยากแค่ไหน เราจะผ่านมันไปด้วยกัน'
  device = 'auto'
} | ConvertTo-Json
$created = Invoke-RestMethod -Uri 'http://127.0.0.1:7860/api/generate' `
  -Method Post -ContentType 'application/json; charset=utf-8' `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($payload))
$created | Select-Object id, model, status

$state = Invoke-RestMethod 'http://127.0.0.1:7860/api/state'
$state.jobs | Where-Object { $_.id -in $created.id } |
  Select-Object id, model, status, audio
```

`audio` จะพร้อมเมื่อ `status=completed` ต่อ URL เช่น `http://127.0.0.1:7860` + ค่า audio เพื่อฟังหรือดาวน์โหลด รายละเอียด API อยู่ที่ `http://127.0.0.1:7860/api/docs` เปลี่ยน `profile_id` เพื่อเปลี่ยนตัวละคร ไม่ต้องเปลี่ยน model weights

## 6. ต่อบทพูดหลายตัวละครให้เป็นตอนเดียว

**การเลือกโมเดลเพื่อฟังเทียบกับการต่อเสียงเป็นนิยายเป็นคนละขั้นตอน** โมเดลต่างตัวสร้างคนละผลลัพธ์ คุณควรเลือกไฟล์ที่พอใจหนึ่งไฟล์ต่อบทพูดก่อนนำมาต่อ ไม่เอาผลทั้งห้าโมเดลมาซ้อนพร้อมกัน

### วิธีอัตโนมัติจากบทที่ระบุผู้พูด

มีตัวอย่าง 8 คนใน `data/scene-template.json` แก้ `text` เป็นบทของคุณ เลือก `model` ส่วนกลางเป็น `voxcpm`, `f5` หรือ `thonburian` และใช้ `profile_id` ตามตารางด้านบน จากนั้นเปิดเซิร์ฟเวอร์แล้วรัน:

```powershell
.venv\Scripts\python.exe scripts\render_dialogue.py `
  --scene data\scene-template.json `
  --output outputs\episode-01.wav
```

สคริปต์จะสร้างทีละบทพูดด้วยเสียงของตัวละครที่ระบุ แล้วต่อเป็นไฟล์เดียวพร้อม `episode-01.timeline.json` และ `episode-01.tracks.json` สำหรับแก้การเรียงต่อทีหลัง การรัน template 8 บทจะสร้างเสียงใหม่และใช้เวลาตามโมเดล ไม่ใช่การต่อไฟล์อย่างเดียว

แต่ละบรรทัดใส่ `model` แยกได้หากต้องการเปลี่ยนโมเดลเป็นรายคน และกำหนด `gap_after_ms`, `gain_db`, `clean` เช่นเดียวกับวิธีต่อจาก job ID สคริปต์นำงานเก่าที่สร้างเสร็จและตรงกับทั้งบท/โมเดล/โปรไฟล์กลับมาใช้ได้เมื่อรันใหม่หลังขัดข้อง ไฟล์ตอนที่สร้างเสร็จแล้วจะไม่ถูกเขียนทับ และไม่ต้องดาวน์โหลดโมเดลใหม่

### วิธีเลือกผลด้วยหูก่อนแล้วต่อจาก job ID

1. แยกบทตามผู้พูด เช่น พระเอกพูด 1 ท่อน → นางเอกตอบ 1 ท่อน → ผู้สูงวัยพูดอีก 1 ท่อน
2. เลือกตัวละครให้ถูกก่อนกดสร้างในแต่ละท่อน ใช้ reference เดิมของคนนั้นทุกครั้ง
3. ฟังผลและจด `job_id` ของไฟล์ที่เลือก ดูได้จากชื่อไฟล์ WAV 32 ตัวอักษร หรือ JSON ของ API
4. สร้าง JSON ระบุ `job_id` ตามลำดับเรื่อง กำหนดช่วงพักท้ายแต่ละท่อน
5. ใช้ `scripts/assemble_scene.py` เพื่อ resample และต่อเป็น WAV 48 kHz ไฟล์เดียว พร้อมไฟล์ timeline ระบุผู้พูด/ข้อความ/ตำแหน่งเวลา

ตัวอย่างโครงสร้าง `data/my-scene.json` — **แทน JOB_ID ด้วย ID งานที่สร้างเสร็จจริงก่อนรัน**:

```json
{
  "tracks": [
    {"job_id": "JOB_ID_พระเอก", "gap_after_ms": 350, "gain_db": 0, "clean": true},
    {"job_id": "JOB_ID_นางเอก", "gap_after_ms": 500, "gain_db": -1, "clean": true},
    {"job_id": "JOB_ID_ผู้สูงวัย", "gap_after_ms": 0, "gain_db": 0, "clean": true}
  ]
}
```

```powershell
.venv\Scripts\python.exe scripts\assemble_scene.py `
  --scene data\my-scene.json `
  --output outputs\my-scene-01.wav
```

ผลคือ `outputs/my-scene-01.wav` และ `outputs/my-scene-01.timeline.json` สคริปต์ไม่เขียนทับตอนที่มีอยู่แล้ว เปลี่ยนชื่อ output เมื่อต้องการสร้างใหม่ ไฟล์ชื่ออิสระเหล่านี้เปิดจากโฟลเดอร์ outputs ได้โดยตรง; endpoint `/outputs/` ของเว็บรับเฉพาะไฟล์รหัสงาน 32 ตัวอักษร

การเชื่อมใช้ sample rate เดียวกัน, fade ที่หัว–ท้าย 8 ms เพื่อลดเสียงคลิก, เว้น silence ตาม JSON และไม่ crossfade เสียงคนพูดทับกัน อัตราสุ่มเดิม F5/Thonburian/Wayu/MakHam เป็น 24 kHz ส่วน VoxCPM2 เป็น 48 kHz; การ resample ไม่ได้เพิ่มรายละเอียดเสียงต้นฉบับ

`clean=true` ใช้เสียงหลังปรับ pitch/gain/speed/EQ แต่ก่อนใส่ radio/reverb ไม่ใช่เสียงก่อนปรับค่าทั้งหมด ตั้ง `clean=false` ถ้าต้องการเสียงที่ใส่เอฟเฟกต์แล้ว ให้เทียบความดังด้วยหูและปรับ gain รายท่อน; ตัว limiter ป้องกัน peak เกิน ไม่ได้ทำให้ทุกคนมี loudness เท่ากันโดยอัตโนมัติ

ช่วงพัก 200–500 ms เป็นจุดเริ่มทดลอง ไม่ใช่กฎตายตัว เว้นยาวขึ้นตามอารมณ์และฉาก อย่าตัดหางคำ/ลมหายใจกลางประโยค หากต้องการเสียงบรรยายและดนตรีประกอบ ให้ส่ง WAV และ timeline ไปมิกซ์ในโปรแกรมเสียงภายหลัง

## 7. เปลี่ยนช่วงอ้างอิง / ปรับให้เหมาะกับนิยาย

- เลือกเสียงคนเดียว สะอาด ไม่มีดนตรีหรือคนอื่นแทรก ใกล้ไมค์พอดี ไม่มีเสียงแตกและเสียงสะท้อนมาก ไม่ใช้เสียงตะโกนเป็น reference สำหรับทุกอารมณ์
- แก้ transcript ก่อนปรับ CFG/Steps เสมอ ค่าที่มากขึ้นไม่ได้ทำให้การอ่านดีขึ้นเสมอ
- ใช้ reference ที่เป็นกลางและไฟล์เดิมต่อคนตลอดตอน การเปลี่ยน reference ระหว่างประโยคอาจทำให้เอกลักษณ์และจังหวะเปลี่ยน
- ล็อก seed และแบ่งบทเป็นวลีที่จบความหมาย ใช้ขึ้นบรรทัดใหม่คุมท่อนในเว็บ อย่าตัดชื่อเฉพาะหรือพยางค์ไทยกลางคำ
- ถ้าคำเฉพาะอ่านผิด ให้เพิ่มพจนานุกรม `คำเดิม=คำอ่าน` ในฟิลด์ `pronunciation` ผ่าน API/JSON แล้วเทียบกับผลเดิม
- เพิ่ม radio/tunnel/hall หลังตรวจคำอ่านแล้ว เอฟเฟกต์ไม่แก้คำอ่านและไม่ทำให้โคลนเหมือนขึ้น
- หากอยากใช้ท่อนอื่นจาก MP3 เต็ม ใช้ FFmpeg ตัดเป็น WAV mono 24 kHz แล้วอัปโหลดแทน reference ของคนนั้น กรอก transcript ของท่อนใหม่และบันทึก อย่าใช้ transcript จากท่อนเดิม

ตัวอย่างคัดช่วงเอง (ปรับเวลาและพาธตามไฟล์จริง):

```powershell
ffmpeg -i 'C:\Study\projectจบ\voice_for_clone\พระเอก.mp3' `
  -ss 10 -t 6 -ac 1 -ar 24000 -c:a pcm_s16le `
  'outputs\hero-reference-take2.wav'
```

## 8. ตรวจซ้ำ สำรอง และคืนค่า

สคริปต์นำเข้าอยู่ที่ `scripts/import_clone_voices.py` เตรียมไฟล์และ manifest โดยไม่เปลี่ยนโปรไฟล์ก่อน:

```powershell
.venv\Scripts\python.exe scripts\import_clone_voices.py `
  --source 'C:\Study\projectจบ\voice_for_clone'
```

ตรวจ `data/clone-import.json` และฟัง WAV ที่ระบุ จากนั้น **ปิดเซิร์ฟเวอร์ก่อน** จึงใช้:

```powershell
.venv\Scripts\python.exe scripts\import_clone_voices.py `
  --manifest data\clone-import.json --apply
```

คำสั่ง apply จะติดตั้ง draft จาก manifest และคืนโหมดแนะนำของทั้ง 8 คน อย่ารันซ้ำทับ transcript/ค่าที่คุณตรวจแก้ไว้โดยไม่ตั้งใจ ทุกครั้งจะสำรอง `data/profiles.json` ไว้ใน `data/backups/` ก่อนเปลี่ยน WAV เดิมและประวัติงานเก่าไม่ถูกลบ

คืนค่า: ปิดเว็บเซิร์ฟเวอร์ สำรอง profiles ปัจจุบัน แล้วคัดลอกไฟล์ backup ที่ต้องการกลับเป็น `data/profiles.json` จากนั้นเปิดเว็บใหม่ ทั้งสองไฟล์อยู่ในโปรเจกต์ ไม่ต้องแก้ MP3 ต้นทาง

ทดสอบใหม่ครบ 40 ผลลัพธ์ (เปิดเซิร์ฟเวอร์ก่อน):

```powershell
.venv\Scripts\python.exe scripts\compare_clone_voices.py
.venv\Scripts\python.exe scripts\audit_quality.py `
  --manifest data\clone-audit-manifest.json `
  --output data\clone-asr-audit.json
```

Whisper เป็น dependency เพิ่มใน `requirements-quality.txt` โมเดล ASR เก็บ local ใน `models/asr/` ใช้ GPU ทำงานทีละชุด ไม่ควรรัน ASR พร้อม TTS บน GPU 12 GB หาก VRAM ไม่พอ `compare_clone_voices.py` ทำต่อจากงานเดิมที่ค่าตรงกันได้ และเก็บผลใน `data/clone-comparison.json`

## 9. ขอบเขตของการตรวจและแหล่งข้อมูล

การทดสอบ runtime ตรวจว่าสร้างเสียงได้จริง; ASR/CER ตรวจคำอ่านบางส่วน แต่ไม่วัดว่าเสียงเหมือนคนต้นฉบับหรือแสดงอารมณ์ดีเพียงใด ยังไม่ได้ประเมิน MOS/ความเหมือนผู้พูดโดยผู้ฟัง และเครื่องมือชุดนี้ไม่ได้ให้ผู้ช่วยฟังเสียงบนเครื่องโดยตรง ควรฟัง A/B ที่เตรียมไว้ก่อนเลือกโมเดลสำหรับนิยายทั้งเรื่อง

หาก reference และคำอ่านถูกแล้วแต่ยังผิดเป็นระบบ อาจต้องเปลี่ยน checkpoint หรือฝึกเพิ่มด้วยชุดเสียงและ transcript ที่ตรวจแล้ว แยกชุดทดสอบที่ไม่ใช้ฝึก ไฟล์สั้นชุดนี้ใช้เริ่ม cloning ได้ แต่ยังไม่ได้ประเมินความเพียงพอสำหรับฝึกน้ำหนักคุณภาพสูง

แหล่งข้อมูลทางการที่ใช้ตรวจวิธีเชื่อม:

- F5 Thai: https://huggingface.co/VIZINTZOR/F5-TTS-THAI — reference 2–8 วินาทีและข้อจำกัดคำอ่าน
- Thonburian: https://huggingface.co/biodatlab/ThonburianTTS และซอร์สที่ติดตั้งใน `vendor/thonburian-tts/`
- VoxCPM2: https://github.com/OpenBMB/VoxCPM — reference + prompt + transcript สำหรับ cloning
- Wayu: https://huggingface.co/wayu-ai/wayu-paxa-tts-edge — fixed voices, ไม่มี reference input
- MakHam: https://huggingface.co/pythainlp/MakHamTTS และ adapter ที่ติดตั้งใน `vendor/PyThaiTTS/`


## สามโหมดในเว็บและการเรนเดอร์ครบชุด (5 ธันวาคม 2569)

เลือกได้สามรายการ: โมเดลดั้งเดิม, Zero-shot cloning, LoRA ล่าสุด โดยไม่มี LoRA เก่าในเมนู แต่ยังเก็บ checkpoint เก่าไว้

- ดั้งเดิม (แก้ชุด Original ใหม่ 5 ธ.ค. 2569): น้ำหนักเดิม ข้ามการปรับข้อความ/โทน/เอฟเฟกต์ของเรา เลือก voice pack ของ Wayu ตามบทบาท และเลือกชาย/หญิงเดิมของ PyThaiTTS (มีสองผู้พูด ไม่ใช่แปดช่วงวัย) VoxCPM ใช้ Voice Design ด้วยคำบรรยายเพศและช่วงวัยมาตรฐาน F5/Thonburian ใช้ prompt เสียงสังเคราะห์จาก Wayu แยกแปดบทบาท ไม่ใช้ไฟล์เสียงของผู้ใช้ โดยทางเทคนิค F5/Thonburian ยังเป็น reference conditioning/zero-shot; คำว่า Original หมายถึงน้ำหนักเดิม ไม่ได้หมายถึงไม่มี prompt รายละเอียดแหล่งอ้างอิงอยู่ใน data/references/original-stock.json
- Zero-shot: F5/Thonburian/VoxCPM ใช้การโคลนอ้างอิงในตัว ส่วน Wayu/PyThaiTTS เพิ่ม OpenVoice V2 ToneColorConverter หลัง TTS คงน้ำหนักเดิมทั้งสองขั้น เป็น reference-conditioned inference ไม่ฝึกกับเสียงเป้าหมายขณะใช้งาน
- LoRA ล่าสุด: โหลด adapter วันที่ 1 ธ.ค. 2569 และเสียงอ้างอิงตามข้อกำหนดของแต่ละโมเดล Wayu/PyThaiใช้ speaker offsets ที่ฝึกไว้ ไม่ใช้ OpenVoice ในโหมดนี้

OpenVoice V2 ดาวน์โหลดจาก myshell-ai/OpenVoiceV2 โค้ด upstream MIT ที่ vendor/OpenVoice พิน revision ใน sources.lock.json; dependencies เพิ่มอยู่ใน requirements-voice-conversion.txt และเตรียมโมเดลด้วย scripts/setup_cloning_modes.py เสียงผู้ใช้ไม่ถูกส่งออกอินเทอร์เน็ต

output_render แยกโมเดลชั้นบน แล้วสามโหมดย่อย แต่ละโหมดแปด MP3 ชื่อตัวละคร รวม 120 ไฟล์ อ่าน README.txt และ manifest.json ในโฟลเดอร์นี้สำหรับข้อจำกัดและค่าที่ใช้จริง โดยเฉพาะโหมดดั้งเดิมซึ่งไม่รับประกันว่ามีผู้พูดต่างกันแปดคน

การทำซ้ำหลังไฟล์เดิมพร้อมแล้ว:
```powershell
.venv/Scripts/python.exe scripts/render_character_sets.py --engine wayu --mode zero-shot
```
เครื่องมือจะ resume เฉพาะไฟล์ที่ตรวจ SHA-256 ตรงกับ manifest และจะไม่เขียนทับไฟล์ที่ไม่รู้ที่มา

สำหรับการแทนที่ Original รุ่นก่อนด้วยชุดมาตรฐานตามตัวละคร:
```powershell
.venv/Scripts/python.exe scripts/prepare_original_stock.py
.venv/Scripts/python.exe scripts/render_character_sets.py --engine voxcpm --mode original --replace
```
เปลี่ยน engine เป็น wayu, pythai, f5 หรือ thonburian ตามชุดที่ต้องการ --replace อนุญาตเฉพาะ Original ที่มี manifest/hash ตรวจสอบได้ และแทนที่ MP3 หลังสร้างและตรวจ decode สำเร็จเท่านั้น ชุด Zero-shot/LoRA ไม่ถูกแทนที่

voice_conversion_audit.json ตรวจความตรงคำของไฟล์ MP3 หลังแปลงเทียบเสียง WAV ก่อนแปลงด้วย Whisper local ไม่ใช่คะแนน speaker similarity/MOS และยังไม่มีการประเมินผู้ฟัง
