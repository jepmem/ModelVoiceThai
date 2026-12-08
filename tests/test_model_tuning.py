import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import hashlib
import torch
from tuning_layers import LinearAdapter,attach,adapter_state
import model_tuning


class TuningTests(unittest.TestCase):
    def test_zero_adapter_matches_base_and_only_adapter_receives_gradients(self):
        torch.manual_seed(3)
        base=torch.nn.Linear(7,5);expected=base(torch.ones(2,7)).detach()
        model=LinearAdapter(base,rank=2)
        self.assertTrue(torch.equal(model(torch.ones(2,7)),expected))
        model(torch.ones(2,7)).square().mean().backward()
        self.assertIsNone(model.base.weight.grad)
        self.assertGreater(float(model.b.grad.abs().sum()),0)
        optimizer=torch.optim.SGD([p for p in model.parameters() if p.requires_grad],lr=.01)
        optimizer.step()
        self.assertFalse(torch.equal(model(torch.ones(2,7)),expected))

    def test_checkpoint_has_only_adapter_weights_and_roundtrips(self):
        from safetensors.torch import save_file
        from tuning_layers import load_adapter
        original=torch.nn.Sequential(torch.nn.Linear(4,3));copy=torch.nn.Sequential(torch.nn.Linear(4,3))
        copy.load_state_dict(original.state_dict());attach(original,['0'],2)
        with torch.no_grad():original[0].b.fill_(.2)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder);weights=adapter_state(original)
            self.assertEqual(set(weights),{'0.a','0.b'})
            save_file(weights,str(path/'adapter.safetensors'))
            (path/'adapter-config.json').write_text(json.dumps(dict(targets=['0'],rank=2)))
            load_adapter(copy,path);load_adapter(copy,path)
            self.assertTrue(torch.allclose(original(torch.ones(1,4)),copy(torch.ones(1,4))))

    def test_variant_requires_finished_training_and_checksum(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(model_tuning,'ROOT',Path(folder)):
            target=Path(folder)/'models/adapters/f5-20261201';target.mkdir(parents=True)
            weight=target/'adapter.safetensors';weight.write_bytes(b'learned')
            status=target/'run-status.json';status.write_text(json.dumps(dict(status='running')))
            with self.assertRaises(ValueError):model_tuning.tuning_info('f5',model_tuning.VARIANT)
            status.write_text(json.dumps(dict(status='completed',sha256=hashlib.sha256(b'learned').hexdigest())))
            self.assertEqual(model_tuning.tuning_info('f5',model_tuning.VARIANT,verify=True)['id'],model_tuning.VARIANT)
            weight.write_bytes(b'changed')
            with self.assertRaises(ValueError):model_tuning.tuning_info('f5',model_tuning.VARIANT,verify=True)
            with self.assertRaises(ValueError):model_tuning.tuning_info('f5','../../outside')

    def test_pythai_is_hidden_until_merged_onnx_is_ready(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(model_tuning,'ROOT',Path(folder)):
            target=Path(folder)/'models/adapters/pythai-20261201';target.mkdir(parents=True)
            (target/'adapter.safetensors').write_bytes(b'a')
            (target/'run-status.json').write_text(json.dumps(dict(status='completed',sha256='a')))
            self.assertEqual(len(model_tuning.tuning_catalog()['pythai']),1)


class ArchiveTests(unittest.TestCase):
    def test_archive_pages_all_jobs_beyond_state_limit_and_filters(self):
        import app as server
        from fastapi.testclient import TestClient
        from speech_tools import SPEECH_DEFAULTS
        from local_config import base_profiles
        rows={str(i):dict(id=str(i),created=i,status='completed',model='wayu' if i%2 else 'f5',
              profile=dict(base_profiles()[0],**SPEECH_DEFAULTS,name='พระเอก'),text='เรื่องราวไทย',settings={}) for i in range(121)}
        with patch.dict(server.jobs,rows,clear=True):
            client=TestClient(server.app)
            first=client.get('/api/library').json();last=client.get('/api/library?page=999').json()
            self.assertEqual(first['total'],121);self.assertEqual(first['jobs'][0]['id'],'120')
            self.assertEqual(last['page'],31);self.assertEqual(last['jobs'][0]['id'],'0')
            filtered=client.get('/api/library?model=wayu&q=พระเอก').json()
            self.assertEqual(filtered['total'],60)
            self.assertEqual(client.get('/api/library/0').json()['id'],'0')
            self.assertEqual(client.get('/api/library?size=100').status_code,422)
            self.assertEqual(client.get('/api/library?page=0').status_code,422)


if __name__=='__main__':unittest.main()
