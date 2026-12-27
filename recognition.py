"""Batched speech recognition, one model owner, resumable local checkpoints."""
from __future__ import annotations
import hashlib
import json
import os
import shutil
from pathlib import Path
import sys
import tempfile
import time
import numpy as np
from audio_engine import check, decode, Cancelled

HOME = Path.home()/'.cache'/'hushcut'
CACHE = HOME/'transcripts'
CHUNK = 240
OVERLAP = 2
RATE = 16000
MODELS = {'Small · English':'small.en','Tiny · English':'tiny.en','Turbo · multilingual':'turbo'}
DLLS = []
os.environ.setdefault('HF_HUB_DISABLE_SYMLINKS_WARNING','1')
os.environ.setdefault('HF_HUB_DISABLE_XET','1')
os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY','1')

def libraries():
    if os.name=='nt' and not DLLS:
        roots = [Path(sys.prefix)]
        if getattr(sys,'frozen',False):
            roots.append(HOME/'venv')
        for root in roots:
            for folder in (root/'Lib'/'site-packages'/'nvidia').glob('*/bin'):
                DLLS.append(os.add_dll_directory(str(folder)))
                os.environ['PATH'] = str(folder)+os.pathsep+os.environ['PATH']

def atomic_json(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',encoding='utf8',delete=False) as f:
        tmp = Path(f.name)
        try:
            json.dump(value,f,ensure_ascii=False,separators=(',',':'),allow_nan=False)
            f.close()
            tmp.replace(path)
        finally:
            f.close()
            tmp.unlink(missing_ok=True)

def signature(path):
    stat = path.stat()
    digest = hashlib.sha256(str((path.resolve(),stat.st_size,stat.st_mtime_ns)).encode())
    with path.open('rb') as stream:
        for pos in (0,stat.st_size//2,max(0,stat.st_size-65536)):
            stream.seek(pos)
            digest.update(stream.read(65536))
    return digest.hexdigest()

def chunks(path, offset, audio=0, delay=0):
    """Decode sequentially; keep context either side of each ownership interval."""
    start = max(0,offset-OVERLAP)
    with decode(path,RATE,1,start,fmt='s16le',audio=audio,offset=delay) as stream:
        buf = b''
        while True:
            size = (offset+CHUNK+OVERLAP-start)*RATE*2
            buf += stream.read(size-len(buf))
            if len(buf) <= (offset-start)*RATE*2:
                return
            last = len(buf)<size
            yield offset,start,np.frombuffer(buf,dtype='<i2').astype(np.float32)/32768.,last
            if last:
                return
            offset += CHUNK
            buf = buf[-OVERLAP*2*RATE*2:]
            start = offset-OVERLAP

def cache_folder(sig,model,audio,cache=None):
    return (CACHE if cache is None else cache)/(sig+'-'+model+'-v4'+(f'-audio{audio}' if audio else ''))

def cached_words(folder,meta,cancelled):
    """Read the same checkpoints for passive reopening and for recognition resume."""
    words = []
    offset = 0
    while True:
        if cancelled():
            raise Cancelled()
        try:
            part = json.loads((folder/f'{offset}.json').read_text(encoding='utf8'))
            if not isinstance(part,dict) or not isinstance(part.get('words'),list) or 'last' not in part:
                break
        except (OSError,ValueError):
            break
        words.extend(part['words'])
        if part['last']:
            meta['duration'] = part.get('duration',meta['duration'])
            return words,None
        offset += CHUNK
    return words,offset

class Recognizer:
    def __init__(self):
        self.key = None
        self.pipeline = None
        self.device = ''
        self.fallback = ''

    def load(self, model, device):
        if self.key==(model,device):
            return
        self.pipeline = self.key = None
        libraries()
        import ctranslate2
        from faster_whisper import WhisperModel,BatchedInferencePipeline
        self.fallback = ''
        gpu = device!='CPU' and ctranslate2.get_cuda_device_count()>0
        if gpu and os.name=='nt':
            # A working NVIDIA driver alone is enough to report a CUDA device.
            # Avoid entering native inference with an incomplete CUDA runtime.
            required = ('cublas64_12.dll','cublasLt64_12.dll','cudnn_ops64_9.dll')
            missing = [dll for dll in required if not shutil.which(dll,mode=os.F_OK)]
            if missing:
                self.fallback = 'Missing NVIDIA libraries: '+', '.join(missing)
                if device=='GPU':
                    raise RuntimeError(self.fallback+'. Choose Auto or CPU.')
                gpu = False
        if not gpu and device=='GPU':
            raise RuntimeError('CUDA is unavailable. Choose Auto or CPU.')
        self.device = 'cuda' if gpu else 'cpu'
        folder = HOME/'models'/model
        if (folder/'model.bin').is_file():
            target = str(folder)
        else:
            # Prefer local weights without doing a network check on every start.
            from faster_whisper.utils import download_model
            try:
                target = download_model(model,local_files_only=True)
                if not (Path(target)/'model.bin').is_file():
                    raise FileNotFoundError()
            except (OSError,ValueError):
                target = download_model(model)
        engine = WhisperModel(target,device=self.device,compute_type='float16' if gpu else 'int8',
                        cpu_threads=min(10,os.cpu_count() or 4),num_workers=1)
        self.pipeline = BatchedInferencePipeline(model=engine)
        self.key = (model,device)

    def infer(self, samples, model, stop):
        options = dict(batch_size=12 if self.device=='cuda' else 4,beam_size=1,chunk_length=15,
                       language='en' if model.endswith('.en') else None,
                       word_timestamps=True,condition_on_previous_text=False,
                       vad_filter=True,vad_parameters=dict(min_silence_duration_ms=550,
                       speech_pad_ms=300,threshold=.35))
        # Avoid language detection on completely silent multilingual windows.
        if np.max(np.abs(samples)) < 1e-6:
            return []
        self.pipeline.last_speech_timestamp = 0
        segments,_ = self.pipeline.transcribe(samples,**options)
        words = []
        for s in segments:
            check(stop)
            for w in s.words or []:
                if w.word.strip():
                    words.append((w.word.strip(),float(w.start),float(w.end)))
        return words

    def analyze(self, path, meta, model, device, stop, report, cache=None):
        check(stop)
        sig = signature(path)
        audio = meta.get('audio',0)
        folder = cache_folder(sig,model,audio,cache)
        started = time.monotonic()
        words,offset = cached_words(folder,meta,stop.is_set)
        if offset is None:
            report('Cached',1)
            return words,'Cached',sig
        first = offset
        duration = meta['duration']
        percent = lambda t: min(.99,t/max(1,duration)) if duration else 0
        report('Loading model…' if self.key!=(model,device) else 'Decoding…',percent(offset))
        status = ''
        for pos,start,samples,last in chunks(path,offset,audio,meta.get('offset',0)):
            check(stop)
            if not status:
                try:
                    self.load(model,device)
                except (RuntimeError,OSError) as error:
                    if device!='Auto' or self.device!='cuda':
                        raise
                    self.load(model,'CPU')
                    self.fallback = str(error)
            def message():
                return 'GPU · FP16' if self.device=='cuda' else ('CPU · fallback' if self.fallback else 'CPU · INT8')
            status = message()
            report(status,percent(pos))
            try:
                result = self.infer(samples,model,stop)
            except (RuntimeError,OSError) as error:
                if device!='Auto' or self.device!='cuda':
                    raise
                self.load(model,'CPU')
                self.fallback = str(error)
                status = message()
                report(status,percent(pos))
                result = self.infer(samples,model,stop)
            check(stop)
            end = start+len(samples)/RATE
            # Half-open midpoint ownership avoids most duplicate words in the overlap.
            items = [(text,round(a+start,3),round(min(b+start,end),3))
                     for text,a,b in result if pos <= (a+b)/2+start < (end+.001 if last else pos+CHUNK)]
            if items and words and items[0][0].casefold()==words[-1][0].casefold() and items[0][1]<words[-1][2]:
                items.pop(0)
            if signature(path)!=sig:
                raise RuntimeError('Source changed during analysis. Analyze it again.')
            atomic_json(folder/f'{pos}.json',dict(words=items,last=last,duration=end))
            words.extend(items)
            speed = (end-first)/max(.01,time.monotonic()-started)
            report(f'{status} · {speed:.0f}×',percent(end if last else pos+CHUNK))
            if last:
                meta['duration'] = end
                return words,f'{status} · {speed:.0f}×',sig
        if offset and words:
            return words,'Cached',sig
        raise ValueError('The decoder returned no audio.')
