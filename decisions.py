"""Reapply review choices by occurrence, never by table row or visible search order."""
import json
from recognition import atomic_json,cache_folder

def identity(h):
    start,end = h.original or (h.start,h.end)
    return (*h.source,round(start*1000),round(end*1000)) if h.source else None

def record(h):
    return dict(occurrence=identity(h),enabled=h.enabled,reviewed=h.decided,
                track_ms=[round(h.start*1000),round(h.end*1000)],
                limits_ms=[None if x is None else round(x*1000) for x in h.limits])

def decode(rows):
    """Validate the entire file before applying any decisions."""
    parsed = {}
    if not isinstance(rows,list):
        raise ValueError('Missing edit list.')
    for row in rows:
        if not isinstance(row,dict):
            raise ValueError('Invalid decision.')
        key,times,limits = (row.get(k) for k in ('occurrence','track_ms','limits_ms'))
        if (not isinstance(key,(list,tuple)) or len(key)!=4 or
            not all(type(x) is int and x>=0 for x in key) or key[0]>key[1] or key[2]>=key[3] or
            not isinstance(times,list) or len(times)!=2 or not all(type(x) is int for x in times) or
            not 0<=times[0]<times[1]<=10**10 or
            not isinstance(limits,list) or len(limits)!=2 or
            not all(x is None or type(x) is int and 0<=x<=10**10 for x in limits) or
            limits[0] is not None and limits[0]>times[0] or
            limits[1] is not None and limits[1]<times[1] or
            not all(type(row.get(k)) is bool for k in ('enabled','reviewed')) or tuple(key) in parsed):
            raise ValueError('Invalid or unsupported review data.')
        parsed[tuple(key)] = row
    return parsed

def restore(hits,saved,explicit=False):
    applied = 0
    for h in hits:
        key = identity(h)
        row = saved.get(key)
        if row is None:
            continue
        if explicit or row['reviewed']:
            h.decide(row['enabled'])
        h.start,h.end = (v/1000 for v in row['track_ms'])
        h.limits = tuple(None if v is None else v/1000 for v in row['limits_ms'])
        h.original = (key[2]/1000,key[3]/1000) if tuple(row['track_ms'])!=key[2:] or h.limits!=(None,None) else None
        applied += 1
    return applied

def load(sig,model,audio):
    file = cache_folder(sig,model,audio)/'review.json'
    try:
        data = json.loads(file.read_text(encoding='utf8'))
        if not isinstance(data,dict) or data.get('version')!=1:
            raise ValueError('Unrecognized local review.')
        return decode(data.get('edits'))
    except FileNotFoundError:
        return {}
    except ValueError as exc:
        raise ValueError(f'Damaged review. Rename this file to keep a backup, then reopen the media and load a saved map. {file}') from exc

def save(track):
    if not track.sig or not track.model or track.words is None:
        return
    rows = dict(track.saved_rows)
    for h in (*track.history.values(),*track.hits):
        key = identity(h)
        if key is None:
            continue
        if h.decided or h.original:
            rows[key] = record(h)
        else:
            rows.pop(key,None)
    if rows!=track.saved_rows:
        atomic_json(cache_folder(track.sig,track.model,track.audio)/'review.json',
                    dict(version=1,edits=list(rows.values())))
        track.saved_rows = rows
