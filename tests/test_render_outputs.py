import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import app as server
import render_outputs

class RenderOutputTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.folder=self.root/'output_render';self.folder.mkdir()
        self.audio=b'ID3'+bytes(range(128))*4
        self.path=self.folder/'sample.mp3';self.path.write_bytes(self.audio)
        self.row=dict(model='f5',mode='original',profile_id='hero',path='output_render/sample.mp3',
          mp3_sha256='a'*64,duration=4.9,export_loudness=dict(after_lufs=-18.2))
        self.save([self.row])
        self.patcher=patch.object(render_outputs,'ROOT',self.root);self.patcher.start();self.addCleanup(self.patcher.stop)
        self.client=TestClient(server.app)
    def save(self,rows):
        (self.folder/'manifest.json').write_text(json.dumps(dict(text='บททดสอบ',files=rows)),encoding='utf-8')
    def test_catalog_has_five_models_three_modes_and_actual_volume(self):
        response=self.client.get('/api/render-outputs');self.assertEqual(response.status_code,200)
        data=response.json();self.assertEqual((data['total'],data['expected_total']),(1,120))
        self.assertEqual(len(data['models']),5);self.assertEqual(len(data['characters']),8)
        self.assertEqual([m['id'] for m in data['modes']],['original','zero-shot','lora'])
        self.assertEqual(data['files'][0]['loudness_lufs'],-18.2)
        self.assertIn('v='+'a'*16,data['files'][0]['audio'])
    def test_stream_serves_manifest_mp3_and_supports_seeking(self):
        url='/render-outputs/f5/original/hero.mp3'
        response=self.client.get(url);self.assertEqual(response.status_code,200)
        self.assertEqual(response.content,self.audio);self.assertEqual(response.headers['content-type'],'audio/mpeg')
        self.assertIn('inline',response.headers['content-disposition'])
        partial=self.client.get(url,headers={'Range':'bytes=20-99'})
        self.assertEqual(partial.status_code,206);self.assertEqual(partial.content,self.audio[20:100])
    def test_invalid_and_missing_files_cannot_be_streamed(self):
        for url in ['/render-outputs/unknown/original/hero.mp3','/render-outputs/f5/fake/hero.mp3',
                    '/render-outputs/f5/original/missing.mp3','/render-outputs/f5/original/heroine.mp3']:
            self.assertEqual(self.client.get(url).status_code,404)
        self.path.unlink();self.assertEqual(self.client.get('/api/render-outputs').json()['total'],0)
    def test_manifest_cannot_expose_other_project_files(self):
        (self.root/'secret.mp3').write_bytes(b'secret')
        self.save([dict(self.row,path='secret.mp3'),dict(self.row,profile_id='heroine',path='../secret.mp3')])
        self.assertEqual(self.client.get('/api/render-outputs').json()['total'],0)
        self.assertEqual(self.client.get('/render-outputs/f5/original/hero.mp3').status_code,404)
    def test_empty_or_broken_manifest_is_a_readable_empty_catalog(self):
        (self.folder/'manifest.json').write_text('broken',encoding='utf-8')
        self.assertEqual(self.client.get('/api/render-outputs').json()['total'],0)
    def test_duplicate_manifest_entries_do_not_inflate_count(self):
        self.save([self.row,self.row]);self.assertEqual(self.client.get('/api/render-outputs').json()['total'],1)

    def audit(self,digest='a'*64,percent=4.76,errors=1):
        result=dict(path=self.row['path'],mp3_sha256=digest,model='f5',mode='original',profile_id='hero',character='พระเอก',
          expected='ข้อความต้นฉบับ',transcript='ข้อความที่ได้',wer_percent=percent,errors=errors,reference_words=21,
          substitutions=1,deletions=0,insertions=errors-1,result=dict(word=dict(alignment=[dict(type='substitute',expected='เดิม',heard='ใหม่')])) )
        (self.folder/'wer_report.json').write_text(json.dumps(dict(files=[result],model='openai-whisper / large-v3-turbo')),encoding='utf-8')
    def test_wer_counts_and_detail_are_bound_to_current_mp3_hash(self):
        self.audit()
        data=self.client.get('/api/render-outputs').json();self.assertEqual(data['wer_completed'],1)
        w=data['files'][0]['wer'];self.assertEqual((w['wer_percent'],w['errors'],w['reference_words']),(4.76,1,21))
        detail=self.client.get('/api/render-outputs/wer/f5/original/hero')
        self.assertEqual(detail.status_code,200);self.assertEqual(detail.json()['result']['word']['alignment'][0]['type'],'substitute')
        self.audit(digest='b'*64)
        self.assertIsNone(self.client.get('/api/render-outputs').json()['files'][0]['wer'])
        self.assertEqual(self.client.get('/api/render-outputs/wer/f5/original/hero').status_code,404)
    def test_missing_wer_is_not_presented_as_zero_errors(self):
        self.assertIsNone(self.client.get('/api/render-outputs').json()['files'][0]['wer'])
        self.assertEqual(self.client.get('/api/render-outputs/wer/f5/original/hero').status_code,404)
    def test_wer_over_100_percent_is_not_clamped(self):
        self.audit(percent=142.86,errors=30)
        self.assertEqual(self.client.get('/api/render-outputs').json()['files'][0]['wer']['wer_percent'],142.86)

    def test_manual_transcript_recalculates_wer_and_preserves_raw_asr(self):
        self.audit(percent=9.52,errors=2)
        audit_path=self.folder/'wer_report.json';raw_before=audit_path.read_bytes()
        url='/api/render-outputs/wer/f5/original/hero'
        result=self.client.patch(url,json=dict(mp3_sha256='a'*64,transcript='ข้อความต้นฉบับ'))
        self.assertEqual(result.status_code,200);data=result.json()
        self.assertTrue(data['reviewed']);self.assertEqual(data['wer_percent'],0)
        self.assertEqual(data['asr_wer_percent'],9.52);self.assertEqual(data['asr_transcript'],'ข้อความที่ได้')
        self.assertEqual(audit_path.read_bytes(),raw_before)
        card=self.client.get('/api/render-outputs').json()['files'][0]['wer']
        self.assertTrue(card['reviewed']);self.assertEqual(card['errors'],0)
        restored=self.client.patch(url,json=dict(mp3_sha256='a'*64,transcript=None)).json()
        self.assertFalse(restored['reviewed']);self.assertEqual(restored['wer_percent'],9.52)
    def test_manual_review_rejects_stale_hash_and_blank_transcript(self):
        self.audit();url='/api/render-outputs/wer/f5/original/hero'
        self.assertEqual(self.client.patch(url,json=dict(mp3_sha256='b'*64,transcript='ถูกต้อง')).status_code,409)
        self.assertEqual(self.client.patch(url,json=dict(mp3_sha256='a'*64,transcript='   ')).status_code,422)
        self.assertFalse((self.folder/'wer_reviews.json').exists())
    def test_manual_review_never_applies_to_new_audio_version(self):
        self.audit();url='/api/render-outputs/wer/f5/original/hero'
        self.client.patch(url,json=dict(mp3_sha256='a'*64,transcript='ข้อความต้นฉบับ'))
        self.save([dict(self.row,mp3_sha256='b'*64)]);self.audit(digest='b'*64,percent=4.76)
        data=self.client.get(url).json();self.assertFalse(data['reviewed']);self.assertEqual(data['wer_percent'],4.76)
    def test_manual_review_requires_existing_audio_and_asr(self):
        body=dict(mp3_sha256='a'*64,transcript='ถูกต้อง')
        self.assertEqual(self.client.patch('/api/render-outputs/wer/f5/original/hero',json=body).status_code,404)
        self.audit()
        self.assertEqual(self.client.patch('/api/render-outputs/wer/f5/original/unknown',json=body).status_code,404)

    def test_asr_selector_keeps_independent_transcripts_and_scores(self):
        self.audit(percent=9.52,errors=2)
        data=json.loads((self.folder/'wer_report.json').read_text('utf-8'))
        thai=dict(data['files'][0],transcript='ข้อความต้นฉบับ',wer_percent=0,errors=0,substitutions=0,insertions=0)
        (self.folder/'wer_report_thai_large_v3.json').write_text(json.dumps(dict(
          model='biodatlab/whisper-th-large-v3-combined',completed=1,files=[thai])),encoding='utf-8')
        turbo=self.client.get('/api/render-outputs?asr=turbo').json()
        selected=self.client.get('/api/render-outputs?asr=thai-large-v3').json()
        self.assertEqual(turbo['files'][0]['wer']['wer_percent'],9.52)
        self.assertEqual(selected['files'][0]['wer']['wer_percent'],0)
        self.assertEqual(selected['selected_asr'],'thai-large-v3')
        detail=self.client.get('/api/render-outputs/wer/f5/original/hero?asr=thai-large-v3').json()
        self.assertEqual(detail['asr_model'],'biodatlab/whisper-th-large-v3-combined')
        self.assertEqual(detail['asr_transcript'],'ข้อความต้นฉบับ')
        self.assertEqual(self.client.get('/api/render-outputs').json()['selected_asr'],'turbo')
    def test_unknown_asr_does_not_become_a_filesystem_path(self):
        self.audit()
        self.assertEqual(self.client.get('/api/render-outputs?asr=../../secret').status_code,422)
        self.assertEqual(self.client.get('/api/render-outputs/wer/f5/original/hero?asr=unknown').status_code,422)

if __name__=='__main__':unittest.main()
