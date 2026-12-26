"""Find conservative edit boundaries in short, local sections of speech."""
from __future__ import annotations

import numpy as np
from audio_engine import check,phrase_ranges,phrase_tree

def fit(hit, audio, rate, origin):
    """Snap each edge only if a distinct quiet gap borders the target speech."""
    start,end = hit.original or (hit.start,hit.end)
    width = end-start
    step = max(1,round(rate*.005))
    dt = step/rate
    raw = np.asarray(audio,dtype=np.float32).reshape(-1)
    if len(raw)<step*10 or width<.09:
        return False
    frames = raw[:len(raw)//step*step].reshape(-1,step)
    level = np.sqrt(np.mean(frames*frames,axis=1))
    times = origin+(np.arange(len(level))+.5)*dt
    def boundary(edge,direction):
        # Work in time running from the adjacent word toward the target.
        d = direction*(times-edge)
        local = np.abs(d)<.40
        if not np.any(local):
            return edge,None
        peak = level[local].max()
        if peak<.002:
            return edge,None
        quiet = level < min(.009,peak*.035)
        changes = np.flatnonzero(np.diff(np.r_[False,quiet,False]))
        choices = []
        for first,last in changes.reshape(-1,2):
            if (last-first)*dt<.024:
                continue
            lo,hi = sorted((direction*(origin+first*dt-edge),direction*(origin+last*dt-edge)))
            # Leave a margin for short plosives and refuse a large inward move.
            if hi<-.18 or hi>min(.195,.43*width):
                continue
            if not np.any((d>=hi)&(d<min(hi+.135,width*.85))&(level>peak*.075)):
                continue
            # Avoid dropping a whole isolated syllable by jumping over two pauses.
            if hi>.075 and np.count_nonzero((d>0)&(d<lo-.010)&quiet)*dt>=.020:
                continue
            # Aim just outside speech and keep padding clear of neighboring speech.
            point = hi-min(.012,(hi-lo)*.4)
            limit = lo+min(.010,(hi-lo)*.35)
            choices.append((abs(point),round(float(edge+direction*point),3),
                            round(float(edge+direction*limit),3)))
        if not choices:
            return edge,None
        _,point,limit = min(choices)
        return point,limit
    a,left = boundary(start,1)
    b,right = boundary(end,-1)
    if (left is None and right is None) or b-a<max(.065,width*.48):
        return False
    hit.original = (start,end)
    hit.start,hit.end = max(0,a),b
    hit.limits = left,right
    return True

def custom_hits(hits,words,index,profanity):
    # Protect any overlapping listed phrase, including one inside a custom phrase.
    protected = set()
    for first,last,_ in phrase_ranges(words,phrase_tree(profanity),index):
        protected.update(range(first,last+1))
    for hit in hits:
        if hit.source and not hit.original:
            first,last = hit.source
            if protected.isdisjoint(range(first,last+1)):
                yield hit

def refine(path,track,hits,stop,report):
    """One demuxer per file. Seek to matches without a full second decode pass."""
    if not hits or path.suffix.lower()=='.aac':
        return
    import av
    try:
        with av.open(str(path)) as media:
            stream = media.streams.audio[track]
            base = stream.start_time or 0
            for i,hit in enumerate(hits):
                check(stop)
                if i%20==0:
                    report('Fitting custom words',i/len(hits))
                if hit.end-hit.start>25:
                    continue
                start = max(0,hit.start-.56)
                media.seek(base+int(start/stream.time_base),stream=stream)
                converter = av.AudioResampler(format='fltp',layout='mono',rate=16000)
                parts = []
                origin = None
                for frame in media.decode(stream):
                    if frame.pts is None:
                        break
                    when = float(frame.pts*frame.time_base-base*stream.time_base)
                    if when+frame.samples/frame.sample_rate<start:
                        continue
                    if origin is None:
                        origin = when
                    parts.extend(f.to_ndarray()[0] for f in converter.resample(frame))
                    if when>hit.end+.45:
                        break
                if parts and origin<=hit.start and abs(origin+sum(map(len,parts))/16000-when)<.15:
                    fit(hit,np.concatenate(parts),16000,origin)
    except (av.FFmpegError,ValueError,IndexError,OSError):
        # Seeking is optional. Preserve recognition times for unsupported streams.
        return
