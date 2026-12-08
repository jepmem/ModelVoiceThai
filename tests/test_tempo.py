import shutil
import unittest
import numpy as np
from speech_tools import change_tempo


class TempoTests(unittest.TestCase):
    def test_identity_is_exact_and_does_not_require_an_external_process(self):
        x=np.random.default_rng(8).normal(0,.05,24000).astype(np.float32)
        from unittest.mock import patch
        with patch('shutil.which',return_value=None):
            y=change_tempo(x,24000,1)
        np.testing.assert_array_equal(x,y)
        self.assertIsNot(x,y)

    @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg is not installed')
    def test_tempo_changes_duration_but_preserves_voice_pitch(self):
        sr=24000
        x=(.1*np.sin(2*np.pi*220*np.arange(sr*2)/sr)).astype(np.float32)
        for rate in (.5,.74,1.4):
            y=change_tempo(x,sr,rate)
            self.assertEqual(len(y),round(len(x)/rate))
            self.assertTrue(np.isfinite(y).all())
            middle=y[round(sr*.15):-round(sr*.15)]
            spectrum=np.abs(np.fft.rfft(middle*np.hanning(len(middle))))
            peak=np.fft.rfftfreq(len(middle),1/sr)[spectrum.argmax()]
            self.assertAlmostEqual(peak,220,delta=1)
            self.assertAlmostEqual(float(np.sqrt(np.mean(middle**2))),.1/np.sqrt(2),delta=.003)

    def test_invalid_audio_and_rates_are_rejected(self):
        for audio,rate in [(np.zeros(0),1),(np.ones((2,2)),1),(np.array([np.nan]),1),
                           (np.ones(20),.1),(np.ones(20),float('nan'))]:
            with self.assertRaises(ValueError):change_tempo(audio,24000,rate)
