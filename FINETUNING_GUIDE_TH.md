# การฝึกเสียงไทย 8 ตัวละครจริง — ชุดทดลอง 1 ธันวาคม 2569

เอกสารสำหรับอธิบายกระบวนการและทำซ้ำ รายงานตัวเลขปัจจุบันเปิดที่ http://127.0.0.1:7860/finetuning.html

## อะไรนับเป็น fine-tuning ในงานนี้

โหลดโมเดลที่ฝึกมาก่อน ตรึงน้ำหนักส่วนใหญ่ เพิ่มพารามิเตอร์ LoRA แล้วคำนวณ loss จากข้อมูลเสียงที่ให้มา ทำ backpropagation และใช้ optimizer อัปเดตพารามิเตอร์จริง บันทึก checkpoint ที่นำกลับมาสร้างเสียงได้ การเลือกเสียงอ้างอิงอย่างเดียวเป็น zero-shot/reference cloning ส่วน Pitch, EQ, ความเร็ว, Radio และ Tunnel เป็นการควบคุม inference หรือ DSP ไม่ใช่การฝึกน้ำหนัก

LoRA ใช้ W′ = W + B×A โดย W คงเดิม A/B เรียนรู้ได้ เริ่ม B=0 ผลก่อนฝึกจึงตรงกับฐานเดิม ในงานนี้ฝึกเฉพาะส่วนที่ระบุ ไม่ได้ฝึกทุกน้ำหนักของโมเดล

## ข้อมูลและข้อจำกัด

- ต้นฉบับอยู่ใน `C:/Study/projectจบ/voice_for_clone` เก็บต้นฉบับสำรองและไม่แก้ทับ
- ชุดใหม่ `data/training/voice-refresh-20261201`: 8 บทบาท, 198 train, 29 validation รวมเสียง train ประมาณ 871.94 วินาที / validation 126.04 วินาที ตรวจตัวเลขใน readiness.json
- Wayu ใช้ 197 train เพราะ 1 ท่อนยาวเกิน context; ไม่ตัด phoneme ทิ้งให้ข้อความผิด
- พระเอกเดิมประมาณ 32 วินาที ที่เหลือประมาณ 2–3 นาทีต่อบทบาท ข้อมูลไม่สมดุลและยังน้อย
- ข้อความมาจาก Whisper ASR **ยังไม่ตรวจโดยคนทุกคำ** ต้องตรวจ transcript ให้ตรงเสียงก่อนทำชุดใช้งานจริง
- train/val เป็นคนละท่อนแต่จาก recording เดียวกัน ไม่ใช่ independent recording holdout จึงอาจให้คะแนนดีเกินการใช้งานจริง
- ไม่นำไฟล์นางเอกแนวหวานที่ขอเว้นมาใช้

## สิ่งที่ฝึกของแต่ละโมเดล

| โมเดล | พารามิเตอร์ที่ฝึก | Loss | คงส่วนใดไว้ |
|---|---|---|---|
| VoxCPM 2 | Native DiT LoRA rank 8 / alpha 8, 835,584 parameters | Native trainer objective | LM, projection และ VAE ไม่ฝึก |
| F5 Thai | attention Q/K/V LoRA rank 4, 540,672 parameters | Native conditional flow matching MSE | โมเดล classic ส่วนอื่นและ vocoder |
| Thonburian | attention Q/K/V LoRA rank 4, 540,672 parameters | Native conditional flow matching MSE | F5 v1 ส่วนอื่นและ vocoder |
| Wayu | decoder AdaIN LoRA rank 4 + 8×128 learned speaker offsets, รวม 180,304 parameters | 2-resolution log-mel L1 + offset regularization | G2P, text encoder, duration/F0/noise predictor |
| PyThai/MakHam | decoder เดิมจาก ONNX, AdaIN LoRA + offsets เช่น Wayu | objective เช่น Wayu | G2P และ text/prosody เดิม |

PyThaiTTS ที่ติดตั้งมี ONNX ไม่ใช่ checkpoint ฝึกโดยตรง จึงกู้ **decoder ของ MakHam เดิมครบ 421 tensors** จาก initializer/Conv/Identity ของ ONNX เข้าสถาปัตยกรรม decoder ที่ตรงกัน โหลดแบบ strict จากนั้นฝึกใน PyTorch และรวม B×A กลับสำเนา ONNX ไม่ใช่นำ Wayu มาแทน MakHam ไฟล์ Wayu ใช้เป็นแม่แบบโครงสร้างก่อนแทนค่าน้ำหนัก decoder ทั้งหมดด้วยต้นฉบับ MakHam

Wayu/PyThai เป็น trainer ส่วน decoder ที่พัฒนาเพิ่ม ไม่ใช่ native clone API สามารถเรียนรู้โทน/ลักษณะ acoustic บางส่วน แต่ไม่แก้การทำนายการออกเสียงและจังหวะที่ถูกตรึงโดยตรง

## ตั้งค่าฝึก

- ทั้งห้าทดลอง 198 optimizer updates, batch 1, AdamW, weight decay 0.01, gradient clipping 1.0
- F5/Thon: learning rate 0.00005, frozen backbone BF16, LoRA FP32, native gradient checkpointing; validation ใช้ seed/mask/noise เดียวกันก่อน–หลัง
- Vox: learning rate 0.00005, warmup 10, DiT LoRA FP32, frozen LM BF16, VAE FP32; ใช้ trainer upstream และปิดเฉพาะสร้างตัวอย่างระหว่าง validation เพื่อประหยัด VRAM
- Wayu/PyThai: learning rate 0.0001, FP32 decoder, rank 4; log-mel 80 bands FFT 512/1024, hop FFT/4, interpolate แกนเวลา mel ให้เทียบกับ target ได้, offset penalty 0.01
- การ interpolate mel ช่วยเรียนรู้ timbre โดยไม่ลงโทษ phase/duration ที่ไม่ตรง แต่ก็ไม่ใช่การฝึก alignment หรือจังหวะเต็มระบบ

## คำสั่งทำซ้ำ (PowerShell ที่โฟลเดอร์โปรเจกต์)

หยุดงานสร้างเสียง/ตรวจคำระหว่างฝึกเพื่อไม่แย่ง GPU สำรองข้อมูลและใช้ชื่อ experiment ใหม่เมื่อเปลี่ยนรอบ ไม่เขียนทับ checkpoint ที่ฝึกเสร็จ

```powershell
$env:PYTHONIOENCODING='utf-8'
# เตรียมครบ 8 บทบาทจากชุดเดิม 7 + พระเอก
.venv/Scripts/python.exe scripts/prepare_eight_voice_training.py
# F5/Thon ใช้เสียง+ข้อความเข้าถึง native CFM training loss
.venv/Scripts/python.exe scripts/train_flow_adapters.py f5 --steps 198
.venv/Scripts/python.exe scripts/train_flow_adapters.py thonburian --steps 198
# สกัด feature ด้วย backbone เดิมที่ตรึงไว้ ก่อนฝึก decoder
.venv/Scripts/python.exe scripts/prepare_kokoro_features.py wayu
.venv/Scripts/python.exe scripts/prepare_kokoro_features.py pythai
.venv/Scripts/python.exe scripts/train_kokoro_adapters.py wayu --steps 198
.venv/Scripts/python.exe scripts/train_kokoro_adapters.py pythai --steps 198
.venv/Scripts/python.exe scripts/export_tuned_makham.py
# --allow-asr-draft เป็นการระบุชัดว่ารอบนี้ทดลองจาก transcript ที่ยังไม่ตรวจคน
.venv/Scripts/python.exe scripts/train_voice_adapter.py --allow-asr-draft --experiment voxcpm-20261201 --dataset voice-refresh-20261201 --steps 198
```

ตัวฝึก F5/Thon/Wayu/PyThai ผูกกับชื่อรอบนี้และป้องกันเขียนทับ ต้องเปลี่ยนชื่อ output รอบใหม่ใน script พร้อม allowlist ใน model_tuning.py ก่อนทดลองรอบถัดไป `--preflight` ใช้ทดสอบ gradient เพียง 2 updates ไม่ใช่รอบฝึกที่แสดงในเว็บ

## ตรวจหลักฐานและโหลดใช้งาน

1. `models/adapters/{engine}-20261201/run-status.json`: completed, จำนวน updates/พารามิเตอร์, peak VRAM, checkpoint และ SHA-256
2. `metrics.jsonl`: loss/gradient norm ระหว่างอัปเดต ตรวจว่าเป็น finite และเกิดการเรียนรู้
3. `adapter.safetensors` หรือ Vox `step_0000198/lora_weights.safetensors`: น้ำหนักเรียนรู้จริง
4. Wayu/PyThai มี `speaker-offsets.safetensors`; PyThai มี `model.onnx` สำเนาที่ merge แล้วและ voicepacks 8 บทบาท
5. worker โหลดน้ำหนักที่ allowlist เท่านั้นและตรวจ checksum; ตัวเลือกใหม่แสดงเมื่อ training completed และไฟล์ครบ
6. หน้า Studio → ตัวละคร → โมเดล → แท็บโมเดล → น้ำหนัก “ฝึกเพิ่ม · 8 ตัวละคร (ทดลอง)” → สร้างเสียง บันทึกค่าตัวละครได้ ย้อน “โมเดลเดิม” ได้

## ประเมินผลจริงและใช้พูดนำเสนอ

การทดสอบรอบนี้ตั้งเป้า 8 บทใหม่ × 5 โมเดล × เดิม/ฝึกเพิ่ม = 80 คลิป ใช้ reference, seed, sampler เดียวกันในแต่ละคู่ ปิด effect/tone และ speed=1 สคริปต์ตรวจว่าบททดสอบไม่ตรงข้อความใน train/val ทุกคลิปเก็บอยู่ในคลังเสียงและผลรวมใน `data/training/evaluation-20261201.json`

```powershell
# ทำทีละ engine / variant เพื่อไม่โหลดหลายโมเดลแย่ง GPU
.venv/Scripts/python.exe scripts/evaluate_five_tuned_models.py --engine f5 --variant base
.venv/Scripts/python.exe scripts/evaluate_five_tuned_models.py --engine f5 --variant finetuned-20261201
# ทำซ้ำ wayu, pythai, thonburian, voxcpm ทั้งสอง variant
.venv/Scripts/python.exe scripts/evaluate_five_tuned_models.py --audit
```

WER=(แทนที่+ลบ+เพิ่ม)/จำนวนคำอ้างอิง; CER ใช้ตัวอักษร ไทยต้องระบุการตัดคำ ดู normalizer/tokenizer ใน word_audit.py ใช้ Whisper local แบบไม่ส่งบทเฉลยเป็น initial_prompt ทั้งสองตัววัดความตรงคำ ไม่วัดความเหมือน/อารมณ์ และมี ASR error ได้

สิ่งที่พูดได้เมื่อ status completed: “เราอัปเดตพารามิเตอร์จริงด้วยข้อมูล 8 บทบาท และมี checkpoint/gradient/loss/checksum ตรวจสอบได้”

สิ่งที่ต้องวัดเพิ่มก่อนสรุป: “เสียงดีขึ้น” ต้องมี A/B ฟังแบบสุ่มไม่บอกโมเดล, MOS/ความเหมือนหลายคน, หลายบท และ recording holdout ห้ามใช้ loss ลดอย่างเดียวอ้างว่าโมเดลอ่านไทยหรือแสดงอารมณ์ดีขึ้นทุกตัว หาก WER แย่ลงต้องรายงานและคงตัวเดิมเป็นค่าตั้งต้น

แผนรอบต่อไป: ตรวจคำกำกับ → เพิ่มข้อมูลสมดุลทุกวัย → แยก independent test → ทดลอง LR/epochs ทีละปัจจัย → เลือก checkpoint ด้วย validation → เปิด test เพียงครั้งสุดท้าย → รายงาน mean/ความแปรปรวนและผลผู้ฟัง

## เอกสารต้นทาง

- LoRA: https://arxiv.org/abs/2106.09685
- VoxCPM: https://voxcpm.readthedocs.io/en/latest/finetuning/finetune.html
- F5-TTS: https://github.com/SWivid/F5-TTS
- Thonburian: https://huggingface.co/biodatlab/ThonburianTTS
- Wayu: https://huggingface.co/wayu-ai/wayu-paxa-tts-edge
- MakHam: https://github.com/wannaphong/MakHamTTS

## ผล ASR ที่วัดได้ในรอบนี้ (8 บทต่อฝั่ง)

| โมเดล | WER เดิม → ฝึกเพิ่ม | CER เดิม → ฝึกเพิ่ม |
|---|---|---|
| wayu | 18.64% → 14.73% | 6.92% → 4.57% |
| pythai | 10.76% → 12.43% | 4.22% → 4.67% |
| f5 | 17.26% → 20.60% | 5.51% → 6.37% |
| thonburian | 21.86% → 21.76% | 9.84% → 10.81% |
| voxcpm | 11.60% → 14.34% | 3.72% → 4.80% |

Wayu ดีขึ้นในตัววัดความตรงคำของชุดเล็กนี้; PyThai/F5/Vox แย่ลง; Thon WER ต่างน้อยมากและ CER แย่ลง ยังไม่มีหลักฐานด้าน MOS/ความเหมือน โมเดลใหม่จึงเป็น experimental และไม่ตั้งเป็นค่าเริ่มต้น การเรียนรู้น้ำหนักสำเร็จไม่เท่ากับปรับคุณภาพสำเร็จ
