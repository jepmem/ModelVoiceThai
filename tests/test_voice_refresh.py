import copy
import unittest
import tempfile
import hashlib
from pathlib import Path
from scripts.refresh_voice_sources import discover_sources
from scripts.prepare_voice_refresh import training_spans, split_spans
from scripts.apply_voice_refresh import merge_references


class VoiceRefreshTests(unittest.TestCase):
    def test_rediscovery_skips_archived_versions_and_ignores_unmapped_sweet_voice(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder);role=source/'นางเอก';role.mkdir()
            (role/'นางเอก.mp3').write_bytes(b'old');(role/'new.mp3').write_bytes(b'new')
            (source/'นางเอกแนวหวาน.mp3').write_bytes(b'sweet')
            digest=lambda data:hashlib.sha256(data).hexdigest()
            previous=dict(voices=[dict(profile_id='heroine',source_sha256=digest(b'new'))])
            rows=discover_sources(source,previous,{'heroine':{digest(b'old')}})
            self.assertEqual(len(rows),2)
            self.assertFalse(any(r['is_new'] for r in rows))
            (role/'new.mp3').write_bytes(b'changed')
            self.assertEqual(sum(r['is_new'] for r in discover_sources(source,previous,{'heroine':{digest(b'old')}})),1)

    def segment(self,start,end,text='ทดสอบการอ่านเสียงภาษาไทยสำหรับนิยาย'):
        return dict(start=start,end=end,text=text,avg_logprob=-.2,compression_ratio=3,no_speech_prob=.01)

    def test_merges_short_phrases_but_not_long_silences(self):
        spans=training_spans(dict(segments=[self.segment(0,1.5),self.segment(1.6,3.5,'คำตอบของตัวละคร'),
                                            self.segment(10,11),self.segment(14,15,'เสียงทดสอบ')]))
        self.assertEqual(len(spans),1)
        self.assertEqual((spans[0]['start'],spans[0]['end']),(0,3.5))
        self.assertIn('คำตอบ',spans[0]['text'])

    def test_rejects_duplicates_overlaps_and_low_confidence(self):
        bad=self.segment(15,19,'เสียงพูดที่มีความเชื่อมั่นต่ำมาก');bad['avg_logprob']=-1
        spans=training_spans(dict(segments=[self.segment(0,4),self.segment(3,7,'ข้อความที่ทับซ้อนกับเสียงแรก'),
                                            self.segment(8,12),bad,self.segment(20,24,'ประโยคใหม่ของตัวละครในนิยาย')]))
        self.assertEqual([(s['start'],s['end']) for s in spans],[(0,4),(20,24)])
        train,val=split_spans(spans+[dict(start=25,end=29,text='ก'),dict(start=30,end=34,text='ข')])
        self.assertTrue(val)
        self.assertTrue(all(a['end']<=b['start'] or b['end']<=a['start'] for a in train for b in val))

    def test_refresh_preserves_hero_and_saved_controls(self):
        profiles=[dict(id='hero',reference='optimized.wav',speed=.9),
                  dict(id='girl',reference='old.wav',model_settings={'f5':dict(cfg=2.5,steps=40)},
                       model_speeds={'f5':.85},effect='radio',pitch=1,quality_mode='studio')]
        old=copy.deepcopy(profiles)
        row=dict(profile_id='girl',reference='new.wav',reference_text='ข้อความต้นแบบใหม่',source_filename='new.mp3')
        result=merge_references(profiles,[row])
        self.assertEqual(profiles,old)
        self.assertEqual(result[0],old[0])
        for key in ('model_settings','model_speeds','effect','pitch','quality_mode'):
            self.assertEqual(result[1][key],old[1][key])
        self.assertEqual(result[1]['reference'],'new.wav')
        self.assertFalse(result[1]['reference_reviewed'])
        with self.assertRaises(ValueError):merge_references(profiles,[row,row])


if __name__=='__main__':unittest.main()
