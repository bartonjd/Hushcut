"""Diagnostic for the packaged application. Keep all generated media in a temporary folder."""
from pathlib import Path
import threading
import tempfile
import subprocess
import ssl
import numpy as np
from PySide6.QtCore import Qt
from audio_engine import FF, PROBE, QUIET, probe, export, clip, Hit
from recognition import Recognizer, libraries

def run(app,window,arguments):
    window.setAttribute(Qt.WA_DontShowOnScreen)
    window.show()
    app.processEvents()
    assert not window.grab().isNull() and window.styleSheet() + app.styleSheet()
    print('Hushcut',app.applicationVersion(),'interface OK')
    original_theme = window.theme.currentText()
    for name in ('Light','Dark','Harbor'):
        window.theme.setCurrentText(name)
        app.processEvents()
        assert (app.palette().base().color().lightness()<128)==(name=='Dark')
    window.theme.setCurrentText(original_theme)
    print('Light, Dark and Harbor themes OK')
    for tool in (FF[0],PROBE):
        result = subprocess.run([tool,'-version'],capture_output=True,check=True,creationflags=QUIET)
        print(result.stdout.decode(errors='replace').splitlines()[0])
    # Exercise the TLS configuration needed for first-run model downloads.
    import certifi
    ssl.create_default_context(cafile=certifi.where())
    print('Model download TLS configuration OK')
    libraries()
    import ctranslate2, av, onnxruntime, tokenizers
    from faster_whisper.vad import get_vad_model
    from faster_whisper.utils import download_model
    from huggingface_hub import snapshot_download
    get_vad_model()
    print('Speech runtime OK. CUDA devices:',ctranslate2.get_cuda_device_count())
    stop = threading.Event()
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        demo = tmp/'sample.mp3'
        subprocess.run(FF+['-f','lavfi','-i','sine=f=440:d=3:r=44100',str(demo)],
                       check=True,creationflags=QUIET)
        out = export(demo,probe(demo),[(1,2)],'Mute',tmp,stop,lambda *_:None,True)
        samples = clip(out,0,3)
        assert np.max(abs(samples[3000:18000]))>.01
        assert np.max(abs(samples[27000:44000]))<.001
        print('FFmpeg input, render and decoded silence OK')
        from boundaries import refine
        test = Hit(1.85,2.3,'target','')
        refine(out,0,[test],stop,lambda *_:None)
        assert 1.95<test.start<2.05, 'Could not align to the end of a known silence'
        print('Word boundary fit OK')
        from timings import write_recipe
        import json
        recipe = write_recipe(out,probe(out),[test],'Cut',.05,tmp,stop)
        assert json.loads(recipe.read_text())['intervals'][0]['action']=='skip'
        print('Edit recipe OK')
        from jobs import Track
        from audio_engine import index_words,regions
        track = Track(demo,meta=probe(demo),words=[('sample',1.,2.)])
        track.index = index_words(track.words)
        track.rematch('sample')
        window.tracks.append(track)
        window.queue.addItem('sample')
        window.queue.setCurrentRow(0)
        window.review()
        checked = window.wave.spans.copy()
        window.table.item(0,0).setCheckState(Qt.Unchecked)
        assert checked and window.wave.spans==checked
        assert not regions(track.hits,window.pad.value()/1000)
        window.wave.close_player()
        print('Unchecked preview and export exclusion OK')
        if arguments:
            source = Path(arguments[0]).resolve()
            options = arguments[1] if len(arguments)>1 else 'Auto'
            words,device,_ = Recognizer().analyze(source,probe(source),'small.en',
                options,stop,lambda *_:None,cache=tmp)
            assert words, 'No speech detected in diagnostic input'
            print('Recognition OK',device,len(words),'words')
    print('PASS')
