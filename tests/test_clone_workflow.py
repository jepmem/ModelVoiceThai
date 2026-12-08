import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
import soundfile as sf
from audio_assembly import assemble_jobs
from scripts.import_clone_voices import MAPPING, choose_excerpt
from local_config import base_profiles


class CloneWorkflowTests(unittest.TestCase):
    def test_named_mapping_excludes_sweet_and_covers_existing_cast(self):
        self.assertEqual(set(MAPPING),{p['id'] for p in base_profiles()})
        self.assertNotIn('นางเอกแนวหวาน.mp3',MAPPING.values())

    def test_excerpt_uses_speech_boundaries_and_short_reference(self):
        result={'segments':[dict(start=1,end=5,text='ตัวอย่างเสียงภาษาไทยของตัวละคร',avg_logprob=-.1),
                            dict(start=12,end=23,text='ท่อนยาวเกินไป',avg_logprob=-.05)]}
        start,end,text=choose_excerpt(result,30)
        self.assertLess(start,1);self.assertGreater(end,5)
        self.assertLessEqual(end-start,8)
        self.assertNotIn('ท่อนยาว',text)

    def test_assembly_resamples_preserves_order_and_does_not_overlap_speech(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'outputs').mkdir();(root/'data/jobs').mkdir(parents=True)
            ids=['a'*32,'b'*32]
            for jid,sr,pid in zip(ids,[24000,48000],['hero','heroine']):
                sf.write(root/'outputs'/f'{jid}.clean.wav',np.ones(sr,dtype=np.float32)*.2,sr)
                job=dict(status='completed',clean_audio=f'/outputs/{jid}.clean.wav',profile=dict(id=pid),model='f5',text=pid)
                (root/'data/jobs'/f'{jid}.json').write_text(json.dumps(job),encoding='utf-8')
            tracks=[dict(job_id=ids[0],gap_after_ms=250),dict(job_id=ids[1],gap_after_ms=400)]
            report=assemble_jobs(root,tracks,root/'outputs/scene.wav')
            self.assertEqual(report['duration'],2.25)
            self.assertEqual(report['tracks'][1]['start'],1.25)
            self.assertEqual([t['profile_id'] for t in report['tracks']],['hero','heroine'])
            wav,sr=sf.read(root/'outputs/scene.wav')
            self.assertTrue(np.all(wav[sr:round(sr*1.25)]==0))
            with self.assertRaises(FileExistsError):assemble_jobs(root,tracks,root/'outputs/scene.wav')


if __name__=='__main__':unittest.main()
