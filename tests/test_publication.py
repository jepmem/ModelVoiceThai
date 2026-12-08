"""Validate the actual public bundle before publishing it, without GPU inference."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]


@unittest.skipUnless((ROOT/'web/published/site.json').exists(),'No published archive on this checkout')
class PublishedArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw=(ROOT/'web/published/site.json').read_text('utf-8')
        cls.data=json.loads(cls.raw)

    def test_no_private_recordings_or_machine_paths_in_bundle(self):
        for value in ('voice_sources','source_refresh','reference_metadata','reference_source',
                      'archived_source','C:\\\\','C:/','/references/','/outputs/'):
            self.assertNotIn(value,self.raw)
        self.assertTrue(self.data['readonly'])

    def test_audio_urls_all_exist_and_decode(self):
        import soundfile as sf
        urls={j['audio'] for j in self.data['jobs']}
        for catalog in self.data['catalogs'].values():
            urls.update(row['audio'] for row in catalog['files'])
        for url in urls:
            self.assertTrue(url.startswith('/published/audio/'))
            path=ROOT/'web'/url.lstrip('/')
            self.assertTrue(path.is_file(),url)
            samples,sr=sf.read(path,dtype='float32')
            self.assertGreater(len(samples),sr*.1,url)
            self.assertGreater(float(abs(samples).max()),0,url)

    def test_output_audio_matches_original_and_wer_hash(self):
        manifest=json.loads((ROOT/'output_render/manifest.json').read_text('utf-8')) if (ROOT/'output_render/manifest.json').exists() else None
        expected={tuple(row[k] for k in ('model','mode','profile_id')):row for row in manifest['files']} if manifest else {}
        for asr,catalog in self.data['catalogs'].items():
            self.assertEqual(catalog['total'],120)
            self.assertEqual(len(catalog['files']),120)
            self.assertEqual(len({(r['model'],r['mode'],r['profile_id']) for r in catalog['files']}),120)
            for row in catalog['files']:
                key=tuple(row[k] for k in ('model','mode','profile_id'))
                digest=hashlib.sha256((ROOT/'web'/row['audio'].lstrip('/')).read_bytes()).hexdigest()
                detail=self.data['wer_details'][asr+':'+':'.join(key)]
                self.assertEqual(digest,detail['mp3_sha256'])
                if expected:self.assertEqual(digest,expected[key]['mp3_sha256'])


if __name__=='__main__':unittest.main()
