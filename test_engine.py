"""Run with python -m unittest -v. No model or external audio required."""
import tempfile
import unittest
import threading
import subprocess
import json
from pathlib import Path
import numpy as np
import audio_engine as a
import recognition as r

class EngineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.stop = threading.Event()

    def sample(self,ext):
        path = self.folder/('a book'+ext)
        meta = self.folder/'chapters.txt'
        meta.write_text(';FFMETADATA1\ntitle=My book\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=3000\ntitle=One\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=3000\nEND=6000\ntitle=Two\n')
        args = ['ffmpeg','-loglevel','error','-f','lavfi','-i','sine=f=330:d=6:r=44100',
                '-i',str(meta),'-map','0:a','-map_metadata','1','-ac','2']
        if ext=='.m4b':
            args[7:7] = ['-f','lavfi','-i','color=blue:size=64x64:duration=0.02']
            args[args.index('-map_metadata')+1]='2'
            args += ['-map','1:v','-c:v','mjpeg','-disposition:v:0','attached_pic','-map_chapters','2']
        subprocess.run(args+a.encode_args(ext,dict(channels=2,codec='',bitrate=128000))+[str(path)],check=True)
        return path

    def render(self,path,mode,spans):
        return a.export(path,a.probe(path),spans,mode,None,self.stop,lambda *_:None,getattr(self,'fast',False))

    def test_fast_formats(self):
        self.fast = True
        self.test_formats()

    def test_formats(self):
        for ext in sorted(a.FORMATS):
            with self.subTest(ext=ext):
                original = self.sample(ext)
                before = original.read_bytes()
                out = self.render(original,'Mute',[(1.,2.),(3.8,4.3)])
                meta = a.probe(out)
                self.assertEqual(meta['channels'],2)
                pcm = a.clip(out,0,7).flatten()
                self.assertLess(abs(len(pcm)/24000-6),.12)
                self.assertLess(np.max(abs(pcm[30000:42000])),.002)
                self.assertGreater(np.max(abs(pcm[5000:12000])),.05)
                self.assertEqual(before,original.read_bytes())
                beep = self.render(original,'Beep',[(1.,2.)])
                self.assertNotEqual(out,beep)
                sound = a.clip(beep,0,3).flatten()[30000:42000]
                self.assertEqual(np.argmax(abs(np.fft.rfft(sound))),440)
                cut = self.render(original,'Cut',[(1.,2.)])
                self.assertAlmostEqual(len(a.clip(cut,0,7))/24000,5,delta=.12)
                if ext=='.m4b':
                    for f,t in [(out,3),(cut,2)]:
                        info = a.probe(f)
                        self.assertIsNotNone(info['cover'])
                        self.assertEqual(len(info['chapters']),2)
                        self.assertAlmostEqual(float(info['chapters'][1]['start_time']),t,places=2)
                        self.assertEqual(info['chapters'][1]['tags']['title'],'Two')
                        tags = subprocess.check_output(['ffprobe','-v','error','-show_entries',
                          'format_tags=title','-of','json',str(f)])
                        self.assertEqual(json.loads(tags)['format']['tags']['title'],'My book')

    def test_matches(self):
        words = [(w,i,i+.7) for i,w in enumerate("Class ASS. red-apple, DON'T stop! foo bar baz".split())]
        hits = a.find_hits(words,"ass\nred apple\ndon’t stop\nfoo bar\nbar baz\nfoo")
        self.assertEqual([h.label for h in hits],['ass','red apple','don’t stop','foo bar','bar baz'])
        hits[1].enabled=False
        self.assertEqual(len(a.regions(hits,.1)),3)
        self.assertEqual(a.find_hits([('foo',0,.2),('bar',10,11)],'foo bar'),[])

    def test_cancel(self):
        path = self.sample('.mp3')
        self.stop.set()
        with self.assertRaises(a.Cancelled):
            self.render(path,'Mute',[(1.,2.)])
        self.assertFalse(list(self.folder.glob('*clean*')))

    def test_resume(self):
        path = self.sample('.mp3')
        class Mock(r.Recognizer):
            calls = 0
            def load(self,*args):
                self.device = 'cpu'
            def infer(self,samples,*args):
                self.calls+=1
                return [('hi',.2,.7),('word',2.5,2.9),('ok',4.4,4.8)]
        def run(report=lambda *_:None):
            return rec.analyze(path,a.probe(path),'mock','CPU',self.stop,report,self.folder)
        old = r.CHUNK
        try:
            rec = Mock()
            r.CHUNK = 3
            with self.assertRaises(a.Cancelled):
                run(lambda _,p:self.stop.set() if p>.1 else None)
            self.stop.clear()
            words,status,_ = run()
            self.assertEqual(rec.calls,2)
            self.assertEqual(run()[1],'Cached')
            self.assertEqual(rec.calls,2)
            self.assertEqual(len(words),4)
        finally:
            r.CHUNK = old

if __name__=='__main__':
    unittest.main()
