"""Local review regressions. No download, model inference, or sound device needed."""
import re
import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import audio_engine as audio
from jobs import Track
from preview import quieter_original
from review import ReviewIndex,masked_text,BOLD,HIGHLIGHT,OCCURRENCE

def transcript(text,terms):
    t = Track(Path('test.mp3'))
    t.words = [(word,i,i+.5) for i,word in enumerate(text.split())]
    t.index = audio.index_words(t.words)
    t.rematch(terms)
    return t

class ReviewTests(unittest.TestCase):
    def test_edited_button_auditions_unchecked_row_without_changing_export(self):
        import hushcut as h
        import wave
        from PySide6.QtCore import Qt
        app = h.QApplication.instance() or h.application()
        with TemporaryDirectory() as tmp, patch.object(h,'CONFIG',Path(tmp)/'prefs.json'), \
                patch.object(h.Waveform,'load'), patch('preview.winsound.PlaySound'):
            w = h.Window()
            try:
                t = transcript('one two three four','one\ntwo\nthree\nfour')
                t.meta = dict(duration=4,codec='mp3')
                w.tracks.append(t)
                w.queue.addItem('test')
                w.queue.setCurrentRow(0)
                w.review()
                w.pad.setValue(0)
                w.table.selectRow(1)
                w.table.item(2,0).setCheckState(Qt.Unchecked)
                w.wave.start,w.wave.end = 0,4
                w.wave.data = np.full((4*w.wave.rate,1),.3,dtype=np.float32)
                w.wave.available.emit(True)
                def playback(button):
                    button.click()
                    with wave.open(str(Path(w.wave.cache.name)/'sample.wav'),'rb') as f:
                        return f.readframes(f.getnframes())
                original = playback(w.original)
                for method in ('Mute','Beep','Cut'):
                    with self.subTest(method=method):
                        w.mode.setCurrentText(method)
                        w.table.item(1,0).setCheckState(Qt.Checked)
                        checked = playback(w.edited)
                        self.assertNotEqual(checked,original)
                        w.table.item(1,0).setCheckState(Qt.Unchecked)
                        self.assertEqual(playback(w.edited),checked)
                        self.assertEqual(playback(w.original),original)
                        self.assertEqual(w.table.item(1,0).checkState(),Qt.Unchecked)
                        self.assertEqual(w.wave.spans,[(0,.5),(1,1.5),(3,3.5)])
                        self.assertEqual(audio.regions(t.hits,0),[(0,.5),(3,3.5)])
                w.table.selectRow(2)
                self.assertEqual(w.wave.spans,[(0,.5),(2,2.5),(3,3.5)])
            finally:
                w.close()
                app.processEvents()

    def test_partial_mask_each_word_in_phrase(self):
        phrase = "a go red blue apple"
        track = transcript("Vera: A go red-blue Apple! Vera",phrase+'\nVera')
        view = ReviewIndex(track,audio.phrase_tree(phrase))
        label,context = view.rows[1]
        self.assertEqual(label.masked,'* ** *** **** *****')
        self.assertEqual(label.partial,'a g* r** b**e a***e')
        self.assertEqual(context.partial,'Vera: A g* r**-b**e A***e! Vera')
        self.assertEqual(view.rows[0][0].partial,'Vera')
        self.assertEqual(len(context.partial),len(context.raw))

    def test_alt_hover_reveals_only_painted_row(self):
        import hushcut as h
        from PySide6.QtCore import Qt,QEvent,QPointF
        from PySide6.QtGui import QMouseEvent,QKeyEvent,QFocusEvent
        app = h.QApplication.instance() or h.application()
        with TemporaryDirectory() as tmp, patch.object(h,'CONFIG',Path(tmp)/'prefs.json'), \
                patch.object(h.Waveform,'load'), patch.object(h.Waveform,'stop'):
            w = h.Window()
            try:
                w.setAttribute(Qt.WA_DontShowOnScreen)
                w.show()
                w.builtins = 'hidden'
                w.profanity = audio.phrase_tree(w.builtins)
                t = transcript("hidden once then hidden twice",'hidden')
                t.meta = dict(duration=5,codec='mp3')
                w.tracks.append(t)
                w.queue.addItem('test')
                w.queue.setCurrentRow(0)
                w.rematch()
                w.search.setText('hidden')
                app.processEvents()
                table = w.table
                viewport = table.viewport()
                def move(row,mod=Qt.NoModifier):
                    p = QPointF(table.visualItemRect(table.item(row,2)).center())
                    event = QMouseEvent(QEvent.MouseMove,p,p,Qt.NoButton,Qt.NoButton,mod)
                    app.sendEvent(viewport,event)
                def key(down,code=Qt.Key_Alt):
                    modifier = Qt.AltModifier if code==Qt.Key_Alt else Qt.ControlModifier
                    event = QKeyEvent(QEvent.KeyPress if down else QEvent.KeyRelease,
                                      code,modifier if down else Qt.NoModifier)
                    app.sendEvent(w.search,event)
                def shown(row,col=2):
                    return w.delegate.displayed_text(table.model().index(row,col))
                def image(row,col):
                    rect = table.visualItemRect(table.item(row,col))
                    return viewport.grab(rect).toImage()
                move(1)
                self.assertIs(w.status.currentWidget(),w.hover_help)
                self.assertIn('Hold Alt',w.hover_help.text())
                before = [image(i,j) for i in range(2) for j in (2,3)]
                key(True)
                self.assertEqual(w.delegate.revealed,1)
                self.assertEqual(shown(1),'h****n')
                self.assertEqual(shown(1,3),'h****n once then h****n twice')
                self.assertEqual(shown(0),'******')
                self.assertIn('Release Alt',w.hover_help.text())
                self.assertEqual(table.currentRow(),0)
                for j in (2,3):
                    self.assertEqual(image(0,j),before[j-2])
                    self.assertNotEqual(image(1,j),before[j])
                    self.assertNotIn('hidden',table.item(1,j).text())
                    self.assertNotIn('hidden',table.item(1,j).toolTip())
                partial = image(1,2)
                key(True,Qt.Key_Control)
                self.assertIn('Release Ctrl',w.hover_help.text())
                self.assertEqual(shown(1),'hidden')
                self.assertEqual(shown(1,3),'hidden once then hidden twice')
                self.assertEqual(shown(0),'******')
                self.assertNotEqual(image(1,2),partial)
                self.assertNotIn('hidden',table.item(1,2).toolTip())
                self.assertEqual(table.item(1,2).text(),'******')
                key(False,Qt.Key_Control)
                self.assertEqual(image(1,2),partial)
                self.assertEqual(shown(1),'h****n')
                move(0,Qt.AltModifier)
                self.assertEqual(w.delegate.revealed,0)
                self.assertEqual(image(1,2),before[2])
                key(False)
                self.assertEqual(w.delegate.revealed,-1)
                self.assertEqual(image(0,2),before[0])
                key(True,Qt.Key_Control)
                self.assertEqual(shown(0),'******')
                key(True)
                self.assertEqual(shown(0),'hidden')
                key(False)
                self.assertEqual(shown(0),'******')
                key(False,Qt.Key_Control)
                w.message.setText('New status')
                app.sendEvent(viewport,QEvent(QEvent.Leave))
                self.assertIs(w.status.currentWidget(),w.message)
                self.assertEqual(w.message.text(),'New status')
                for target,event in [(viewport,QEvent(QEvent.Leave)),
                                     (table,QFocusEvent(QEvent.FocusOut)),
                                     (w,QEvent(QEvent.WindowDeactivate))]:
                    key(True)
                    key(True,Qt.Key_Control)
                    move(1,Qt.AltModifier|Qt.ControlModifier)
                    self.assertEqual(w.delegate.revealed,1)
                    self.assertEqual(shown(1),'hidden')
                    app.sendEvent(target,event)
                    self.assertEqual(w.delegate.revealed,-1)
                    self.assertEqual(shown(1),'******')
                    self.assertIs(w.status.currentWidget(),w.message)
                    key(False,Qt.Key_Control)
                    key(False)
                w.mask.setChecked(False)
                move(0)
                key(True)
                self.assertEqual(w.delegate.revealed,-1)
                self.assertIs(w.status.currentWidget(),w.message)
                key(False)
                self.assertEqual(table.item(0,2).text(),'hidden')
            finally:
                w.close()
                app.processEvents()

    def test_whole_words_and_overlapping_terms(self):
        t = transcript("Vera saw a Red-Apple, then Vera said HELL! classroom ass.","vera\nred apple\nhell\nass")
        tree = audio.phrase_tree("hell\nass\nred apple")
        view = ReviewIndex(t,tree)
        self.assertEqual([row[0].masked for row in view.rows],['vera','*** *****','vera','****','***'])
        self.assertIn('***-*****,',view.rows[0][1].masked)
        self.assertIn('****! classroom ***.',view.rows[-1][1].masked)
        self.assertEqual(masked_text("Book - HELL, class.mp3",tree),"Book - ****, class.mp3")
        self.assertEqual(view.rows[3][0].highlights(re.compile('ELL',re.I),True),[(1,4)])
        self.assertEqual(view.rows[3][0].highlights(re.compile(r'\*+'),True),[(0,4)])
        self.assertEqual(view.rows[3][0].highlights(re.compile(r'\*+'),False),[])

    def test_partial_phrase_at_context_edge_and_disabled_filter(self):
        t = transcript('go Vera over the hill past red apple today','Vera')
        view = ReviewIndex(t,audio.phrase_tree('red apple'))
        self.assertTrue(view.rows[0][1].masked.endswith('past ***'))
        self.assertEqual(view.quiet_intervals(t),[(6,7.5)])

    def test_quiet_only_inside_profanity(self):
        t = transcript('Vera Hell Vera','Vera\nhell')
        view = ReviewIndex(t,audio.phrase_tree('hell'))
        t.hits[1].enabled = False
        original = np.full((2000,1),.8,dtype=np.float32)
        result = quieter_original(original,.25,1000,view.quiet_intervals(t))
        np.testing.assert_array_equal(original,np.full_like(original,.8))
        np.testing.assert_array_equal(result[:750],original[:750])
        np.testing.assert_array_equal(result[1250:],original[1250:])
        self.assertAlmostEqual(float(20*np.log10(result[900,0]/original[900,0])),-18,places=4)
        t.hits[1].original = (1,1.5)
        t.hits[1].start = 1.1
        self.assertEqual(view.quiet_intervals(t),[(1.1,1.5)])

    def test_view_settings_filter_and_repeated_context(self):
        import hushcut as h
        app = h.QApplication.instance() or h.application()
        with TemporaryDirectory() as tmp, patch.object(h,'CONFIG',Path(tmp)/'prefs.json'), \
                patch.object(h.Waveform,'load'), patch.object(h.Waveform,'stop'):
            w = h.Window()
            try:
                w.builtins = 'hell'
                w.profanity = audio.phrase_tree(w.builtins)
                w.custom.setPlainText('Vera')
                self.assertTrue(w.mask.isChecked())
                self.assertFalse(w.quiet.isChecked())
                t = transcript("Vera and Vera said Hell!",w.entries())
                t.meta = dict(duration=5,codec='mp3')
                w.tracks.append(t)
                w.queue.addItem('test')
                w.queue.setCurrentRow(0)
                w.rematch()
                w.search.setText('vErA')
                cell = w.table.item(1,3)
                self.assertEqual(cell.data(HIGHLIGHT),[(0,4),(9,13)])
                self.assertEqual(cell.data(OCCURRENCE),[(9,13)])
                self.assertIn((0,4),cell.data(BOLD))
                self.assertNotIn('Hell',cell.toolTip())
                w.search.setText('hell')
                w.table.selectRow(2)
                self.assertEqual(w.table.item(2,2).text(),'****')
                self.assertEqual(w.table.item(2,2).data(HIGHLIGHT),[(0,4)])
                w.mask.setChecked(False)
                self.assertEqual(w.table.item(2,2).text(),'hell')
                self.assertEqual(w.table.currentRow(),2)
                w.search.setText('unavailable')
                self.assertIsNone(w.current_hit())
                self.assertFalse(w.original.isEnabled())
                w.quiet.setChecked(True)
            finally:
                w.close()
            again = h.Window()
            try:
                self.assertTrue(again.quiet.isChecked())
                self.assertFalse(again.mask.isChecked())
            finally:
                again.close()
                app.processEvents()
