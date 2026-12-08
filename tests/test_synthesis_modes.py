import unittest
from unittest.mock import patch
from local_config import base_profiles
from speech_tools import SPEECH_DEFAULTS
from quality_policy import resolve_profile
from synthesis_modes import apply_mode,infer_mode,MODES
from generation_settings import settings_for

class ModeTests(unittest.TestCase):
    def profile(self,mode):
        return {**SPEECH_DEFAULTS,**base_profiles()[0],'reference':'hero.wav','reference_text':'เสียงอ้างอิง',
                    'pitch':3,'speed':.8,'effect':'radio','description':'A dramatic man',
                    'synthesis_modes':{'voxcpm':mode}}

    def test_native_vox_uses_standard_role_description_without_reference_lora_or_dsp(self):
        source=self.profile('original');p=resolve_profile('voxcpm',source)
        self.assertEqual(p['weight_variant'],'base');self.assertIsNone(p['reference'])
        self.assertEqual(p['description'],base_profiles()[0]['description']);self.assertEqual(p['voxcpm_mode'],'design')
        self.assertTrue(p['native_output']);self.assertEqual((p['cfg'],p['steps']),(2,10))
        self.assertEqual((p['pitch'],p['speed'],p['effect']),(0,1,'dry'))
        self.assertEqual(source['pitch'],3)

    def test_original_flow_uses_distinct_stock_roles_not_uploaded_voice(self):
        for model in ('f5','thonburian'):
            source=self.profile('original');source['synthesis_modes']={model:'original'}
            p=resolve_profile(model,source)
            self.assertTrue(p['native_output']);self.assertEqual(p['reference_origin'],'synthetic-stock-wayu')
            self.assertEqual(p['reference'],'original-stock-hero.wav');self.assertEqual(p['weight_variant'],'base')
            source['id']='heroine';q=resolve_profile(model,source)
            self.assertEqual(q['reference'],'original-stock-heroine.wav')
            self.assertNotEqual(p['reference'],q['reference'])

    def test_original_native_speaker_follows_role_not_saved_override(self):
        for engine in ('wayu','pythai'):
            source=self.profile('original');source.update(id='heroine',voice='m_young_clear',synthesis_modes={engine:'original'})
            p=resolve_profile(engine,source)
            self.assertEqual(p['voice'],'f_young_clear')

    def test_zero_shot_vox_keeps_base_weights_and_reference(self):
        p=resolve_profile('voxcpm',self.profile('zero-shot'))
        self.assertEqual(p['weight_variant'],'base');self.assertEqual(p['reference'],'hero.wav')
        self.assertEqual(p['voxcpm_mode'],'clone');self.assertFalse(p['voice_conversion'])

    def test_fixed_model_zero_shot_uses_converter_and_rejects_missing_reference(self):
        for model in ('wayu','pythai'):
            source=self.profile('zero-shot');source['synthesis_modes']={model:'zero-shot'}
            with patch('synthesis_modes.converter_ready',return_value=True):
                p=resolve_profile(model,source)
                self.assertTrue(p['voice_conversion']);self.assertEqual(p['weight_variant'],'base')
                source['reference']=None
                with self.assertRaises(ValueError):resolve_profile(model,source)

    def test_latest_lora_overrides_old_adapter_without_deleting_it(self):
        source=self.profile('lora');source['voxcpm_adapter']='voice-refresh-20261130'
        with patch('synthesis_modes.tuning_info',return_value={'sha256':'test'}):
            p=resolve_profile('voxcpm',source)
        self.assertEqual(p['weight_variant'],'finetuned-20261201');self.assertEqual(p['voxcpm_adapter'],'base')
        self.assertFalse(p['voice_conversion']);self.assertEqual(settings_for('voxcpm',p)['synthesis_mode'],'lora')

    def test_profile_rejects_unknown_mode_and_model(self):
        from app import Profile
        from pydantic import ValidationError
        for value in ({'voxcpm':'fake'},{'outside':'original'}):
            source=self.profile('original');source['synthesis_modes']=value
            with self.assertRaises(ValidationError):Profile(**source)

    def test_catalog_has_only_the_three_requested_modes(self):
        from synthesis_modes import mode_catalog
        for engine,choices in mode_catalog().items():
            self.assertEqual([x['id'] for x in choices],list(MODES))
            self.assertNotIn('30 พ.ย.',str(choices))

    def test_native_worker_bypasses_our_text_processing_and_effects(self):
        import tempfile,types
        from pathlib import Path
        import numpy as np,soundfile as sf
        import worker
        class Native:
            sample_rate=24000
            def __call__(self,text,**kwargs):
                self.text=text
                return .1*np.sin(2*np.pi*220*np.arange(24000)/24000).astype(np.float32)
        native=Native()
        module=types.SimpleNamespace(ThaiTTS=types.SimpleNamespace(from_pretrained=lambda *a,**k:native))
        source=self.profile('original');source['synthesis_modes']={'wayu':'original'}
        p=resolve_profile('wayu',source)
        with tempfile.TemporaryDirectory() as folder,patch.dict('sys.modules',{'wayu_tts':module}), \
             patch.object(worker,'prepare_for_model',side_effect=AssertionError('native text was processed')), \
             patch.object(worker,'apply_tone',side_effect=AssertionError('native tone was processed')), \
             patch.object(worker,'apply_effect',side_effect=AssertionError('native effect was processed')):
            path=Path(folder)/'native.wav'
            result=worker.synthesize(dict(model='wayu',profile=p,text='พี่ฮะๆ',device='cpu',output=str(path)))
            self.assertEqual(native.text,'พี่ฮะๆ');self.assertTrue(result['processing_bypassed'])
            self.assertEqual(sf.info(path).frames,24000)

    def test_api_original_flow_does_not_require_uploaded_character_reference(self):
        import app as server
        from fastapi.testclient import TestClient
        p=self.profile('original');p['reference']=None;p['reference_text']=''
        p['synthesis_modes']={'f5':'original'}
        with patch.object(server,'find_profile',return_value=p),patch.object(server,'write_json'), \
             patch.object(server.pool,'submit'),patch.dict(server.jobs,{},clear=True):
            response=TestClient(server.app).post('/api/generate',json=dict(profile_id='hero',models=['f5'],text='พี่ฮะๆ'))
        self.assertEqual(response.status_code,202)
        job=response.json()[0]
        self.assertEqual(job['prepared_text'],'พี่ฮะๆ')
        self.assertEqual(job['profile']['reference'],'original-stock-hero.wav')
        self.assertEqual(job['settings']['synthesis_mode'],'original')

    def test_api_zero_shot_without_reference_returns_validation_error(self):
        import app as server
        from fastapi.testclient import TestClient
        p=self.profile('zero-shot');p['reference']=None;p['synthesis_modes']={'wayu':'zero-shot'}
        with patch.object(server,'find_profile',return_value=p):
            response=TestClient(server.app).post('/api/generate',json=dict(profile_id='hero',models=['wayu'],text='สวัสดีครับ'))
        self.assertEqual(response.status_code,422)

if __name__=='__main__':unittest.main()
