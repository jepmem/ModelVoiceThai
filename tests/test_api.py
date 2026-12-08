import io
import unittest
from unittest.mock import patch
import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient
import app as server

class ApiTests(unittest.TestCase):
    def test_repetition_preview_and_generation_keep_original_and_spoken_text(self):
        source='พี่ฮะๆ พี่มาทำอะไรหรอ ฮะ';spoken='พี่ฮะ พี่ฮะ พี่มาทำอะไรหรอ ฮะ'
        for model in ('wayu','pythai','f5','thonburian','voxcpm'):
            preview=self.client.post('/api/script-preview',json=dict(text=source,model=model))
            self.assertEqual(preview.status_code,200)
            self.assertEqual(preview.json()['text'],spoken)
        profile=dict(server.find_profile('boy'),pronunciation='',model_pronunciation={})
        with patch.object(server,'find_profile',return_value=profile),patch.object(server,'write_json'), \
             patch.object(server.pool,'submit'),patch.dict(server.jobs,{},clear=True):
            response=self.client.post('/api/generate',json=dict(profile_id='boy',models=['wayu','pythai','f5','thonburian','voxcpm'],text=source))
        self.assertEqual(response.status_code,202)
        for job in response.json():
            self.assertEqual(job['text'],source)
            self.assertEqual(job['char_count'],len(source))
            self.assertEqual(job['prepared_text'],spoken)

    def setUp(self):
        self.client=TestClient(server.app)

    def test_profiles_and_catalog(self):
        response=self.client.get('/api/state')
        self.assertEqual(response.status_code,200)
        self.assertEqual(len(response.json()['profiles']),8)
        self.assertEqual(len(response.json()['models']),5)

    def test_health_identifies_local_studio_without_loading_models(self):
        response=self.client.get('/api/health')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json(),dict(app='kickl-local-voice',status='ok'))

    def test_reference_stream_supports_browser_metadata_and_seeking(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'data/references').mkdir(parents=True)
            path=root/'data/references'/ 'hero-test.wav'
            sf.write(path,.1*np.sin(2*np.pi*220*np.arange(72000)/24000),24000)
            with patch.object(server,'ROOT',root):
                full=self.client.get('/references/hero-test.wav')
                partial=self.client.get('/references/hero-test.wav',headers={'Range':'bytes=0-99'})
            self.assertEqual(full.status_code,200)
            self.assertEqual(full.headers['content-type'],'audio/wav')
            self.assertEqual(full.content[:4],b'RIFF')
            self.assertEqual(partial.status_code,206)
            self.assertEqual(partial.content,full.content[:100])
            self.assertTrue(partial.headers['content-range'].startswith('bytes 0-99/'))

    def test_validation_rejects_invalid_request(self):
        for body in [dict(profile_id='hero',models=['wayu'],text='English only'),
                     dict(profile_id='hero',models=['unknown'],text='สวัสดี'),
                     dict(profile_id='hero',models=[],text='สวัสดี')]:
            self.assertEqual(self.client.post('/api/generate',json=body).status_code,422)

    def test_cross_origin_mutation_rejected(self):
        response=self.client.post('/api/generate',json={},headers={'Origin':'https://example.com'})
        self.assertEqual(response.status_code,403)

    def test_host_header_rejected(self):
        self.assertEqual(self.client.get('/api/state',headers={'Host':'evil.example'}).status_code,403)

    def test_upload_rejects_silent_or_short_audio(self):
        stream=io.BytesIO();sf.write(stream,np.zeros(8000),16000,format='WAV');stream.seek(0)
        response=self.client.post('/api/profiles/hero/reference',files={'file':('test.wav',stream,'audio/wav')})
        self.assertEqual(response.status_code,422)

    def test_output_endpoint_never_exposes_logs(self):
        self.assertEqual(self.client.get('/outputs/config.json').status_code,404)

    def test_reference_required_before_enqueue(self):
        profile=dict(server.find_profile('hero'),reference=None)
        with patch.object(server,'find_profile',return_value=profile):
            response=self.client.post('/api/generate',json=dict(profile_id='hero',models=['wayu','f5'],text='สวัสดีครับ'))
        self.assertEqual(response.status_code,422)

    def test_preview_shows_spoken_aliases_without_changing_original(self):
        response=self.client.post('/api/script-preview',json=dict(text='คีรินมี 12 เล่ม',model='voxcpm',pronunciation='คีริน=คี ริน',normalize_numbers=True))
        self.assertEqual(response.status_code,200)
        self.assertIn('คี รินมี สิบสอง เล่ม',response.json()['text'])

    def test_invalid_effect_and_pronunciation_are_rejected(self):
        self.assertEqual(self.client.post('/api/script-preview',json=dict(text='สวัสดี',model='voxcpm',pronunciation='ไม่มีเครื่องหมาย')).status_code,422)
        self.assertEqual(self.client.post('/api/jobs/missing/effects',json=dict(effect='unknown')).status_code,422)

    def test_effect_preview_preserves_original_audio(self):
        import tempfile
        from pathlib import Path
        jid='f'*32
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'outputs').mkdir()
            path=root/'outputs'/f'{jid}.wav'
            sf.write(path,.1*np.sin(2*np.pi*700*np.arange(24000)/24000),24000)
            original=path.read_bytes()
            with patch.object(server,'ROOT',root),patch.dict(server.jobs,{jid:dict(status='completed',audio=f'/outputs/{jid}.wav')}):
                response=self.client.post(f'/api/jobs/{jid}/effects',json=dict(effect='tunnel',strength=.5))
            self.assertEqual(response.status_code,200)
            self.assertGreater(response.json()['duration'],1)
            self.assertEqual(original,path.read_bytes())

    def test_reference_upload_replaces_old_import_metadata_and_review(self):
        import tempfile
        from pathlib import Path
        profile=dict(server.find_profile('hero'),reference_reviewed=True,
                     reference_metadata=dict(source_filename='old.mp3'))
        stream=io.BytesIO()
        sf.write(stream,.1*np.sin(2*np.pi*220*np.arange(72000)/24000),24000,format='WAV')
        stream.seek(0)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'data/references').mkdir(parents=True)
            with patch.object(server,'ROOT',root),patch.object(server,'find_profile',return_value=profile),patch.object(server,'persist_profiles'):
                response=self.client.post('/api/profiles/hero/reference',files={'file':('new.wav',stream,'audio/wav')})
        self.assertEqual(response.status_code,200)
        p=response.json()
        self.assertFalse(p['reference_reviewed'])
        self.assertEqual(p['reference_text'],'')
        self.assertNotIn('reference_metadata',p)
        self.assertIn('new.wav',p['reference_source'])

    def test_saving_transcript_preserves_attached_recording(self):
        profile=dict(server.find_profile('hero'),reference='user-reference.wav',
                     reference_metadata=dict(source_filename='พระเอก.mp3'))
        body=dict(profile,reference_text='ข้อความที่แก้แล้ว',reference_reviewed=True)
        with patch.object(server,'find_profile',return_value=profile),patch.object(server,'persist_profiles'):
            response=self.client.put('/api/profiles/hero',json=body)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['reference'],'user-reference.wav')
        self.assertTrue(response.json()['reference_reviewed'])
        self.assertEqual(response.json()['reference_metadata']['source_filename'],'พระเอก.mp3')

    def test_clone_library_keeps_character_after_replacing_imported_reference(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'data/references').mkdir(parents=True)
            (root/'data/clone-import.json').write_text('{}',encoding='utf-8')
            sf.write(root/'data/references/new.wav',np.ones(72000,dtype=np.float32)*.1,24000)
            profile=dict(id='hero',name='ตัวเอกชาย',reference='new.wav',reference_source='อัปโหลดเอง · new.wav',reference_text='ข้อความใหม่')
            with patch.object(server,'ROOT',root),patch.object(server,'profiles',[profile]):
                response=self.client.get('/api/clone-library')
        self.assertEqual(response.status_code,200)
        voices=response.json()['voices']
        self.assertEqual(len(voices),1)
        self.assertEqual(voices[0]['reference'],'new.wav')
        self.assertEqual(voices[0]['metadata']['duration'],3)

    def test_per_model_controls_are_validated_and_enqueued_as_displayed(self):
        profile=dict(server.find_profile('hero'),quality_mode='studio',reference='hero.wav',reference_text='เสียงต้นแบบ',
                     model_settings={'f5':{'cfg':1.6,'steps':40},'thonburian':{'cfg':2.2,'steps':48},'voxcpm':{'cfg':2.4,'steps':20}})
        with patch.object(server,'find_profile',return_value=profile),patch.object(server,'write_json'),patch.object(server.pool,'submit'),patch.dict(server.jobs,{},clear=True):
            response=self.client.post('/api/generate',json=dict(profile_id='hero',models=['f5','thonburian','voxcpm'],text='บทใหม่สำหรับทดสอบ'))
        self.assertEqual(response.status_code,202)
        jobs={j['model']:j for j in response.json()}
        for model,expected in profile['model_settings'].items():
            self.assertEqual(jobs[model]['settings']['cfg'],expected['cfg'])
            self.assertEqual(jobs[model]['settings']['steps'],expected['steps'])
        self.assertEqual(jobs['voxcpm']['settings']['mode'],'clone')
        for invalid in ({'wayu':{'cfg':2,'steps':16}},{'f5':{'cfg':2,'steps':99}}):
            response=self.client.put('/api/profiles/hero',json=dict(profile,model_settings=invalid))
            self.assertEqual(response.status_code,422)

    def test_tone_controls_are_validated_before_saving(self):
        profile=dict(server.find_profile('hero'),brightness=7)
        self.assertEqual(self.client.put('/api/profiles/hero',json=profile).status_code,422)

    def test_per_model_pronunciation_is_validated_and_applied_to_only_that_engine(self):
        profile=dict(server.find_profile('hero'),model_pronunciation={'f5':'หนทาง=หน ทาง'})
        with patch.object(server,'find_profile',return_value=profile),patch.object(server,'write_json'), \
             patch.object(server.pool,'submit'),patch.dict(server.jobs,{},clear=True):
            response=self.client.post('/api/generate',json=dict(profile_id='hero',models=['f5','voxcpm'],text='หนทางข้างหน้า'))
        self.assertEqual(response.status_code,202)
        items={j['model']:j for j in response.json()}
        self.assertIn('หน ทาง',items['f5']['prepared_text'])
        self.assertNotIn('หน ทาง',items['voxcpm']['prepared_text'])
        for rules in ({'unknown':'คำ=อ่าน'},{'f5':'ไม่มีเครื่องหมาย'}):
            self.assertEqual(self.client.put('/api/profiles/hero',json=dict(profile,model_pronunciation=rules)).status_code,422)
        profile.update(brightness=0,warmth=-7)
        self.assertEqual(self.client.put('/api/profiles/hero',json=profile).status_code,422)

if __name__=='__main__':unittest.main()
