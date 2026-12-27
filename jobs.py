"""One inference worker with independent, bounded export jobs."""
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from dataclasses import dataclass,field
from pathlib import Path
import threading
import os
from time import monotonic
from PySide6.QtCore import QThread, Signal
from audio_engine import check, probe, regions, export, find_hits, index_words, Cancelled, MOVIES
from recognition import signature, Recognizer, cache_folder, cached_words
import decisions
from timings import COPY,RECIPE,write_map,write_recipe
from language import Policy
from boundaries import custom_hits,refine

@dataclass(eq=False)
class Track:
    path: Path
    meta: dict = field(default_factory=dict)
    words: list | None = None
    index: list = field(default_factory=list)
    hits: list = field(default_factory=list)
    sig: str = ''
    model: str = ''
    runtime: str = ''
    status: str = 'Waiting'
    output: Path | None = None
    error: str = ''
    audio: int = 0
    choices: list = field(default_factory=list)
    history: dict = field(default_factory=dict)
    saved_rows: dict = field(default_factory=dict)
    saved_export: tuple | None = None
    revision: int = 0
    needs_analysis: bool = False

    def rematch(self, entries, policy=None):
        if self.words is not None:
            for h in self.hits:
                self.history[h.source] = h
            self.hits = find_hits(self.words,entries,self.index)
            if policy:
                policy.classify(self.hits,self.words,self.index)
            decisions.restore(self.hits,self.saved_rows)
            for h in self.hits:
                prev = self.history.get(h.source)
                if prev:
                    if prev.decided or (not prev.reason and not prev.enabled):
                        h.decide(prev.enabled)
                    h.start,h.end,h.original = prev.start,prev.end,prev.original
                    h.limits = prev.limits

@dataclass(frozen=True)
class Settings:
    model: str
    device: str
    entries: str
    mode: str
    pad: float
    folder: str
    automatic: bool
    output: str = COPY
    fast: bool = True
    fit_custom: bool = True
    profanity: str = ''
    policy: Policy | None = None

class MediaScan(QThread):
    """Only open complete transcripts here. Never start recognition or export on drop."""
    result = Signal(object,object)
    def __init__(self,tracks,model,selected=False):
        super().__init__()
        self.tracks = tracks
        self.model = model
        self.selected = selected

    def run(self):
        for track in self.tracks:
            if self.isInterruptionRequested():
                return
            try:
                sig = signature(track.path)
                default_movie = not self.selected and track.path.suffix.lower() in MOVIES
                info = probe(track.path,None if default_movie else track.audio)
                audio = info['audio']
                words,remaining = cached_words(cache_folder(sig,self.model,audio),info,self.isInterruptionRequested)
                if remaining is None:
                    info['_review'] = (sig,words,index_words(words),decisions.load(sig,self.model,audio))
                elif remaining:
                    info['_partial'] = True
            except Cancelled:
                break
            except Exception as exc:
                info = str(exc)
            self.result.emit(track,info)

class Batch(QThread):
    event = Signal(object,str,object)
    def __init__(self,tracks,options,analyze,engine):
        super().__init__()
        self.tracks = tracks
        self.opts = options
        self.analyze = analyze
        self.engine = engine
        self.stop = threading.Event()

    def render(self, track, hits, sig, meta):
        try:
            check(self.stop)
            if any(h.pending for h in hits):
                self.event.emit(track,'review',None)
                return
            spans = regions(hits,self.opts.pad)
            if not spans and (self.opts.output==COPY or not hits):
                self.event.emit(track,'skip',None)
                return
            if signature(track.path)!=sig:
                raise RuntimeError('Audio changed on disk. Analyze again before exporting.')
            updated = 0
            def show(now,total):
                nonlocal updated
                if monotonic()-updated>.15:
                    self.event.emit(track,'progress',('Exporting',min(.99,now/total) if total else 0))
                    updated = monotonic()
            if self.opts.output==COPY:
                path = export(track.path,meta,spans,self.opts.mode,self.opts.folder,self.stop,show,self.opts.fast)
            elif self.opts.output==RECIPE:
                path = write_recipe(track.path,meta,hits,self.opts.mode,self.opts.pad,self.opts.folder,self.stop,self.opts.model)
            else:
                path = write_map(track.path,meta,spans,self.opts.output,self.opts.folder,self.stop,sig,
                                 hits,self.opts.pad,self.opts.model)
            self.event.emit(track,'saved',path)
        except Cancelled:
            self.event.emit(track,'cancel',None)
        except Exception as exc:
            self.event.emit(track,'error',str(exc))

    def run(self):
        pending = set()
        workers = min(4,max(1,(os.cpu_count() or 4)//4)) if self.opts.fast else 2
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for track in self.tracks:
                try:
                    check(self.stop)
                    if self.analyze:
                        def show(label,fraction,t=track):
                            self.event.emit(t,'progress',(label,fraction))
                        show('Reading audio…',0)
                        meta = probe(track.path,track.audio)
                        words,device,sig = self.engine.analyze(track.path,meta,self.opts.model,
                                                        self.opts.device,self.stop,show)
                        check(self.stop)
                        index = index_words(words)
                        hits = find_hits(words,self.opts.entries,index)
                        if self.opts.policy:
                            self.opts.policy.classify(hits,words,index)
                        saved = decisions.load(sig,self.opts.model,track.audio)
                        decisions.restore(hits,saved)
                        if (sig==track.sig and track.model==self.opts.model and track.words is not None
                                and track.meta.get('audio',0)==track.audio):
                            from dataclasses import replace
                            hits = [replace(h) for h in track.hits]
                        if self.opts.fit_custom:
                            candidates = list(custom_hits(hits,words,index,self.opts.profanity))
                            refine(track.path,track.audio,candidates,self.stop,show)
                        self.event.emit(track,'ready',(meta,words,index,hits,sig,self.opts.model,device,saved))
                        if not self.opts.automatic:
                            continue
                    else:
                        meta,hits,sig = track.meta,track.hits,track.sig
                    if len(pending)>=workers:
                        _,pending = wait(pending,return_when=FIRST_COMPLETED)
                    check(self.stop)
                    pending.add(pool.submit(self.render,track,hits,sig,meta))
                except Cancelled:
                    self.event.emit(track,'cancel',None)
                except Exception as exc:
                    self.event.emit(track,'analysis_error' if self.analyze else 'error',str(exc))
