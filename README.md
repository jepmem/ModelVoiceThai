# KICKL Local Voice

**Deploy หน้าเว็บบน Vercel:** ดู [DEPLOYMENT.md](DEPLOYMENT.md) มี `vercel.json` สำหรับเผยแพร่ `web/` พร้อมฟังเสียง Output 120 ไฟล์และคลังเสียง 363 รายการผ่านชุดข้อมูลอ่านอย่างเดียวใน `web/published/` ส่วนการสร้างเสียงใหม่ยังต้องใช้ Python backend; เวอร์ชันนี้ยังไม่ได้เชื่อม Modal และไม่รวม checkpoint, LoRA หรือเสียงต้นฉบับสำหรับโคลนใน Git

ผลนำเข้า 8 ตัวละครและเสียงเทียบ 40 ตัวอย่าง: [CLONE_IMPORT_REPORT.md](CLONE_IMPORT_REPORT.md)

คู่มือเสียงอ้างอิง 8 ตัวละครจากไฟล์ของคุณและการต่อบทเป็น WAV: [CLONING_GUIDE.md](CLONING_GUIDE.md) · ฟังเทียบในหน้าโมเดลในเครื่อง

การจูนคำอ่านไทย เอฟเฟกต์ radio / tunnel / hall และแนวทางฝึกโมเดล: [VOICE_TUNING.md](VOICE_TUNING.md)

เว็บสร้างและเปรียบเทียบเสียง **ภาษาไทยบนเครื่อง** สำหรับตัวละครนิยาย ใช้ FastAPI + หน้าเว็บ HTML/CSS/JavaScript โดยไม่มี cloud inference หรือ API key

## เปิดใช้งานบนเครื่องนี้

ดับเบิลคลิก **`start.bat`** โปรแกรมจะเปิด **http://127.0.0.1:7860** ให้อัตโนมัติเมื่อเซิร์ฟเวอร์พร้อม หากเปิดอยู่แล้วจะใช้เซิร์ฟเวอร์เดิม ไม่เปิดซ้อนพอร์ต ให้เปิดหน้าต่างคำสั่งค้างไว้ระหว่างใช้งาน

ถ้าหน้าเว็บแจ้งว่าเซิร์ฟเวอร์ไม่พร้อม หรือเล่นเสียงไม่ได้ ให้เปิด `start.bat` อีกครั้ง หน้าเดิมจะเชื่อมต่อกลับอัตโนมัติ ไฟล์เสียงยังอยู่ในเครื่อง หากต้องการเริ่มโดยไม่เปิดเบราว์เซอร์ ใช้ `powershell -ExecutionPolicy Bypass -File .\start.ps1 -NoBrowser`

หรือ PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

เครื่องที่ใช้ตรวจจริง: Windows, RTX 3060 12 GB, Python 3.11, PyTorch 2.8 + CUDA 12.8 ข้อมูลและ environment อยู่ในโฟลเดอร์โปรเจกต์ ปิดหน้าต่างเซิร์ฟเวอร์หรือกด Ctrl+C เพื่อหยุด

## ทำอะไรได้แล้ว

- โปรไฟล์ตั้งต้น 8 แบบ: ตัวเอกชาย / หญิง, เด็กชาย / หญิง, ชาย / หญิงวัยกลางคน, ชาย / หญิงสูงวัย
- ความเร็วและคำอ่านบันทึกแยกตามโมเดล มีน้ำเสียงสำหรับ VoxCPM2 และฟังไฟล์ก่อนปรับโทน/ความเร็วหลังสร้างได้ ชุดทดลองพระเอกล่าสุดฟังไฟล์เดิมเทียบชุดปรับใหม่ได้ในหน้าโมเดลในเครื่อง
- เลือกครั้งละหนึ่งโมเดลและสร้างครั้งละหนึ่งไฟล์ ปรับ Pitch / ความใส / เนื้อเสียง / ความเร็ว / ความดัง / เอฟเฟกต์ได้ และ CFG / Steps แสดงเฉพาะโมเดลที่รองรับ ฟังเทียบด้วยการเลือกไฟล์ในคลังเสียง ส่วนไฟล์ต้นแบบและ transcript จัดการในหน้าโมเดลในเครื่อง
- อัปโหลดเสียงอ้างอิง WAV/FLAC/OGG 2–15 วินาที พร้อมข้อความตรงตามเสียง; แนะนำ 2–8 วินาทีสำหรับ F5
- สร้างเสียงจากหนึ่งหรือหลายโมเดลด้วยบทเดียวกัน จัดคิวทีละโมเดลและแยกโปรเซสเพื่อคืน VRAM
- ฟังเทียบ ดาวน์โหลด WAV ดูเวลา / sample rate / อุปกรณ์ และค่าที่ใช้สร้างแต่ละไฟล์
- คลังงานล่าสุด 100 งานในเว็บ; ประวัติทั้งหมดเก็บใน `data/jobs`
- บันทึกโปรไฟล์ลง JSON และส่งออกผ่านหน้าเว็บ หรือแก้ `data/profiles.json` ตอนเซิร์ฟเวอร์ปิด

### การเลือกตัวละครและการตั้งค่าแยกโมเดล

การ์ดตัวละครใช้ภาพหน้าการ์ตูนพร้อมป้ายช่วงวัย เลือกโปรไฟล์ครั้งเดียวแล้วสร้างเสียงได้ ตัวเลือกผู้พูด Wayu อยู่ในหัวข้อขั้นสูง **ตั้งค่าผู้พูด Wayu** แสดงชื่อภาษาไทยและมีปุ่มคืนเสียงตามช่วงวัย โดยไม่เปลี่ยนผู้พูดที่ผู้ใช้เคยปรับไว้เองโดยอัตโนมัติ

โหมดแนะนำของ VoxCPM2 ใช้ **โคลนจากไฟล์เสียงอ้างอิงพร้อม transcript** เมื่อมีไฟล์อ้างอิง เพราะได้คำอ่านดีกว่าในบทที่ตรวจ หากต้องการ **ออกแบบจากคำบรรยาย** ให้เลือกโหมดปรับเอง ประวัติเก่าเก็บค่าที่ใช้จริงตามเดิม รหัสผู้พูด เช่น `f_teen_bright` เป็นตัวเลือกของ Wayu ไม่ใช่รหัสผู้พูดของ VoxCPM2

ผลลัพธ์อยู่ใต้ปุ่มสร้างเสียงทันที แม้แผงปรับค่าทางขวาจะเปิดยาว การ์ดผลลัพธ์แสดง **เวลาในการสร้างรวมโหลดโมเดลและการเริ่มโปรเซส ไม่รวมเวลารอคิว**, จำนวนตัวอักษรของบทพูด (รวมช่องว่าง), ความยาวไฟล์เสียง และเวลาที่ผ่านไปขณะกำลังสร้าง รายละเอียดแต่ละการ์ดแสดงเฉพาะค่าที่โมเดลนั้นใช้

ภาพประกอบสร้างด้วย built-in Imagegen เป็น sprite atlas ใน `web/assets/character-portraits.png` จากคำสั่งสรุป: “Eight consistent illustrated Thai character portraits, young adult man/woman, boy/girl, middle-aged man/woman, elderly man/woman, storybook cartoon faces, no text, 4-column by 2-row atlas.”

## โมเดลทั้ง 5 ที่ดาวน์โหลดและทดสอบแล้ว

| รายการ | รุ่นที่เชื่อมต่อ | วิธีสร้างเสียง / ข้อจำกัด |
|---|---|---|
| [VoxCPM](https://github.com/OpenBMB/VoxCPM) | `openbmb/VoxCPM2`, 2B, 48 kHz | รุ่น 2 รองรับไทย ใช้คำบรรยายเสียง / reference; ปิด torch.compile เพื่อให้ใช้งาน Windows ได้ง่าย |
| [F5-TTS Thai](https://huggingface.co/VIZINTZOR/F5-TTS-THAI) | `model_1000000.pt` + `vocab.txt`, 24 kHz | ใช้ reference ไทยพร้อม transcript ผ่าน FlowTTS |
| [ThonburianTTS](https://huggingface.co/biodatlab/ThonburianTTS) | `megaF5/mega_f5_last.safetensors`, 24 kHz | ใช้ Thai-script pipeline ทางการของ biodatlab พร้อม reference |
| [PyThaiTTS](https://github.com/PyThaiNLP/PyThaiTTS) | MakHam 82M, ONNX, 24 kHz | เลือกเสียงชาย / หญิงตามตัวละคร ทำงานบน CPU; ยังไม่มีเสียงแยกทุกช่วงวัย ผลลัพธ์เก่าจาก Paradee ยังอยู่ในคลัง |
| [Wayu Paxa Edge](https://huggingface.co/wayu-ai/wayu-paxa-tts-edge) | 82M, 12 voices, 24 kHz | เสียงสำเร็จรูปตามวัย ไม่มี voice cloning / training API ใน upstream |

**8 โปรไฟล์เป็นค่าเสียงตั้งต้น ไม่ใช่โมเดลที่ฝึกใหม่ 8 ตัว** เสียงเด็ก Wayu ใช้เสียงวัยรุ่น + pitch shift จึงไม่ควรถือว่าเป็นโมเดลเสียงเด็กโดยเฉพาะ เสียงอ้างอิงเริ่มต้นของ F5 / Thonburian / VoxCPM2 สร้างจาก Wayu; เปลี่ยนเป็นเสียงตัวอย่างของคุณเพื่อให้ได้เอกลักษณ์ที่ต้องการ การส่งเสียงสังเคราะห์ผ่านอีกโมเดลอาจลดคุณภาพ จึงควรใช้ไฟล์อ้างอิงที่สะอาดและตรวจฟังเอง

## การจูนแต่ละค่า

| ค่า | ใช้ที่ไหน |
|---|---|
| Wayu voice | เลือก speaker เฉพาะ Wayu |
| Reference + transcript | F5 และ Thonburian จำเป็นต้องมีทั้งคู่; VoxCPM2 ใช้ reference สำหรับ cloning |
| Voice description | เฉพาะ VoxCPM2 เป็นคำบรรยายในวงเล็บก่อนบทพูด โหมดออกแบบไม่ใช้ reference; โหมดโคลนใช้ reference ร่วมกับคำบรรยาย |
| Speed | Wayu / F5 / Thonburian / MakHam ควบคุมระหว่าง inference; VoxCPM2 และผลเก่าจาก Paradee ใช้ time stretch หลังสร้าง |
| Pitch (semitones), gain (dB) | ประมวลผลหลังสร้างทุกโมเดล ไม่เปลี่ยน model weights; ป้องกัน clipping เมื่อเพิ่มความดัง |
| CFG, steps | เฉพาะ F5 / Thonburian / VoxCPM2 |
| Seed | Wayu / F5 / Thonburian / VoxCPM2; PyThaiTTS ONNX ไม่มี random seed API |

โหมดแนะนำใช้สูตรแยกโมเดล: F5 Thai ใช้โครงสร้าง classic, steps 48, sway −1; Thonburian ใช้โครงสร้าง V1, steps 48, sway −1; VoxCPM2 ใช้ steps 16 และ reference พร้อม transcript เมื่อมี ค่าทั้งหมดไม่ได้มีความหมายทางคุณภาพเท่ากันระหว่างสถาปัตยกรรม โหมดปรับเองจะรักษาค่าทางเทคนิคของผู้ใช้ ดูผลเทียบและข้อจำกัดใน [QUALITY_REVIEW.md](QUALITY_REVIEW.md) และฟังก่อน–หลังในหน้าโมเดลในเครื่อง

## Fine-tuning น้ำหนักโมเดลจริง

เว็บเวอร์ชันนี้จูนพารามิเตอร์และใช้ reference cloning **ยังไม่ได้ฝึกน้ำหนักให้ตัวละครของคุณ** เพราะยังไม่มีชุดข้อมูลเสียงแต่ละคน การสร้างเสียงอ้างอิง 8 โปรไฟล์ไม่ใช่การฝึกโมเดล

ถ้าจะฝึกเพิ่มจริง ให้เตรียมเสียงและ transcript ที่สะอาดแยกผู้พูด แล้วใช้เครื่องมือทางการ:

- F5 Thai: ดู `vendor/f5-tts-thai/finetune.ipynb` และ `vendor/f5-tts-thai/src/f5_tts/train/README.md`
- VoxCPM2: ดูหัวข้อ Fine-tuning ของ `vendor/VoxCPM/README.md` และเครื่องมือ training WebUI ใน repository
- Thonburian: เป็น checkpoint ตระกูล F5 ต้องเตรียมข้อมูล / config / vocabulary ให้ตรงกับโมเดล
- Wayu inference repo ไม่มี training code; PyThaiTTS ต้องเลือกโมเดลต้นทางที่รองรับการฝึก

เครื่องมือฝึกเหล่านี้ไม่ได้ถูกเปิดจากปุ่มในเว็บ ไม่ได้ทดสอบ training บนเครื่องนี้ และอาจต้องมี environment แยก รวมทั้ง VRAM มากขึ้นตาม config

## ติดตั้งใหม่ / ดาวน์โหลดซ้ำ

ต้องมี Python ที่ใช้ bootstrap ได้, Git, FFmpeg และ NVIDIA driver เมื่อใช้ CUDA

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

สคริปต์ติดตั้ง Python 3.11, venv และ dependencies ภายในโปรเจกต์ โดยตรึงแพ็กเกจใน `requirements-lock.txt` และซอร์สใน `sources.lock.json` ดาวน์โหลดเฉพาะ checkpoint สำหรับ inference ไม่โหลด training snapshots ทั้ง repository ตัวโมเดลรวม vocoder ประมาณ 8 GB; environment และ cache ใช้พื้นที่เพิ่มอีกหลาย GB

```powershell
# ดาวน์โหลดแยกตัวได้ (ไม่ระบุชื่อจะโหลดทั้งหมด)
.venv\Scripts\python.exe scripts\download_models.py wayu f5 thonburian pythai voxcpm

# สร้าง reference ตั้งต้นเฉพาะโปรไฟล์ที่ยังไม่มี reference (ปิดเว็บก่อน)
.venv\Scripts\python.exe scripts\prepare_voices.py

# เปิดเว็บก่อน แล้วทดสอบสร้างเสียงจริงครบ 5 ตัว
.venv\Scripts\python.exe scripts\smoke_models.py

# ตรวจ API
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

การทดสอบจริงบันทึก WAV และ logs ลง `outputs` และประวัติลง `data/jobs` สามารถฟังได้ในหน้าคลังเสียง การมีไฟล์ WAV และรันสำเร็จไม่ได้รับรองการออกเสียงไทยถูกทุกคำ ให้ตรวจวรรณยุกต์ ชื่อเฉพาะ คำซ้ำ และบทที่ยาวก่อนใช้งาน

## ไฟล์สำคัญ

### ตรวจคำด้วย WER / CER บนเว็บ

สร้างไฟล์เสียงเสร็จแล้ว กด **ตรวจคำด้วย WER** บนไฟล์ล่าสุดหรือในคลังเสียง ใช้ได้กับทั้ง 5 โมเดล ระบบถอดเสียงภาษาไทยในเครื่องด้วย Whisper large-v3-turbo โดยไม่ส่งบทไปใบ้ให้ ASR แล้วแสดง WER, CER, ข้อความที่ถอดได้ และจำนวน/รายการคำต่าง คำที่ไม่พบ และคำที่ ASR พบเพิ่ม ผลตรวจบันทึกใน `data/jobs/<id>.json` ภายใต้ `word_audit` และรายงานดิบใน `outputs/<id>.audit.json` ไม่เขียนทับ WAV การสร้างเสียงกับการตรวจคำใช้คิวประมวลผลเดียวกันเพื่อไม่แย่ง VRAM และคืน VRAM เมื่อจบแต่ละงาน

เครื่องนี้มี ASR พร้อมแล้ว สำหรับติดตั้งใหม่ให้ติดตั้ง `requirements-quality.txt` และดาวน์โหลดโมเดลครั้งเดียวก่อนตรวจแบบ offline:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-quality.txt
.venv\Scripts\python.exe -c "from local_config import ROOT; import whisper; whisper.load_model('turbo',device='cpu',download_root=str(ROOT/'models/asr'))"
```

คะแนนเทียบกับ `prepared_text` ที่ส่งให้โมเดลจริง (งานเก่าที่ไม่มีใช้บทเดิม) ตัดคำไทยด้วย PyThaiNLP `newmm`, ปรับ Unicode, ตัวเลขทั่วไป, ตัวพิมพ์เล็ก และละวรรคตอนทั้งสองฝั่ง CER เทียบ Unicode code points รวมสระ/วรรณยุกต์โดยไม่รวมช่องว่าง คะแนนจาก tokenizer/normalizer ต่างกันเทียบตรงกันไม่ได้ WER ต่ำช่วยคัดกรองการอ่าน แต่ไม่ใช่คะแนนความไพเราะหรือความเหมือนตัวละคร ASR อาจสะกดชื่อเฉพาะ/คำพ้องเสียงผิด วันที่ เบอร์โทร และคำย่ออาจมีวิธีอ่านหลายแบบ จึงต้องเปิดฟังจุดที่ต่างด้วย

- `app.py` — API, โปรไฟล์, queue, ประวัติงาน และการอัปโหลด
- `worker.py` — adapters ทั้ง 5 ตัวและ post-processing
- `audit_worker.py`, `word_audit.py` — ถอดเสียง local และคำนวณ WER/CER พร้อมรายการคำต่าง
- `local_config.py` — model registry, paths, โปรไฟล์ค่าเริ่มต้น
- `web/` — UI ภาษาไทย ไม่มี build step หรือ font/CDN ภายนอก
- `models/` — weights, vocab, vocoder, marker สถานะดาวน์โหลด
- `vendor/` — ซอร์ส upstream ทั้ง 5 repositories
- `data/profiles.json`, `data/references/` — ค่าตัวละครและเสียงอ้างอิง
- `outputs/` — WAV, request snapshots, metrics, logs

หากเพิ่มโมเดลหรือเปลี่ยน checkpoint ให้แก้ adapter ใน `worker.py` และ registry ใน `local_config.py` ปิดเซิร์ฟเวอร์ก่อนแก้โปรไฟล์โดยตรง และเปิดใหม่เพื่อโหลดค่าจากไฟล์

## Offline และเงื่อนไขโมเดล

หลังดาวน์โหลด assets ครบ ตัวสร้างเสียงบังคับ `HF_HUB_OFFLINE=1` และ `TRANSFORMERS_OFFLINE=1` ใช้ไฟล์โมเดลในเครื่อง เว็บ bind เฉพาะ `127.0.0.1` และไม่เปิดให้เข้าจากเครือข่ายภายนอก สคริปต์ดาวน์โหลดเป็นขั้นตอนแยกต่างหากที่ต้องใช้อินเทอร์เน็ต

Wayu weights เป็น **CC BY-NC 4.0** และ Thonburian เป็น **CC BY-NC-SA 4.0**; ผลลัพธ์และ references ตั้งต้นจากโมเดลเหล่านี้ต้องพิจารณาเงื่อนไขต้นทางด้วย หากจะทำ audiobook เชิงพาณิชย์ให้เลือกโมเดลและเสียงอ้างอิงที่มีสิทธิ์เหมาะสม อ่าน model card / license ต้นทางก่อนเผยแพร่ F5 Thai ระบุ CC BY 4.0 และ VoxCPM2 ระบุ Apache 2.0 ส่วน PyThaiTTS เป็นไลบรารีที่มีเงื่อนไข checkpoint แยกต่างหาก
