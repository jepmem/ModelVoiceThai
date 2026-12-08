import unittest
import numpy as np
from speech_tools import apply_effect, apply_tone, prepare_text, prepare_for_model, parse_pronunciation


class ScriptTests(unittest.TestCase):
    def test_vocative_repetition_is_spoken_in_all_five_engines(self):
        source='พี่ฮะๆ พี่มาทำอะไรหรอ ฮะ'
        for model in ('wayu','pythai','f5','thonburian','voxcpm'):
            prepared,chunks=prepare_for_model(source,dict(split_sentences=False),model)
            self.assertEqual(prepared,'พี่ฮะ พี่ฮะ พี่มาทำอะไรหรอ ฮะ')
            self.assertEqual(' '.join(chunks),prepared)

    def test_repetition_handles_spacing_multiple_marks_and_adjacent_words(self):
        for source,expected in [('เร็ว ๆ เด็กๆ ค่อยๆ','เร็ว เร็ว เด็ก เด็ก ค่อย ค่อย'),
                                ('พี่ฮะ ๆ','พี่ฮะ พี่ฮะ'),('พี่ฮะๆๆ','พี่ฮะ พี่ฮะ พี่ฮะ'),
                                ('คุณพ่อครับๆ','คุณพ่อครับ คุณพ่อครับ'),
                                ('ไปๆมาๆ','ไป ไป มา มา'),('เร็วๆ!','เร็ว เร็ว!')]:
            self.assertEqual(prepare_text(source,dict(split_sentences=False))[0],expected)

    def test_repetition_respects_custom_reading_and_does_not_cross_stops(self):
        prepared,_=prepare_text('พี่ฮะๆ',dict(pronunciation='พี่ฮะๆ=พี่ฮะ ฮะ',split_sentences=False))
        self.assertEqual(prepared,'พี่ฮะ ฮะ')
        self.assertEqual(prepare_text('เร็ว! ๆ\nๆ ไป',dict(split_sentences=False))[0],'เร็ว!\n ไป')
        self.assertEqual(prepare_text('ประโยคเดิม ไม่มีคำซ้ำ',dict(split_sentences=False))[0],'ประโยคเดิม ไม่มีคำซ้ำ')
        with self.assertRaises(ValueError):prepare_text('พี่ฮะ'+'ๆ'*1600,dict(split_sentences=False))

    def test_aliases_are_longest_match_and_never_cascade(self):
        text,_=prepare_text('คีรินพบ AI',dict(pronunciation='คีริน=คี ริน\nคี=ไม่ควรแทนซ้ำ\nAI=เอไอ',split_sentences=False))
        self.assertEqual(text,'คี รินพบ เอไอ')

    def test_number_normalization_handles_grouped_decimal_and_leading_zero(self):
        text,_=prepare_text('ราคา 1,250.50 บาท รหัส 012',dict(normalize_numbers=True,split_sentences=False))
        self.assertIn('หนึ่งพันสองร้อยห้าสิบจุดห้าศูนย์',text)
        self.assertIn('ศูนย์ หนึ่ง สอง',text)

    def test_chunking_preserves_thai_content_and_explicit_lines(self):
        source='ฉันจะไม่ทิ้งเธอไว้ข้างหลัง เราจะออกเดินทางไปด้วยกัน '*10+'\nถึงเวลาแล้ว'
        _,chunks=prepare_text(source,dict(chunk_chars=80))
        self.assertTrue(all(len(chunk)<=80 for chunk in chunks))
        self.assertEqual(''.join(''.join(chunks).split()),''.join(source.split()))
        self.assertEqual(chunks[-1],'ถึงเวลาแล้ว')

    def test_pythai_is_bounded_even_if_optional_splitting_is_disabled(self):
        _,chunks=prepare_for_model('วันนี้เราจะออกเดินทางไปด้วยกัน '*20,dict(split_sentences=False,chunk_chars=300),'pythai')
        self.assertGreater(len(chunks),1)
        self.assertTrue(all(len(chunk)<=140 for chunk in chunks))

    def test_invalid_pronunciation_is_rejected(self):
        for value in ['คีริน','คีริน=','=คี ริน']:
            with self.assertRaises(ValueError):parse_pronunciation(value)


class EffectTests(unittest.TestCase):
    def setUp(self):
        self.sr=24000
        t=np.arange(self.sr)/self.sr
        self.audio=(.18*np.sin(2*np.pi*1000*t)+.15*np.sin(2*np.pi*7000*t)).astype(np.float32)

    def test_dry_and_zero_strength_preserve_samples(self):
        np.testing.assert_array_equal(apply_effect(self.audio,self.sr,'dry'),self.audio)
        np.testing.assert_array_equal(apply_effect(self.audio,self.sr,'radio',0),self.audio)

    def test_radio_reduces_high_frequency_content(self):
        result=apply_effect(self.audio,self.sr,'radio',1)
        spectrum=np.abs(np.fft.rfft(result))
        self.assertLess(spectrum[7000],spectrum[1000]*.1)
        self.assertEqual(len(result),len(self.audio))

    def test_spaces_add_deterministic_tail_without_clipping(self):
        for effect in ['tunnel','hall']:
            first=apply_effect(self.audio,self.sr,effect,.8)
            second=apply_effect(self.audio,self.sr,effect,.8)
            self.assertGreater(len(first),len(self.audio))
            self.assertTrue(np.isfinite(first).all())
            self.assertLessEqual(np.max(np.abs(first)),.980001)
            np.testing.assert_array_equal(first,second)

    def test_invalid_effect_is_rejected(self):
        with self.assertRaises(ValueError):apply_effect(self.audio,self.sr,'fake')


class ToneTests(unittest.TestCase):
    def test_neutral_tone_preserves_samples_and_duration(self):
        source=np.random.default_rng(42).normal(0,.03,24000).astype(np.float32)
        result=apply_tone(source,24000)
        np.testing.assert_array_equal(result,source)
        self.assertIsNot(result,source)

    def test_shelves_change_target_bands_without_changing_note_or_duration(self):
        sr=24000
        t=np.arange(sr*2)/sr
        for frequency,kwargs in [(80,dict(warmth=6)),(8000,dict(brightness=6))]:
            source=(.05*np.sin(2*np.pi*frequency*t)).astype(np.float32)
            output=apply_tone(source,sr,**kwargs)
            ratio=np.sqrt(np.mean(output[sr:]**2)/np.mean(source[sr:]**2))
            self.assertGreater(ratio,1.9)
            self.assertLess(ratio,2.05)
            self.assertEqual(len(output),len(source))
            self.assertEqual(np.argmax(abs(np.fft.rfft(output[sr:]))),frequency)
            self.assertTrue(np.isfinite(output).all())

    def test_gain_cut_reverses_boost_and_invalid_settings_are_rejected(self):
        sr=48000;t=np.arange(sr)/sr
        source=(.05*np.sin(2*np.pi*150*t)+.03*np.sin(2*np.pi*10000*t)).astype(np.float32)
        shaped=apply_tone(source,sr,brightness=6,warmth=-6)
        recovered=apply_tone(shaped,sr,brightness=-6,warmth=6)
        np.testing.assert_allclose(recovered,source,atol=1e-6)
        for kwargs in [dict(brightness=7),dict(warmth=float('nan'))]:
            with self.assertRaises(ValueError):apply_tone(source,sr,**kwargs)


if __name__=='__main__':unittest.main()
