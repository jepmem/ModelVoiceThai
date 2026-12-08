import copy
import unittest
from generation_settings import settings_for, present_job
from local_config import base_profiles


class GenerationSettingsTests(unittest.TestCase):
    def test_voxcpm_records_adapter_and_checksum_without_leaking_to_other_engines(self):
        p=dict(base_profiles()[0],voxcpm_adapter='voice-refresh-20261130',voxcpm_adapter_sha256='a'*64)
        settings=settings_for('voxcpm',p)
        self.assertEqual(settings['adapter'],'voice-refresh-20261130')
        self.assertEqual(settings['adapter_sha256'],'a'*64)
        self.assertNotIn('adapter',settings_for('wayu',p))

    def setUp(self):
        self.profile = dict(base_profiles()[0], voice='f_teen_bright', reference='hero-wayu-base.wav',
                            reference_source='Wayu', reference_text='สวัสดี')

    def test_voxcpm_design_does_not_inherit_wayu_speaker_or_reference(self):
        settings = settings_for('voxcpm', self.profile)
        self.assertEqual(settings['mode'], 'design')
        self.assertNotIn('speaker', settings)
        self.assertNotIn('reference', settings)
        self.assertNotIn('f_teen_bright', str(settings))

    def test_explicit_voxcpm_cloning_records_reference_provenance(self):
        settings = settings_for('voxcpm', dict(self.profile, voxcpm_mode='clone'))
        self.assertEqual(settings['reference'], 'hero-wayu-base.wav')
        self.assertEqual(settings['reference_source'], 'Wayu')
        self.assertNotIn('speaker', settings)

    def test_historical_voxcpm_records_remain_honest_about_cloning(self):
        old = copy.deepcopy(self.profile)
        old.pop('voxcpm_mode')
        job = present_job(dict(model='voxcpm', profile=old, text='สวัสดี', started=10, finished=75,
                               metrics=dict(elapsed=60)))
        self.assertEqual(job['settings']['mode'], 'clone')
        self.assertEqual(job['metrics']['generation_seconds'], 65)
        self.assertEqual(job['char_count'], 6)
        self.assertNotIn('voxcpm_mode', job['profile'])

    def test_engine_specific_parameters(self):
        self.assertEqual(settings_for('wayu', self.profile)['speaker'], 'f_teen_bright')
        self.assertEqual(settings_for('f5', self.profile)['reference_text'], 'สวัสดี')
        pythai = settings_for('pythai', self.profile)
        for unused in ('seed', 'cfg', 'steps', 'speaker', 'reference'):
            self.assertNotIn(unused, pythai)

    def test_all_engines_record_shared_tone_controls_separately_from_inference(self):
        for model in ('wayu','pythai','f5','thonburian','voxcpm'):
            p=dict(self.profile,pitch=2,brightness=3,warmth=-2,gain=-1)
            post=settings_for(model,p)['postprocess']
            self.assertEqual({k:post[k] for k in ('pitch','brightness','warmth','gain')},
                             dict(pitch=2,brightness=3,warmth=-2,gain=-1))


if __name__ == '__main__':
    unittest.main()
