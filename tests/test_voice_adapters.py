import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from voice_adapters import adapter_info, ADAPTER_ID


class VoiceAdapterTests(unittest.TestCase):
    def test_completed_checkpoint_and_checksum_required(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);target=root/'models/adapters'/ADAPTER_ID;step=target/'step_0000192'
            step.mkdir(parents=True)
            weights=step/'lora_weights.safetensors';weights.write_bytes(b'example-weights')
            (step/'lora_config.json').write_text(json.dumps({'lora_config':{'r':8}}))
            status=dict(status='completed',checkpoint=str(step.relative_to(root)),sha256=hashlib.sha256(weights.read_bytes()).hexdigest())
            (target/'run-status.json').write_text(json.dumps(status))
            result=adapter_info(ADAPTER_ID,root)
            self.assertTrue(result['experimental'])
            self.assertEqual(Path(result['checkpoint']),step)
            weights.write_bytes(b'changed')
            with self.assertRaises(ValueError):adapter_info(ADAPTER_ID,root)
            status['status']='running';(target/'run-status.json').write_text(json.dumps(status))
            with self.assertRaises(ValueError):adapter_info(ADAPTER_ID,root)
        with self.assertRaises(ValueError):adapter_info('../outside')
        self.assertEqual(adapter_info()['id'],'base')


if __name__=='__main__':unittest.main()
