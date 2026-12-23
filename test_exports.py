"""Self-contained export tests using generated audio, video and timed text."""
import json
from pathlib import Path
import subprocess as sp
import tempfile
import threading
import unittest
from unittest.mock import patch
import numpy as np
import audio_engine as a
import recognition
from timings import write_map,SKIP,MUTE,srt_time

def payload(file,stream):
    return sp.check_output(['ffmpeg','-v','error','-i',str(file),'-map',stream,'-c','copy',
                            '-f','hash','-'],creationflags=a.QUIET)

class ExportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.stop=threading.Event()

    def test_timing_maps(self):
        source=self.folder/'Book.m4b'
        meta=dict(duration=10,movie=True,offset=.625,audio=1,length=11)
        hits=[a.Hit(1,2,'secret',''),a.Hit(2.1,3,'secret',''),
              a.Hit(5,6,'secret','',enabled=False),a.Hit(9,10,'secret','')]
        spans=a.regions(hits,.1)
        def save(kind):
            return write_map(source,meta,spans,kind,None,self.stop,'signature')
        path=save(SKIP)
        self.assertEqual(path.read_text(),'1\n00:00:01,525 --> 00:00:03,725\nSKIP\n\n2\n00:00:09,525 --> 00:00:10,625\nSKIP\n\n')
        self.assertEqual(srt_time(360000099),'100:00:00,099')
        data=json.loads(path.with_suffix('.json').read_text())
        self.assertEqual(data['audio_track'],2)
        self.assertEqual(data['intervals'][0],dict(action='skip',start_ms=1525,end_ms=3725))
        self.assertNotIn('secret',str(data))
        self.assertEqual(save(MUTE).name,'Book (2).hushcut.srt')
        self.assertEqual((self.folder/'Book.edl').read_text().splitlines()[0],'1.525 3.725 0')
        self.assertEqual((self.folder/'Book (2).edl').read_text().splitlines()[0],'1.525 3.725 1')
        self.stop.set()
        with self.assertRaises(a.Cancelled):
            save(MUTE)

    def movie(self,ext):
        p=self.folder/('Film'+ext)
        sub=self.folder/'sample.srt'
        sub.write_text('1\n00:00:01,000 --> 00:00:03,000\nHello\n\n')
        info=self.folder/'info.txt'
        info.write_text(';FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=8000\ntitle=Intro\n')
        mkv=ext=='.mkv'
        sp.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=160x90:r=24:d=8',
                '-f','lavfi','-i','sine=f=220:r=48000:d=8',
                '-itsoffset','0.6','-f','lavfi','-i','sine=f=550:r=48000:d=7',
                '-i',str(sub),'-i',str(info),'-map','0:v','-map','1:a','-map','2:a','-map','3:s',
                '-map_chapters','4','-c:v','libx264','-c:a:0','aac','-ac:a:1','6' if mkv else '2',
                '-c:a:1','ac3' if mkv else 'aac','-metadata:s:a:0','language=spa',
                '-metadata:s:a:1','language=eng','-c:s','srt' if mkv else 'mov_text',
                '-f','matroska' if mkv else 'mp4',str(p)],check=True,creationflags=a.QUIET)
        return p

    def test_movie_surround_timing_and_stream_copy(self):
        for ext in ('.mkv','.mp4','.m4v'):
            with self.subTest(ext=ext):
                p=self.movie(ext)
                m=a.probe(p,1)
                self.assertEqual(m['tracks'][1]['tags']['language'],'eng')
                self.assertGreater(m['offset'],.55)
                def render(mode):
                    return a.export(p,m,[(2.,3.)],mode,None,self.stop,lambda *_:None,True)
                with self.assertRaises(ValueError):
                    render('Cut')
                out=render('Mute')
                result=a.probe(out,None)
                self.assertEqual(result['audio'],1)
                self.assertEqual(result['channels'],m['channels'])
                self.assertEqual(result['layout'],m['layout'])
                self.assertEqual(result['tracks'][1]['tags']['language'],'eng')
                self.assertEqual(result['chapters'][0]['tags']['title'],'Intro')
                self.assertAlmostEqual(m['offset'],result['offset'],delta=.04)
                for stream in ('0:v:0','0:a:0','0:s:0'):
                    self.assertEqual(payload(p,stream),payload(out,stream),stream)
                for pos in (.3,2.3,5.7):
                    x=a.clip(out,pos,pos+.2,audio=1,offset=result['offset'])
                    self.assertGreater(len(x),2000)
                    self.assertEqual(float(np.max(abs(x)))<.003,pos==2.3)

    def test_track_cache_and_decoder(self):
        p=self.movie('.mkv')
        class TestRecognizer(recognition.Recognizer):
            def load(self,*_):
                self.device='cpu'
            def infer(self,samples,*_):
                f=np.argmax(abs(np.fft.rfft(samples[:16000])))
                return [(str(f),.1,.3)]
        rec=TestRecognizer()
        def analyze(audio):
            return rec.analyze(p,a.probe(p,audio),'test','CPU',self.stop,lambda *_:None,self.folder)
        one=analyze(0)
        two=analyze(1)
        self.assertEqual(one[0][0][0],'220')
        self.assertEqual(two[0][0][0],'550')
        self.assertEqual(analyze(0)[1],'Cached')
        self.assertEqual(analyze(1)[1],'Cached')

    def test_fast_fallback(self):
        with patch.object(a,'_render',side_effect=[RuntimeError('Unknown encoder aac_mf'),'ok']) as render:
            self.assertEqual(a.export(Path('a.m4a'),{},[(0,1)],'Mute',None,self.stop,print,True),'ok')
            self.assertFalse(render.call_args.args[-1])

if __name__=='__main__':
    unittest.main()
