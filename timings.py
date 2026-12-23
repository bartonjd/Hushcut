"""Write original-clock playback cues. No transcript or flagged words are stored."""
from pathlib import Path
import json
import os
import tempfile
from audio_engine import check,stamp

COPY = 'Clean copy'
SKIP = 'Skip map'
MUTE = 'Mute map'
OUTPUTS = (COPY,SKIP,MUTE)

def srt_time(ms):
    return f'{stamp(ms//1000)},{ms%1000:03}'

def cues(meta,spans):
    # The recognizer's zero is the first sample of the chosen track.
    offset = meta.get('offset',0)
    duration = meta['duration']
    result = []
    for a,b in sorted(spans):
        left = max(0,round(1000*(a+offset)))
        right = round(1000*((min(b,duration) if duration else b)+offset))
        if right<=left:
            continue
        if result and result[-1][1]>=left:
            result[-1] = (result[-1][0],max(right,result[-1][1]))
        else:
            result.append((left,right))
    return result

def write_map(path,meta,spans,kind,folder,stop,sig):
    check(stop)
    if kind not in (SKIP,MUTE):
        raise ValueError('Unknown timing format.')
    intervals = cues(meta,spans)
    if not intervals:
        raise ValueError('No valid times inside this recording.')
    action = 'SKIP' if kind==SKIP else 'MUTE'
    code = 0 if kind==SKIP else 1
    data = dict(version=1,source=path.name,source_signature=sig,
                duration_ms=round(1000*(meta.get('length') if meta.get('movie') and meta.get('length') else meta['duration'])),
                audio_track=meta.get('audio',0)+1,
                intervals=[dict(start_ms=a,end_ms=b,action=action.lower()) for a,b in intervals])
    srt = ''.join(f'{i}\n{srt_time(a)} --> {srt_time(b)}\n{action}\n\n'
                  for i,(a,b) in enumerate(intervals,1))
    edl = ''.join(f'{a/1000:.3f} {b/1000:.3f} {code}\n' for a,b in intervals)
    files = {'.hushcut.srt':srt,'.hushcut.json':json.dumps(data,indent=2,ensure_ascii=False),'.edl':edl}
    dest = Path(folder) if folder else path.parent
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.hushcut-',dir=dest) as tmp:
        staged = {}
        for ext,body in files.items():
            staged[ext] = Path(tmp)/('map'+ext)
            staged[ext].write_text(body,encoding='utf8',newline='\n')
        for i in range(1,100000):
            name = path.stem+('' if i==1 else f' ({i})')
            targets = {k:dest/(name+k) for k in files}
            if any(t.exists() for t in targets.values()):
                continue
            made = []
            try:
                for ext,source in staged.items():
                    check(stop)
                    target = targets[ext]
                    if os.name=='nt':
                        source.rename(target)
                    else:
                        os.link(source,target)
                    made.append((target,source))
                return targets['.hushcut.srt']
            except Exception as exc:
                for target,source in made:
                    if os.name=='nt':
                        target.rename(source)
                    else:
                        target.unlink()
                if not isinstance(exc,FileExistsError):
                    raise
        raise RuntimeError('Too many playback maps with this name.')
