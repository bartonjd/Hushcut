"""Synthetic regression tests for fitting, reviewing and exporting custom words."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import threading
import unittest
import numpy as np
import audio_engine as a
from boundaries import fit,custom_hits,refine
from jobs import Track

def phrase():
    rate = 24000
    samples = np.zeros(rate*2,dtype=np.float32)
    # Previous syllable, closure, final syllable, silence, target and next word.
    for lo,hi in ((.1,.48),(.50,.65),(.7,.99),(1.7,1.95)):
        n = round(hi*rate)-round(lo*rate)
        samples[round(lo*rate):round(lo*rate)+n] = .2*np.sin(np.arange(n)*.14)
    return samples[:,None]

class BoundaryTests(unittest.TestCase):
    def test_early_start_keeps_previous_syllable(self):
        h = a.Hit(581.53,581.99,'word','')
        self.assertTrue(fit(h,phrase(),24000,581))
        self.assertEqual(h.original,(581.53,581.99))
        for pad in (0,.05,.15,1):
            left,right = a.interval(h,pad)
            self.assertTrue(581.65<=left<581.7)
            self.assertTrue(581.99<=right<582.7)
            self.assertEqual(a.regions([h],pad),[(left,right)])
        self.assertEqual(a.regions([a.Hit(1,2,'word','')],.05),[(.95,2.05)])

    def test_no_speech_or_no_gap_preserves_timestamps(self):
        for data in (np.zeros(20000),np.ones(20000),np.array([])):
            h = a.Hit(.3,.7,'word','')
            self.assertFalse(fit(h,data,16000,0))
            self.assertIsNone(h.original)

    def test_protected_overlap_and_rematch(self):
        t = Track(Path('test.m4b'))
        t.words = [('term',.53,.99),('red',1,1.2),('green',1.2,1.5)]
        t.index = a.index_words(t.words)
        t.rematch('term\nred green')
        candidates = list(custom_hits(t.hits,t.words,t.index,'green'))
        self.assertEqual(candidates,t.hits[:1])
        h = candidates[0]
        self.assertTrue(fit(h,phrase(),24000,0))
        h.enabled = False
        t.rematch('term')
        self.assertFalse(t.hits[0].enabled)
        self.assertEqual(a.interval(t.hits[0],.15),a.interval(h,.15))
        self.assertFalse(list(custom_hits(t.hits,t.words,t.index,'')))

    def test_preview_selection_and_reset(self):
        import hushcut as h
        app = h.QApplication.instance() or h.application()
        with TemporaryDirectory() as tmp, patch.object(h,'CONFIG',Path(tmp)/'prefs.json'), \
                patch.object(h.Waveform,'load'), patch.object(h.Waveform,'stop'):
            w = h.Window()
            try:
                t = Track(Path('test.m4b'),meta=dict(duration=2,codec='aac'))
                t.words = [('term',.53,.99)]
                t.index = a.index_words(t.words)
                t.rematch('term')
                w.tracks.append(t)
                w.queue.addItem('test')
                w.queue.setCurrentRow(0)
                w.review()
                w.wave.data = phrase()
                w.wave.start,w.wave.end = 0,2
                w.fit_hit()
                self.assertGreater(w.begin.value(),.65)
                with patch.object(w.wave,'play') as play:
                    w.listen(False,True)
                    self.assertEqual(play.call_args.args[-1],w.wave.spans[0])
                w.reset_hit()
                self.assertEqual(w.begin.value(),.53)
                self.assertEqual(t.hits[0].limits,(None,None))
            finally:
                w.close()
                app.processEvents()

    def test_fit_seekable_audio(self):
        import wave
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/'sample.wav'
            with wave.open(str(p),'wb') as f:
                f.setparams((1,2,24000,0,'NONE',''))
                f.writeframes((phrase()*32767).astype('<i2').tobytes())
            h = a.Hit(.53,.99,'word','')
            stop = threading.Event()
            refine(p,0,[h],stop,lambda *_:None)
            self.assertTrue(.65<h.start<.7)
            stop.set()
            with self.assertRaises(a.Cancelled):
                refine(p,0,[h],stop,lambda *_:None)
