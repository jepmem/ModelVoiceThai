import unittest
from types import SimpleNamespace
import numpy as np
import torch
from local_asr import LocalASR

class LocalAsrTests(unittest.TestCase):
    def fake(self):
        calls={}
        class Processor:
            def __call__(self,audio,**kwargs):
                calls['processor']=kwargs
                return SimpleNamespace(input_features=torch.zeros(1,128,4000),attention_mask=torch.ones(1,4000))
            def batch_decode(self,tokens,**kwargs):return ['หนทาง']
        class Model:
            def generate(self,**kwargs):calls['generate']=kwargs;return torch.tensor([[1,2]])
        model=object.__new__(LocalASR);model.asr='thai-large-v3';model.device='cpu';model.dtype=torch.float32
        model.processor=Processor();model.model=Model()
        return model,calls
    def test_short_asr_has_no_reference_or_vocabulary_prompt(self):
        model,calls=self.fake();self.assertEqual(model.transcribe(np.zeros(16000,dtype=np.float32)),'หนทาง')
        self.assertTrue(calls['processor']['truncation']);self.assertFalse(calls['generate']['return_timestamps'])
        self.assertEqual(calls['generate']['language'],'th')
        for key in ('prompt_ids','initial_prompt','prompt','prefix'):
            self.assertNotIn(key,calls['generate'])
    def test_audio_over_30_seconds_is_not_truncated(self):
        model,calls=self.fake();model.transcribe(np.zeros(31*16000,dtype=np.float32))
        self.assertFalse(calls['processor']['truncation']);self.assertEqual(calls['processor']['padding'],'longest')
        self.assertTrue(calls['generate']['return_timestamps']);self.assertNotIn('max_new_tokens',calls['generate'])

if __name__=='__main__':unittest.main()
