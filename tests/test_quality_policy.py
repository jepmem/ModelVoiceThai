import unittest
from local_config import base_profiles
from speech_tools import SPEECH_DEFAULTS
from quality_policy import resolve_profile
from generation_settings import settings_for
from model_adapters import F5_CLASSIC


class QualityTests(unittest.TestCase):
    def profile(self):
        return {**SPEECH_DEFAULTS,**base_profiles()[0], 'reference':'hero.wav'}

    def test_f5_uses_training_architecture_flags(self):
        self.assertFalse(F5_CLASSIC['text_mask_padding'])
        self.assertEqual(F5_CLASSIC['pe_attn_head'],1)
        self.assertEqual(resolve_profile('f5',self.profile())['f5_architecture'],'classic')

    def test_per_engine_recipe_does_not_mutate_character_or_playback_choices(self):
        profile=dict(self.profile(),speed=.87,pitch=3,effect='radio')
        f5=resolve_profile('f5',profile)
        vox=resolve_profile('voxcpm',profile)
        self.assertEqual(profile['pitch'],3)
        self.assertEqual(f5['speed'],.87)
        self.assertEqual(f5['effect'],'radio')
        self.assertNotEqual(f5['steps'],vox['steps'])
        self.assertEqual(vox['voxcpm_mode'],'clone')

    def test_custom_controls_are_preserved(self):
        profile=dict(self.profile(),quality_mode='custom',steps=24,pitch=-2,cfg=1.2,voxcpm_mode='design')
        result=resolve_profile('voxcpm',profile)
        for key in ['steps','pitch','cfg','voxcpm_mode']:
            self.assertEqual(result[key],profile[key])

    def test_full_pythai_records_native_speed_and_gender(self):
        effective=resolve_profile('pythai',self.profile())
        settings=settings_for('pythai',effective)
        self.assertEqual(settings['speaker'],'newvoice_male')
        self.assertNotIn('speed',settings['postprocess'])
        self.assertEqual(settings['speed'],effective['speed'])

    def test_studio_controls_are_used_per_engine_without_losing_reference_cloning(self):
        profile=dict(self.profile(),quality_mode='studio',reference_text='เสียงต้นแบบ',
                     model_settings={'f5':{'cfg':1.6,'steps':40},'voxcpm':{'cfg':2.4,'steps':20}})
        f5=resolve_profile('f5',profile)
        vox=resolve_profile('voxcpm',profile)
        self.assertEqual((f5['cfg'],f5['steps']),(1.6,40))
        self.assertEqual((vox['cfg'],vox['steps']),(2.4,20))
        self.assertEqual(f5['f5_sway'],-1)
        self.assertEqual(f5['f5_architecture'],'classic')
        self.assertEqual(vox['voxcpm_mode'],'clone')
        self.assertFalse(vox['voxcpm_use_transcript'])
        self.assertEqual(resolve_profile('thonburian',profile)['steps'],48)
        self.assertEqual(profile['steps'],32)

    def test_preset_engines_do_not_record_unused_cfg_steps_in_studio(self):
        profile=dict(self.profile(),quality_mode='studio',model_settings={'f5':{'cfg':3,'steps':64}})
        for model in ('wayu','pythai'):
            settings=settings_for(model,resolve_profile(model,profile))
            self.assertNotIn('cfg',settings)
            self.assertNotIn('steps',settings)

    def test_voxcpm_preserves_requested_emotion_and_uses_only_reviewed_transcript(self):
        p=dict(self.profile(),quality_mode='studio',delivery='dramatic',reference_text='เสียงต้นแบบ',
               reference_reviewed=False,voxcpm_use_transcript=True)
        effective=resolve_profile('voxcpm',p)
        self.assertEqual(effective['delivery'],'dramatic')
        self.assertFalse(effective['voxcpm_use_transcript'])
        self.assertEqual(effective['tempo_method'],'ffmpeg-atempo')
        self.assertTrue(resolve_profile('voxcpm',dict(p,reference_reviewed=True))['voxcpm_use_transcript'])
        self.assertFalse(resolve_profile('voxcpm',dict(p,reference_reviewed=True,voxcpm_use_transcript=False))['voxcpm_use_transcript'])

    def test_model_specific_pronunciation_never_leaks_to_other_models(self):
        p=dict(self.profile(),pronunciation='ชื่อเดิม=คำอ่านเดิม',model_pronunciation={'f5':'หนทาง=หน ทาง'})
        f5=resolve_profile('f5',p)
        self.assertIn('หนทาง=หน ทาง',f5['pronunciation'])
        self.assertEqual(resolve_profile('voxcpm',p)['pronunciation'],'ชื่อเดิม=คำอ่านเดิม')
        self.assertEqual(p['pronunciation'],'ชื่อเดิม=คำอ่านเดิม')

    def test_speed_is_independent_per_model_and_legacy_speed_is_preserved(self):
        p=dict(self.profile(),speed=1,model_speeds={'f5':.85,'voxcpm':1})
        self.assertEqual(resolve_profile('f5',p)['speed'],.85)
        self.assertEqual(resolve_profile('voxcpm',p)['speed'],1)
        self.assertEqual(resolve_profile('wayu',p)['speed'],1)
        self.assertEqual(p['speed'],1)


if __name__=='__main__':unittest.main()
