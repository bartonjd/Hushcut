"""Bounded mono audition clips. Decoding happens off the UI thread."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import math
import tempfile
import wave
import winsound
import numpy as np
from PySide6.QtCore import Qt, Signal, QRectF
from PySide6.QtGui import QPainter,QColor,QPen,QPixmap,QIcon
from PySide6.QtWidgets import QWidget
import audio_engine as audio

def icon():
    pix = QPixmap(80,80)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor('#53e1bd'))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(0,0,80,80,21,21)
    p.setPen(QPen(QColor('#102d36'),6,Qt.SolidLine,Qt.RoundCap))
    for i,h in enumerate([6,15,24,10,18,5]):
        p.drawLine(15+i*10,40-h,15+i*10,40+h)
    p.end()
    return QIcon(pix)

def quieter_original(data,start,rate,spans,db=18):
    """Apply gain only within profanity timestamps, smoothing each transition for 5 ms."""
    result = data.copy()
    gain = 10**(-db/20)
    offset = round(start*rate)
    for a,b in spans:
        left,right = round(a*rate)-offset,round(b*rate)-offset
        lo,hi = max(0,left),min(len(data),right)
        if hi<=lo:
            continue
        fade = max(1,min(round(.005*rate),(right-left)//2))
        t = np.arange(lo,hi)
        weight = np.minimum(1,np.minimum(t-left+1,right-t)/fade)
        result[lo:hi] = data[lo:hi]*(1-(1-gain)*weight[:,None])
    return result

class Waveform(QWidget):
    decoded = Signal(int,object)
    available = Signal(bool)
    rate = 24000
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(110)
        self.setMaximumHeight(154)
        self.pool = ThreadPoolExecutor(1)
        self.cache = tempfile.TemporaryDirectory(prefix='hushcut-preview-')
        self.sequence = 0
        self.data = None
        self.future = None
        self.start = self.end = 0
        self.delay = 0
        self.spans = []
        self.message = ''
        self.decoded.connect(self.accept)

    def reset(self):
        self.sequence += 1
        if self.future:
            self.future.cancel()
        self.stop()
        self.data = None
        self.message = ''
        self.setToolTip('')
        self.available.emit(False)
        self.update()

    def load(self,path,hit,track=0,offset=0):
        self.reset()
        self.delay = offset
        self.start = max(0,hit.start-2.2)
        self.end = min(hit.end+2.2,self.start+30)
        self.message = 'Loading preview…'
        seq = self.sequence
        def ready(future):
            if not future.cancelled():
                self.decoded.emit(seq,future.exception() or future.result())
        self.future = self.pool.submit(audio.clip,path,self.start,self.end,self.rate,track,offset)
        self.future.add_done_callback(ready)

    def accept(self,seq,result):
        if seq!=self.sequence:
            return
        if isinstance(result,Exception) or not len(result):
            self.message = 'Preview unavailable'
            self.setToolTip('Unable to decode this excerpt. Check that the original file is available.')
        else:
            self.data = result
            self.end = self.start+len(result)/self.rate
            self.message = ''
            self.setToolTip('')
            self.available.emit(True)
        self.update()

    def stop(self):
        winsound.PlaySound(None,0)

    def play(self,mode,quiet=(),selection=None):
        if self.data is None:
            return
        self.stop()
        data = self.data
        if mode:
            frames = [(round(a*self.rate),round(b*self.rate)) for a,b in self.spans
                      if a<=self.end and b>=self.start]
            data = audio.edit_block(data.copy(),round(self.start*self.rate),self.rate,frames,mode)
        elif quiet:
            data = quieter_original(data,self.start,self.rate,quiet)
        if selection:
            a,b = selection
            lo,hi = round((a-self.start)*self.rate),round((b-self.start)*self.rate)
            if lo<0 or hi>len(data)+1:
                raise RuntimeError('This edit extends beyond the preview. Shorten the selection to audition it.')
            data = data[lo:hi]
        name = str(Path(self.cache.name)/'sample.wav')
        with wave.open(name,'wb') as f:
            f.setparams((1,2,self.rate,0,'NONE',''))
            f.writeframes((np.clip(data,-1,1)*32767).astype('<i2').tobytes())
        winsound.PlaySound(name,winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)

    def close_player(self):
        self.reset()
        self.pool.shutdown(wait=True,cancel_futures=True)
        self.cache.cleanup()

    def paintEvent(self,event):
        p = QPainter(self)
        w,h = self.width(),self.height()
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#102c36'))
        p.drawRoundedRect(self.rect(),12,12)
        p.setPen(QColor('#a5c2c6'))
        if self.data is None:
            p.drawText(self.rect(),Qt.AlignCenter,self.message or 'Select a match to preview')
            return
        n = max(1,(w-28)//4)
        if not len(self.data):
            return
        n = min(n,len(self.data))
        bins = np.linspace(0,len(self.data),n,endpoint=False,dtype=int)
        amp = np.maximum.reduceat(np.abs(self.data[:,0]),bins)
        amp = (amp/max(.005,float(amp.max())))**.72
        pos = lambda t: 14+(w-28)*(t-self.start)/(self.end-self.start)
        visible = [(a,b) for a,b in self.spans if b>=self.start and a<=self.end]
        for a,b in visible:
            left,right = max(12,pos(a)),min(w-12,pos(b))
            p.fillRect(QRectF(left,10,right-left,h-35),QColor('#533e35'))
            p.setPen(QColor('#ffb27b'))
            for x in (left,right):
                p.drawLine(round(x),10,round(x),h-25)
        mid = (h-15)//2
        for i,y in enumerate(amp):
            x = 14+(i+.5)*(w-28)/n
            inside = any(pos(a)<=x<=pos(b) for a,b in visible)
            p.setPen(QPen(QColor('#ffb27b' if inside else '#61dfc0'),2.3,Qt.SolidLine,Qt.RoundCap))
            dy = max(1,round((mid-15)*float(y)))
            p.drawLine(x,mid-dy,x,mid+dy)
        p.setPen(QColor('#bdd1d4'))
        for x,t in ((12,self.start),(w-72,self.end)):
            p.drawText(x,h-8,audio.stamp(t+self.delay))
