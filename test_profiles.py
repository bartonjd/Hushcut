"""Local checks for filter policy, context review and portable recipes."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

import audio_engine as a
from language import Policy
from jobs import Track,Batch,Settings
from recognition import signature
from timings import write_recipe,RECIPE,media_id

def transcript(text,policy):
    t = Track(Path('example.m4b'),meta=dict(duration=40,codec='aac'))
    t.words = [(w,i,i+.75) for i,w in enumerate(text.split())]
    t.index = a.index_words(t.words)
    t.rematch(policy.entries(),policy)
    return t

class FilterTests(unittest.TestCase):
    def test_profiles_and_precedence(self):
        def selected(**opts):
            return [h.label for h in transcript('ass hell damn bastard shit tea',Policy(a.DEFAULTS,'tea',**opts)).hits]
        self.assertEqual(selected(),['ass','hell','damn','bastard','shit','tea'])
        self.assertEqual(selected(level='Balanced'),['bastard','shit','tea'])
        self.assertEqual(selected(level='Strong only'),['shit','tea'])
        self.assertEqual(selected(active=False),['tea'])
        self.assertEqual(selected(level='Balanced',allow='shit\ntea'),['bastard','tea'])
        policy = Policy('example\nnew','',level='Balanced',mild=frozenset(['example']))
        self.assertEqual(policy.entries(),'new')
        self.assertEqual(policy.groups()['mild'],['example'])

    def test_context_scope_and_history(self):
        p = Policy(a.DEFAULTS,'')
        t = transcript('Born a bastard he inherited the estate. You bastard he cried. Hell no. Heaven and hell.',p)
        self.assertIn('parentage or inheritance',t.hits[0].reason)
        self.assertIn('insult',t.hits[1].reason)
        self.assertFalse(t.hits[2].pending)
        self.assertTrue(t.hits[3].pending)
        t.hits[0].decide(False)
        t.hits[1].decide(True)
        t.rematch('',Policy('',''))
        t.rematch(p.entries(),p)
        self.assertEqual([(h.enabled,h.pending) for h in t.hits[:2]],[(False,False),(True,False)])
        self.assertTrue(t.hits[3].pending)
        self.assertFalse(transcript('a bastard',Policy(a.DEFAULTS,'',context=False)).hits[0].pending)
        self.assertTrue(transcript('damn',Policy(a.DEFAULTS,'',ask='Damn',context=False)).hits[0].pending)

    def test_kept_word_protected_from_padding(self):
        kept = a.Hit(1.1,1.3,'word','')
        kept.decide(False)
        hits = [a.Hit(0,1,'one',''),kept,a.Hit(1.4,1.9,'two','')]
        self.assertEqual(a.regions(hits,.5),[(0,1.1),(1.3,2.4)])

    def test_recipe_content_and_privacy(self):
        with TemporaryDirectory() as d:
            source = Path(d)/'private.mp4'
            source.write_bytes(b'example')
            alt = source.with_name('renamed.mp4')
            alt.write_bytes(source.read_bytes())
            self.assertEqual(media_id(source),media_id(alt))
            meta = dict(duration=8,movie=True,length=10,offset=.5,audio=1)
            t = transcript('bastard tea tea',Policy(a.DEFAULTS,'tea'))
            def save(mode='Cut'):
                return write_recipe(source,meta,t.hits,mode,.2,None,Event())
            with self.assertRaises(ValueError):
                save()
            t.hits[0].decide(False)
            file = save()
            self.assertEqual(file.name,'private.hushcut.recipe.json')
            data = json.loads(file.read_text())
            self.assertEqual(data['source']['audio_track'],2)
            self.assertEqual(data['intervals'],[dict(start_ms=1300,end_ms=3450,action='skip')])
            self.assertFalse(data['edits'][0]['enabled'])
            for word in ('private','bastard','tea'):
                self.assertNotIn(word,file.read_text())
            self.assertEqual(json.loads(save('Beep').read_text())['tone_hz'],880)
            self.assertEqual(save('Mute').name,'private (3).hushcut.recipe.json')
            self.assertEqual(json.loads(file.read_text()),data)

    def test_batch_holds_uncertain_files(self):
        with TemporaryDirectory() as d:
            t = transcript('bastard tea',Policy(a.DEFAULTS,'tea'))
            t.path = Path(d)/'example.m4b'
            t.path.write_bytes(b'demo')
            opts = Settings('mock','CPU','tea','Mute',.1,'',True,RECIPE)
            worker = Batch([t],opts,False,None)
            events = []
            worker.event.connect(lambda track,kind,data:events.append(kind))
            worker.render(t,t.hits,signature(t.path),t.meta)
            self.assertEqual(events,['review'])
            self.assertFalse(list(Path(d).glob('*.json')))
            for h in t.hits:
                h.decide(False)
            worker.render(t,t.hits,signature(t.path),t.meta)
            self.assertEqual(events[-1],'saved')
            self.assertEqual(json.loads(next(Path(d).glob('*.json')).read_text())['intervals'],[])

    def test_dark_review_decisions_and_persistence(self):
        import hushcut as ui
        app = ui.QApplication.instance() or ui.application()
        with TemporaryDirectory() as d, patch.object(ui,'CONFIG',Path(d)/'prefs.json'), \
                patch.object(ui.Waveform,'load'),patch.object(ui.Waveform,'stop'):
            w = ui.Window()
            try:
                w.theme.setCurrentText('Dark')
                w.level.setCurrentText('Balanced')
                w.custom.setPlainText('tea')
                w.outkind.setCurrentText(RECIPE)
                t = transcript('Born a bastard. Tea. You bastard.',w.policy())
                w.tracks.append(t)
                w.queue.addItem('test')
                w.queue.setCurrentRow(0)
                w.rematch()
                self.assertLess(app.palette().base().color().lightness(),128)
                self.assertEqual(w.save_btn.text(),'Review 2')
                w.save_btn.click()
                self.assertTrue(w.table.isRowHidden(1))
                self.assertEqual(w.table.item(0,2).text(),'*******')
                w.keep_btn.click()
                self.assertEqual(w.table.currentRow(),2)
                w.edit_btn.click()
                self.assertFalse(w.uncertain.isChecked())
                self.assertEqual(w.save_btn.text(),'Save recipes (1)')
                self.assertEqual([h.enabled for h in t.hits],[False,True,True])
            finally:
                w.close()
            again = ui.Window()
            try:
                self.assertEqual(again.theme.currentText(),'Dark')
                self.assertEqual(again.level.currentText(),'Balanced')
                self.assertEqual(again.outkind.currentText(),RECIPE)
                again.theme.setCurrentText('Light')
                self.assertGreater(app.palette().base().color().lightness(),128)
            finally:
                again.close()
                app.processEvents()
