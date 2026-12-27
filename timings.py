"""Write original-clock playback cues. No transcript or flagged words are stored."""
from pathlib import Path
import json
import hashlib
import os
import tempfile
from audio_engine import check,stamp,interval,regions
import decisions

COPY = 'Clean copy'
SKIP = 'Skip map'
MUTE = 'Mute map'
RECIPE = 'Edit recipe'
OUTPUTS = (COPY,RECIPE,SKIP,MUTE)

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
        if meta.get('movie') and meta.get('length'):
            right = min(right,round(1000*meta['length']))
        if right<=left:
            continue
        if result and result[-1][1]>=left:
            result[-1] = (result[-1][0],max(right,result[-1][1]))
        else:
            result.append((left,right))
    return result

def write_map(path,meta,spans,kind,folder,stop,sig,hits=None,pad=0,model=''):
    check(stop)
    if kind not in (SKIP,MUTE):
        raise ValueError('Unknown timing format.')
    if hits is not None:
        if any(h.pending for h in hits):
            raise ValueError('Review uncertain matches before saving a map.')
        spans = regions(hits,pad)
    intervals = cues(meta,spans)
    if not intervals and (not hits or spans):
        raise ValueError('No valid times inside this recording.')
    action = 'SKIP' if kind==SKIP else 'MUTE'
    code = 0 if kind==SKIP else 1
    data = dict(version=1,source=path.name,source_signature=sig,
                duration_ms=round(1000*(meta.get('length') if meta.get('movie') and meta.get('length') else meta['duration'])),
                audio_track=meta.get('audio',0)+1,
                intervals=[dict(start_ms=a,end_ms=b,action=action.lower()) for a,b in intervals])
    if hits is not None:
        data.update(format='hushcut.map',model=model,sample_sha256=media_id(path),
                    action=action.lower(),padding_ms=round(pad*1000),
                    edits=edit_rows(hits,meta,pad,stop))
    srt = ''.join(f'{i}\n{srt_time(a)} --> {srt_time(b)}\n{action}\n\n'
                  for i,(a,b) in enumerate(intervals,1))
    edl = ''.join(f'{a/1000:.3f} {b/1000:.3f} {code}\n' for a,b in intervals)
    files = {'.hushcut.srt':srt,'.hushcut.json':json.dumps(data,indent=2,ensure_ascii=False),'.edl':edl}
    return save_files(path,folder,files,stop)

def media_id(path):
    """Portable change detector using 3 samples, independent of path and timestamps."""
    size = path.stat().st_size
    digest = hashlib.sha256(str(size).encode('ascii'))
    with path.open('rb') as f:
        for pos in (0,size//2,max(0,size-65536)):
            f.seek(pos)
            digest.update(f.read(65536))
    return digest.hexdigest()

def edit_rows(hits,meta,pad,stop):
    offset = meta.get('offset',0)
    duration = (meta.get('length') if meta.get('movie') else None) or meta['duration']
    def clock(t):
        return round(min(duration,max(0,t+offset))*1000)
    events = []
    for h in hits:
        check(stop)
        left,right = interval(h,pad)
        events.append(dict(**decisions.record(h),category=h.category,
                           start_ms=clock(h.start),end_ms=clock(h.end),
                           padded_start_ms=clock(left),padded_end_ms=clock(right)))
    return events

def write_recipe(path,meta,hits,mode,pad,folder,stop,model=''):
    check(stop)
    if any(h.pending for h in hits):
        raise ValueError('Review uncertain matches before saving a recipe.')
    action = {'Mute':'mute','Beep':'beep','Cut':'skip'}[mode]
    offset = meta.get('offset',0)
    duration = (meta.get('length') if meta.get('movie') else None) or meta['duration']
    events = edit_rows(hits,meta,pad,stop)
    playback = [dict(start_ms=a,end_ms=b,action=action) for a,b in cues(meta,regions(hits,pad))]
    data = dict(format='hushcut.recipe',model=model,version=1,timebase='original_media_ms',
                source=dict(sample_sha256=media_id(path),size_bytes=path.stat().st_size,
                            duration_ms=round(duration*1000),audio_track=meta.get('audio',0)+1,
                            audio_offset_ms=round(offset*1000)),
                action=action,padding_ms=round(pad*1000),edits=events,intervals=playback)
    if action=='beep':
        data['tone_hz'] = 880
    return save_files(path,folder,{'.hushcut.recipe.json':json.dumps(data,indent=2)+'\n'},stop)

def load_map(file,track):
    data = json.loads(file.read_text(encoding='utf-8-sig'))
    if (not isinstance(data,dict) or data.get('format') not in ('hushcut.recipe','hushcut.map')
            or data.get('version')!=1 or not data.get('model')):
        raise ValueError('Choose a Hushcut JSON map or recipe saved with beta 5 or later.')
    source = data.get('source') if data['format']=='hushcut.recipe' else data
    if (not isinstance(source,dict) or source.get('sample_sha256')!=media_id(track.path)
            or source.get('audio_track')!=track.audio+1 or data['model']!=track.model):
        raise ValueError('This file belongs to a different recording, track or speech model.')
    rows = decisions.decode(data.get('edits'))
    if not rows or set(rows)!={decisions.identity(h) for h in track.hits}:
        raise ValueError('The matches differ. Restore the same word list and filter level first.')
    duration = track.meta.get('duration')
    if duration and any(row['track_ms'][1]>max(round(duration*1000),key[3])
                        for key,row in rows.items()):
        raise ValueError('A saved edit extends past the end of the recording.')
    pad = data.get('padding_ms')
    action = data.get('action')
    if type(pad) is not int or not 0<=pad<=1000 or action not in ('mute','skip','beep'):
        raise ValueError('Invalid padding or action.')
    return rows,pad,{'mute':'Mute','skip':'Cut','beep':'Beep'}[action]

def save_files(path,folder,files,stop):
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
                return next(iter(targets.values()))
            except Exception as exc:
                for target,source in made:
                    if os.name=='nt':
                        target.rename(source)
                    else:
                        target.unlink()
                if not isinstance(exc,FileExistsError):
                    raise
        raise RuntimeError('Too many playback maps with this name.')
