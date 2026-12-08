# Deploy หน้าเว็บบน Vercel

Repository นี้ประกอบด้วยหน้าเว็บ `web/` และ Python backend สำหรับรันโมเดลเสียง
การตั้งค่า `vercel.json` จะเผยแพร่ **เฉพาะหน้าเว็บ** โดยไม่ติดตั้ง PyTorch หรือรัน `app.py` บน Vercel

## เชื่อม GitHub กับ Vercel

1. ใน Vercel เลือก **Add New → Project** แล้ว Import `jepmem/ModelVoiceThai`
2. ตั้ง **Root Directory** เป็นราก repository (`./`)
3. Framework Preset: **Other**
4. ใช้ค่าจาก `vercel.json`: ไม่ต้องมี Install Command หรือ Build Command และ Output Directory เป็น `web`
5. กด **Deploy**

อย่าตั้ง Root Directory เป็น `web` เพราะจะไม่พบ `vercel.json` ที่ราก repository
เมื่อเชื่อมแล้ว การ push branch `main` ครั้งต่อไปจะเป็นแหล่งโค้ดสำหรับ deployment ของ Vercel

## สถานะการสร้างเสียงบนคลาวด์

**ยังไม่ได้เชื่อม Modal ในเวอร์ชันนี้** หน้าเว็บเปิดฟังเสียง Output 120 ไฟล์ และคลังเสียงที่เผยแพร่ไว้ 363 รายการได้ทันที รวมถึงค้นหา กรอง ฟังเทียบ ดาวน์โหลด และดูผล WER ที่ตรวจไว้แล้ว โดยไม่เรียก inference API

ไฟล์สำหรับแสดงผลอยู่ใน `web/published/` หน้าเว็บบน Vercel โหลดข้อมูลชุดนี้แบบอ่านอย่างเดียว ส่วน localhost ยังใช้ backend จริงตามเดิม ทดสอบโหมดอ่านอย่างเดียวในเครื่องได้ที่ `http://127.0.0.1:7860/?static=1#exports`

ไฟล์ Output เป็น MP3 เดิมที่ตรวจ hash แล้ว ส่วนคลังเสียงแปลงจาก WAV เป็น MP3 128 kbps สำหรับส่งผ่านเว็บ จึงไม่มีการสร้างเสียงใหม่หรือแก้ไฟล์ต้นฉบับ ผล WER ในคลังเป็นผลเดิมที่ตรวจจาก WAV ก่อนแปลง การเปลี่ยนตัวเลือก ASR ในหน้า Output เป็นการดูผลตรวจที่บันทึกไว้ ไม่ได้รัน ASR ใหม่บน Vercel

สร้างหรืออัปเดตชุดเผยแพร่จากเครื่องที่มีข้อมูลจริงด้วย:

```powershell
.venv\Scripts\python.exe scripts\publish_static_library.py
```

จากนั้นตรวจรายการ `web/published/` ก่อน commit/push เพราะไฟล์ในโฟลเดอร์นี้จะเผยแพร่ต่อสาธารณะผ่านเว็บไซต์ สคริปต์คัดลอกเฉพาะเสียงสังเคราะห์และ metadata ที่กำหนด ไม่คัดลอกเสียงต้นฉบับ เสียงอ้างอิง หรือ checkpoint

ปุ่มสร้างเสียงใหม่ การอัปโหลด การบันทึกค่า การใส่เอฟเฟกต์ใหม่ และการแก้ transcript/WER ยังต้องใช้ Python backend
การ deploy หน้าเว็บสำเร็จไม่ได้หมายความว่าโมเดลทั้ง 5 ถูก deploy แล้ว

หน้าเว็บเรียก backend ผ่านเส้นทางเดียวกับเว็บไซต์ เช่น `/api/state`, `/api/generate`, `/api/library`
รวมถึง URL ไฟล์เสียงที่ backend ส่งกลับมา การเชื่อม Modal ต้องทำให้เส้นทางเหล่านี้ไปถึง backend ที่รันบนคลาวด์

งานที่ต้องทำก่อนเปิดสร้างเสียงผ่านอินเทอร์เน็ต:

- จัด environment Linux/GPU บน Modal ให้รองรับ dependencies และตัวเรียกโมเดลทั้ง 5
- ย้าย checkpoint, LoRA, reference และข้อมูลที่ต้องใช้ไป persistent storage โดยแยกจาก GitHub
- ปรับตัวเรียก Python/FFmpeg และตำแหน่ง executable ที่ผูกกับ Windows ให้รองรับ Linux
- ปรับ middleware `local_only` ซึ่งปัจจุบันรับเฉพาะ localhost ให้รองรับโดเมนที่กำหนด พร้อมระบบยืนยันตัวตนและสิทธิ์การใช้งาน
- เชื่อม API และการส่งไฟล์เสียงกับโดเมน Vercel แล้วทดสอบการสร้างเสียง การรอคิว การอัปโหลด และ WER จริง

ห้ามนำ `app.py` ปัจจุบันไปเปิด public โดยลบการตรวจ localhost อย่างเดียว เพราะยังไม่มีระบบบัญชีหรือสิทธิ์สำหรับผู้ใช้อินเทอร์เน็ต
อย่าใส่ Modal token, GitHub token หรือ secret ใน JavaScript หรือ Git

## ไฟล์ที่ไม่อัปโหลดเข้า Git

`.venv/`, `.cache/`, `models/`, `vendor/`, `data/`, `outputs/`, `output_render/`, `artifacts/`, ไฟล์เสียงและไฟล์ checkpoint ถูกยกเว้นด้วย `.gitignore`
ข้อมูลเหล่านี้ยังอยู่บนเครื่องเดิม ไม่ถูกลบ ข้อยกเว้นคือเสียงสังเคราะห์ที่คัดลอกไว้ใน `web/published/audio/` สำหรับฟังบนเว็บ การ clone repository ยังไม่มีเสียงต้นฉบับ ไฟล์อ้างอิง หรือน้ำหนัก LoRA สำหรับรันโมเดล

สำหรับรันบน Windows เครื่องอื่น ให้ทำตามขั้นตอนติดตั้งใน `README.md` และเตรียมไฟล์เสียง/น้ำหนักเพิ่มเติมเอง

เอกสาร: [Vercel Project Configuration](https://vercel.com/docs/project-configuration)
