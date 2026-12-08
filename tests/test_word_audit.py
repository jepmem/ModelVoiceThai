import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from fastapi.testclient import TestClient
import app as server
from word_audit import align_tokens, compare_transcript


class WordMetricTests(unittest.TestCase):
    def test_maiyamok_counts_missing_repeat_instead_of_ignoring_the_mark(self):
        correct=compare_transcript('พี่ฮะๆ พี่มาทำอะไรหรอ ฮะ','พี่ฮะ พี่ฮะ พี่มาทำอะไรหรอ ฮะ')
        self.assertEqual(correct['cer'],0)
        self.assertEqual(correct['wer'],0)
        missing=compare_transcript('พี่ฮะๆ พี่มาทำอะไรหรอ ฮะ','พี่ฮะ พี่มาทำอะไรหรอ ฮะ')
        self.assertGreater(missing['cer'],0)
        self.assertGreater(missing['word']['deletions'],0)
        self.assertEqual(correct['normalizer'],'thai-nfc-numbers-maiyamok-spacing-v3')

    def test_thai_spacing_is_not_a_word_error(self):
        for heard in ('ไม่ว่า หนทาง ข้างหน้า','ไม่ว่าหน ทางข้างหน้า','ไม่ว่าหนทางข้างหน้า'):
            result=compare_transcript('ไม่ว่าหนทางข้างหน้า',heard)
            self.assertEqual(result['wer'],0)
            self.assertEqual(result['cer'],0)
        self.assertGreater(compare_transcript('ไม่ว่าหนทางข้างหน้า','ไม่ว่าหลทางข้างหน้า')['wer'],0)

    def test_spacing_normalization_preserves_english_word_boundaries(self):
        self.assertGreater(compare_transcript('ฉันพูด I am here','ฉันพูด Iam here')['wer'],0)

    def test_known_substitution_deletion_insertion_and_denominator(self):
        result = align_tokens(['a','b','c','d'], ['a','x','c','e','d'])
        self.assertEqual(result['rate'], .5)
        self.assertEqual(result['substitutions'], 1)
        self.assertEqual(result['insertions'], 1)
        self.assertEqual(result['deletions'], 0)
        deletion = align_tokens(['a','b','c'], ['a','c'])
        self.assertEqual(deletion['deletions'], 1)
        self.assertAlmostEqual(deletion['rate'], 1/3)

    def test_insertions_can_exceed_one_hundred_percent(self):
        result = align_tokens(['a'], ['a','b','c','d'])
        self.assertEqual(result['rate'], 3)

    def test_empty_recognition_counts_missing_words(self):
        result = compare_transcript('วันนี้ เรา ไป โรงเรียน', '')
        self.assertEqual(result['wer'], 1)
        self.assertEqual(result['cer'], 1)
        self.assertEqual(result['word']['deletions'], result['word']['reference_count'])
        with self.assertRaises(ValueError): compare_transcript('...!','เสียง')

    def test_thai_uses_word_tokenizer_instead_of_whole_unspaced_sentence(self):
        result = compare_transcript('วันนี้เราจะออกเดินทางไปด้วยกัน','วันนี้เราจะออกเดินทางไปด้วยกัน')
        self.assertGreater(result['word']['reference_count'], 1)
        self.assertEqual(result['wer'], 0)
        self.assertEqual(result['cer'], 0)
        self.assertEqual(result['tokenizer'], 'pythainlp/newmm')

    def test_normalization_of_numbers_punctuation_and_typing_variants(self):
        result = compare_transcript('ฉันมี ๑๒ เล่ม!', 'ฉันมีสิบสองเล่ม')
        self.assertEqual(result['cer'], 0)
        self.assertEqual(compare_transcript('เเม่ ไป', 'แม่ ไป')['wer'], 0)
        self.assertGreater(compare_transcript('เขา ไป', 'เรา ไป')['wer'], 0)

    def test_alignment_reconstructs_both_inputs(self):
        a, b = ['หนึ่ง','สอง','สาม','สี่'], ['หนึ่ง','ห้า','สาม','สี่','หก']
        aligned = align_tokens(a,b)['alignment']
        self.assertEqual([x['expected'] for x in aligned if x['expected']], a)
        self.assertEqual([x['heard'] for x in aligned if x['heard']], b)


class AuditApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app)
        self.jid = 'a'*32
        self.job = dict(id=self.jid, status='completed', text='บทเดิม 12 เล่ม',
                        prepared_text='บทเดิม สิบสอง เล่ม', audio=f'/outputs/{self.jid}.wav')

    def test_enqueue_is_idempotent_and_preserves_recording(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder); (root/'outputs').mkdir(); (root/'data/jobs').mkdir(parents=True)
            audio = root/'outputs'/f'{self.jid}.wav'; audio.write_bytes(b'unchanged audio')
            with patch.object(server,'ROOT',root), patch.dict(server.jobs,{self.jid:self.job},clear=True), \
                 patch.object(server,'word_audit_availability',return_value={'ready':True}), patch.object(server.pool,'submit') as submit:
                first = self.client.post(f'/api/jobs/{self.jid}/word-audit')
                second = self.client.post(f'/api/jobs/{self.jid}/word-audit')
                self.assertEqual(first.status_code,202)
                self.assertEqual(first.json()['status'],'queued')
                self.assertEqual(first.json(),second.json())
                submit.assert_called_once()
                self.assertEqual(self.job['status'],'completed')
                self.assertEqual(audio.read_bytes(),b'unchanged audio')

    def test_missing_incomplete_unavailable_and_busy_states(self):
        with patch.dict(server.jobs,{self.jid:self.job},clear=True):
            self.assertEqual(self.client.post('/api/jobs/missing/word-audit').status_code,404)
            self.job['status']='running'
            self.assertEqual(self.client.post(f'/api/jobs/{self.jid}/word-audit').status_code,404)
            self.job['status']='completed'
            with patch.object(server,'word_audit_availability',return_value={'ready':False}):
                self.assertEqual(self.client.post(f'/api/jobs/{self.jid}/word-audit').status_code,503)
            server.jobs['other']=dict(status='running')
            self.assertEqual(self.client.post(f'/api/jobs/{self.jid}/word-audit').status_code,409)

    def test_worker_checks_prepared_script_and_persists_score(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/'outputs').mkdir(); (root/'data/jobs').mkdir(parents=True)
            self.job['word_audit']=dict(status='queued',created=1)
            def process(args, **kwargs):
                request=json.loads(Path(args[-1]).read_text(encoding='utf-8'))
                self.assertEqual(request['expected'],self.job['prepared_text'])
                self.assertEqual(request['reference_basis'],'prepared_text')
                Path(request['report']).write_text(json.dumps(dict(wer=.2,cer=.1)),encoding='utf-8')
                return SimpleNamespace(returncode=0)
            with patch.object(server,'ROOT',root), patch.object(server.subprocess,'run',side_effect=process):
                server.run_word_audit(self.job)
            self.assertEqual(self.job['word_audit']['status'],'completed')
            self.assertEqual(self.job['word_audit']['result']['wer'],.2)
            self.assertEqual(self.job['status'],'completed')
            saved=json.loads((root/'data/jobs'/f'{self.jid}.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['word_audit']['result']['cer'],.1)

    def test_asr_failure_does_not_fail_tts_recording(self):
        self.job['word_audit']=dict(status='queued')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'outputs').mkdir();(root/'data/jobs').mkdir(parents=True)
            with patch.object(server,'ROOT',root),patch.object(server.subprocess,'run',side_effect=TimeoutError('ASR timed out')):
                server.run_word_audit(self.job)
        self.assertEqual(self.job['word_audit']['status'],'failed')
        self.assertEqual(self.job['status'],'completed')


if __name__=='__main__': unittest.main()
