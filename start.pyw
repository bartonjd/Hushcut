"""Windowed entry point with visible startup errors and a local diagnostic log."""
import ctypes
import os
import sys
import traceback
from pathlib import Path

def report(typ, value, tb):
    traceback.print_exception(typ,value,tb,file=sys.stderr)
    sys.stderr.flush()
    if not testing:
        ctypes.windll.user32.MessageBoxW(None,f"{value}\n\nDetails in {log}",'Hushcut',16)

testing = sys.argv[1:2]==['--self-test']
if getattr(sys,'frozen',False):
    import multiprocessing
    multiprocessing.freeze_support()
    # FFmpeg and ffprobe can be supplied in a bin directory beside the EXE.
    local_bin = Path(sys.executable).parent/'bin'
    if local_bin.is_dir():
        os.environ['PATH'] = str(local_bin)+os.pathsep+os.environ['PATH']
log = (Path.cwd()/'hushcut-self-test.log' if testing else
       Path.home()/'.cache'/'hushcut'/'last-run.log')
log.parent.mkdir(parents=True,exist_ok=True)
sys.stderr = sys.stdout = log.open('w',encoding='utf8',buffering=1)
sys.excepthook = report
from hushcut import application,Window
app = application()
window = Window()
if testing:
    try:
        from self_check import run
        run(app,window,sys.argv[2:])
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)
window.show()
window.add_paths(sys.argv[1:])
sys.exit(app.exec())
