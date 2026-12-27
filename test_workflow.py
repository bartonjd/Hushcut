"""Exercise the actual window, background scans, saved maps and rendered audio."""
import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtCore import Qt
import audio_engine as a
import recognition as r
import hushcut as ui
from timings import COPY, MUTE, RECIPE, SKIP, load_map

WORDS = [['tea',.5,1.0],['coffee',1.5,2.0],['tea',2.5,3.0]]

class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ui.QApplication.instance() or ui.application()

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.object(ui,'CONFIG',self.root/'prefs.json'))
        self.enterContext(patch.object(r,'CACHE',self.root/'cache'))
        self.enterContext(patch.object(ui.Waveform,'load'))
        self.path = self.root/'sample.mp3'
        subprocess.run(a.FF+['-f','lavfi','-i','sine=f=370:d=4:r=44100',str(self.path)],
                       check=True,creationflags=a.QUIET)
        self.folder = r.cache_folder(r.signature(self.path),'small.en',0)
        r.atomic_json(self.folder/'0.json',dict(words=WORDS,last=True,duration=4.0))
        r.atomic_json(ui.CONFIG,dict(custom='tea\ncoffee',builtin=False,pad=0,fit_custom=False))
        self.open()

    def open(self):
        self.w = w = ui.Window()
        self.addCleanup(w.close)
        w.setAttribute(Qt.WA_DontShowOnScreen)
        w.show()
        w.add_paths([self.path])
        self.wait()
        self.t = w.current()
        self.assertEqual(len(self.t.hits),3,self.t.error)

    def wait(self,allow_error=False):
        deadline = time.monotonic()+15
        while self.w.scans or self.w.busy:
            self.assertLess(time.monotonic(),deadline)
            self.app.processEvents()
            time.sleep(.01)
        self.app.processEvents()
        if not allow_error:
            self.assertFalse([t.error for t in self.w.tracks if t.error])

    def output(self,kind):
        w = self.w
        w.outkind.setCurrentText(kind)
        self.assertTrue(w.save_btn.isEnabled())
        w.save_btn.click()
        self.wait()
        self.assertEqual(w.saved,1,w.message.text())
        return self.t.output

    def load(self,path):
        with patch.object(ui.QFileDialog,'getOpenFileName',return_value=(str(path),'')), \
             patch.object(ui.QMessageBox,'question',return_value=ui.QMessageBox.Yes), \
             patch.object(ui.QMessageBox,'warning',side_effect=AssertionError):
            self.w.load_btn.click()

    def test_reopen_refresh_and_export(self):
        w = self.w
        self.assertEqual(w.run_btn.text(),'Refresh matches')
        w.theme.setCurrentText('Dark')
        w.table.item(1,0).setCheckState(Qt.Unchecked)
        w.table.selectRow(0)
        w.begin.setValue(.60)
        w.close()  # no debounce wait
        self.open()
        w = self.w
        self.assertEqual(w.theme.currentText(),'Dark')
        self.assertEqual(self.t.hits[0].start,.6)
        self.assertEqual(w.table.item(1,0).checkState(),Qt.Unchecked)
        w.run_btn.click()
        self.wait()
        self.assertEqual([h.enabled for h in self.t.hits],[True,False,True])
        w.table.selectRow(1)
        for kind in (MUTE,SKIP,RECIPE):
            out = self.output(kind)
            if kind!=RECIPE:
                self.assertEqual(out.read_text().count('-->'),2)
                self.assertEqual(len(next(p for p in self.root.glob('*.edl')
                                           if p.stem==out.stem.removesuffix('.hushcut')).read_text().splitlines()),2)
                out = out.with_suffix('.json')
            data = json.loads(out.read_text())
            self.assertEqual([e['enabled'] for e in data['edits']],[True,False,True])
            self.assertEqual([(e['start_ms'],e['end_ms']) for e in data['intervals']],[(600,1000),(2500,3000)])
            w.mark(False)
            w.pad.setValue(200)
            self.load(out)
            self.assertEqual(w.pad.value(),0)
            self.assertEqual([h.enabled for h in self.t.hits],[True,False,True])
        w.mode.setCurrentText('Mute')
        samples = a.clip(self.output(COPY),0,4)
        for start,silent in ((.7,True),(1.6,False),(2.6,True)):
            peak = np.max(abs(samples[int(24000*start):int(24000*(start+.2))]))
            self.assertTrue(peak<.005 if silent else peak>.05,peak)

    def test_all_kept_and_bad_map(self):
        w = self.w
        w.mark(False)
        w.outkind.setCurrentText(COPY)
        self.assertFalse(w.save_btn.isEnabled())
        out = self.output(MUTE)
        self.assertEqual(out.read_text(),'')
        self.assertEqual((self.root/'sample.edl').read_text(),'')
        path = out.with_suffix('.json')
        data = json.loads(path.read_text())
        self.assertFalse(data['intervals'])
        w.mark(True)
        self.load(path)
        self.assertFalse(any(h.enabled for h in self.t.hits))
        for field,value in [('model','tiny.en'),('audio_track',2),('sample_sha256','wrong'),
                            ('edits',data['edits'][:-1])]:
            r.atomic_json(path,{**data,field:value})
            with self.assertRaises(ValueError):
                load_map(path,self.t)
        w.close()
        self.open()
        self.assertFalse(any(h.enabled for h in self.t.hits))

    def test_mixed_queue(self):
        w = self.w
        second = self.root/'second.mp3'
        second.write_bytes(self.path.read_bytes())
        w.add_paths([second])
        self.wait()
        w.outkind.setCurrentText(MUTE)
        w.queue.setCurrentRow(0)
        self.assertFalse(w.save_btn.isEnabled())
        w.scope.setCurrentIndex(1)
        original = self.output(MUTE)
        w.scope.setCurrentIndex(0)
        with patch.object(w.engine,'analyze',return_value=(WORDS,'mock',r.signature(second))) as analyze:
            w.auto.setChecked(True)
            w.run_btn.click()
            self.wait()
            self.assertEqual([call.args[0] for call in analyze.call_args_list],[second])
        self.assertEqual(w.saved,1)
        self.assertFalse(w.auto.isChecked())
        self.assertEqual(self.t.output,original)
        self.assertTrue(w.export_plan()[1])
        w.table.item(1,0).setCheckState(Qt.Unchecked)
        self.assertEqual(w.export_plan(),([self.t],False))
        self.assertNotEqual(self.output(MUTE),original)

    def test_partial_cache_and_auto_export(self):
        w = self.w
        w.table.item(2,0).setCheckState(Qt.Unchecked)
        w.custom.setPlainText('coffee')
        w.rematch()
        w.custom.setPlainText('tea\ncoffee')
        w.rematch()
        self.assertEqual([h.enabled for h in self.t.hits],[True,True,False])
        w.clear_queue()
        r.atomic_json(self.folder/'0.json',dict(words=WORDS,last=False,duration=4.0))
        w.add_paths([self.path])
        self.wait()
        self.assertIsNone(w.current().words)
        self.assertEqual(w.current().status,'Resume analysis')
        self.assertFalse(w.save_btn.isVisible())
        w.outkind.setCurrentText(SKIP)
        w.auto.setChecked(True)
        with patch.object(w.engine,'analyze',return_value=(WORDS,'mock',r.signature(self.path))):
            w.run_btn.click()
            self.wait()
        data = json.loads(w.current().output.with_suffix('.json').read_text())
        self.assertEqual([row['enabled'] for row in data['edits']],[True,True,False])
        self.assertEqual([row['start_ms'] for row in data['intervals']],[500,1500])

    def test_changed_media_blocks_export(self):
        w = self.w
        with self.path.open('ab') as stream:
            stream.write(b'changed')
        w.outkind.setCurrentText(MUTE)
        w.save_btn.click()
        self.wait(allow_error=True)
        self.assertIn('changed on disk',self.t.error)
        self.assertTrue(w.needs_scan(self.t))
        self.assertFalse(w.save_btn.isVisible())
        self.assertIsNone(self.t.output)
        self.assertFalse(list(self.root.glob('*.edl')))
