"""Audio I/O and edit decision list. All times in seconds; edit intervals are half open."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import contextlib
import json
import os
import re
import shutil
import subprocess as sp
import sys
import tempfile
import unicodedata
import numpy as np

FORMATS = {'.m4b', '.m4a', '.mp3', '.aac', '.ogg'}
MOVIES = {'.mp4','.m4v','.mkv'}
SUPPORTED = FORMATS | MOVIES
QUIET = getattr(sp, 'CREATE_NO_WINDOW', 0)
def media_tool(name):
    if getattr(sys,'frozen',False):
        return str(Path(sys._MEIPASS)/'media'/(name+'.exe'))
    return name

FF = [media_tool('ffmpeg'), '-hide_banner', '-v', 'error', '-nostdin', '-xerror']
PROBE = media_tool('ffprobe')
DEFAULTS = """ass
asshole
assholes
bastard
bastards
bitch
bitches
bitching
bollocks
bullshit
bull shit
cock
crap
cunt
damn
damned
dammit
damn it
dick
dickhead
douchebag
dumbass
dumb ass
fag
faggot
fuck
fucks
fucked
fucker
fuckers
fucking
fuckin
goddamn
god damn
goddammit
hell
jackass
jerkoff
motherfucker
motherfuckers
motherfucking
mother fucker
nigger
nigga
piss
pissed
prick
pussy
shit
shits
shitty
slut
son of a bitch
tit
tits
twat
wanker
whore
wtf"""

class Cancelled(Exception):
    pass

def check(stop):
    if stop.is_set():
        raise Cancelled()

def stamp(t):
    t = int(max(0,t))
    return f'{t//3600:02}:{t//60%60:02}:{t%60:02}'

@dataclass
class Hit:
    start: float
    end: float
    label: str
    context: str
    enabled: bool = True
    original: tuple | None = None
    # Inclusive transcript token positions identify the exact match, even in repeated text.
    source: tuple | None = None
    # A fitted edge can use only the padding inside its detected quiet gap.
    limits: tuple = (None,None)
    category: str = 'custom'
    reason: str = ''
    decided: bool = False

    @property
    def pending(self):
        return bool(self.reason) and not self.decided

    def decide(self,enabled):
        self.enabled = enabled
        self.decided = True

def tokens(s):
    s = unicodedata.normalize('NFKC',s).casefold().replace('’',"'")
    return re.findall(r"[^\W_]+(?:'[^\W_]+)*", s)

def index_words(words):
    return [(piece,i) for i,(w,*_) in enumerate(words) for piece in tokens(w)]

def phrase_tree(entries):
    tree = {}
    for line in entries.splitlines():
        pieces = tokens(line)
        if not pieces:
            continue
        node = tree
        for piece in pieces:
            node = node.setdefault(piece,{})
        node[None] = line.strip()
    return tree

def phrase_ranges(words, tree, index):
    """Yield longest match at each start as inclusive token offsets and a label."""
    for pos,(piece,i) in enumerate(index):
        node = tree.get(piece)
        j = pos
        best = None
        while node:
            if None in node:
                best = (pos,j,node[None])
            j += 1
            if j == len(index) or words[index[j][1]][1] - words[index[j-1][1]][2] > 1.0:
                break
            node = node.get(index[j][0])
        if best:
            yield best

def find_hits(words, entries, index=None):
    """Match token sequences, retaining overlapping matches for later interval union."""
    if index is None:
        index = index_words(words)
    hits = []
    for first,last,name in phrase_ranges(words,phrase_tree(entries),index):
        i,k = index[first][1],index[last][1]
        if hits and hits[-1].start <= words[i][1] and hits[-1].end >= words[k][2]:
            continue
        context = ' '.join(w[0].strip() for w in words[max(i-5,0):k+6])
        hits.append(Hit(words[i][1],max(words[i][1]+.05,words[k][2]),name,context,
                        source=(first,last)))
    return hits

def interval(hit,pad):
    left,right = hit.limits
    return (max(0,hit.start-pad,left or 0),
            min(hit.end+pad,right) if right is not None else hit.end+pad)

def regions(hits, pad):
    spans = sorted(interval(h,pad) for h in hits if h.enabled and not h.pending)
    merged = []
    for a,b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0],max(b,merged[-1][1]))
        else:
            merged.append((a,b))
    # An explicit Keep takes precedence even over a neighboring edit's padding.
    protected = sorted((h.start,h.end) for h in hits if h.decided and not h.enabled)
    if not protected:
        return merged
    result = []
    i = 0
    for a,b in merged:
        while i<len(protected) and protected[i][1]<=a:
            i += 1
        while i<len(protected) and protected[i][0]<b:
            left,right = protected[i]
            if left>a:
                result.append((a,left))
            a = max(a,right)
            if a>=b:
                break
            i += 1
        if a<b:
            result.append((a,b))
    return result

def probe(path, audio=0):
    if path.suffix.lower() not in SUPPORTED:
        raise ValueError("Unsupported media extension")
    if getattr(sys,'frozen',False):
        if not all(Path(tool).is_file() for tool in (FF[0],PROBE)):
            raise RuntimeError("Embedded media tools unavailable. Download a fresh copy of Hushcut.")
    elif not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        raise RuntimeError("Install FFmpeg and ffprobe on PATH first.")
    out = sp.run([PROBE,'-v','error','-show_entries',
        'format=duration,start_time:stream=index,codec_name,codec_type,channels,channel_layout,sample_rate,bit_rate,duration,start_time,profile:stream_tags=language,title,handler_name:stream_disposition=attached_pic,default,comment:chapter=start_time,end_time:chapter_tags=title',
        '-of','json',str(path)],capture_output=True,creationflags=QUIET,timeout=90)
    if out.returncode:
        raise ValueError(out.stderr.decode(errors='replace')[-400:])
    data = json.loads(out.stdout)
    streams = data.get('streams',[])
    tracks = [s for s in streams if s['codec_type']=='audio']
    if not tracks:
        raise ValueError("No readable audio track.")
    if audio is None:
        audio = next((n for n,s in enumerate(tracks) if s.get('disposition',{}).get('default')),0)
    if not 0<=audio<len(tracks):
        raise ValueError("This audio track is no longer available.")
    stream = tracks[audio]
    movie = path.suffix.lower() in MOVIES
    fmt = data.get('format',{})
    origin = float(fmt.get('start_time',0))
    offset = float(stream.get('start_time',origin))-origin if movie else 0
    length = float(fmt.get('duration',0))
    duration = float(stream.get('duration') or max(0,length-offset))
    cover = next((s['index'] for s in streams if s.get('disposition',{}).get('attached_pic')),None)
    return dict(rate=int(stream['sample_rate']),channels=stream['channels'],movie=movie,
        audio=audio,tracks=tracks,streams=streams,offset=offset,length=length,
        layout=stream.get('channel_layout'),codec=stream['codec_name'],duration=duration,
        chapters=data.get('chapters',[]), cover=cover, bitrate=int(stream.get('bit_rate') or 0))

@contextlib.contextmanager
def pipe(cmd, reading):
    # A file for errors avoids deadlocking when a damaged input floods stderr.
    with tempfile.TemporaryFile() as err:
        proc = sp.Popen(cmd,stdout=sp.PIPE if reading else sp.DEVNULL,
                        stdin=sp.DEVNULL if reading else sp.PIPE,
                        stderr=err,creationflags=QUIET,bufsize=1024*256)
        handle = proc.stdout if reading else proc.stdin
        try:
            try:
                yield handle
                handle.close()
            except BrokenPipeError:
                pass
            if proc.wait():
                err.seek(0)
                raise RuntimeError(err.read().decode(errors='replace')[-600:] or 'FFmpeg failed')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            with contextlib.suppress(OSError):
                handle.close()

def decode(path, rate, channels, seek=0, length=None, fmt='f32le',audio=0,offset=0):
    # ADTS lacks an accurate seek index. Decode to the requested offset for raw AAC.
    shift = ['-ss',str(max(0,seek+offset))] if seek else []
    args = ['-i',str(path)]
    args = (args+shift if path.suffix.lower()=='.aac' else shift+args)+['-map',f'0:a:{audio}']
    if length is not None:
        args += ['-t',str(length)]
    return pipe(FF + args + ['-ac',str(channels),'-ar',str(rate),'-f',fmt,'pipe:1'], True)

def edit_block(data, offset, rate, spans, mode):
    """Absolute frame numbers preserve edits and fades across arbitrary block boundaries."""
    n = len(data)
    fade = round(rate*.005)
    keep = None
    for a,b in spans:
        if b+fade <= offset:
            continue
        if a-fade >= offset+n:
            break
        if mode == 'Cut':
            if keep is None:
                keep = np.ones(n,dtype=bool)
            keep[max(0,a-offset):max(0,b-offset)] = False
        elif b>offset and a<offset+n:
            lo,hi = max(0,a-offset),min(n,b-offset)
            if mode == 'Mute':
                data[lo:hi] = 0
            elif mode == 'Beep':
                t = np.arange(lo,hi)+offset-a
                amp = np.minimum(1,np.minimum(t,b-a-t)/max(1,fade))
                data[lo:hi] = (.1*amp*np.sin(2*np.pi*880*t/rate))[:,None]
            else:
                raise ValueError("Unknown edit mode")
        for x,y in ((a-fade,a),(b,b+fade)):
            lo,hi = max(0,x-offset),min(n,y-offset)
            if hi > lo:
                gain = (np.arange(lo,hi)+offset-x)/fade
                data[lo:hi] *= (1-gain if y==a else gain)[:,None]
    return data if keep is None else data[keep]

def clip(path, start, end, rate=24000,audio=0,offset=0):
    with decode(path,rate,1,start,end-start,audio=audio,offset=offset) as stream:
        return np.frombuffer(stream.read(),dtype='<f4').reshape((-1,1))

def chapters_file(chapters, spans, dest):
    def shift(t):
        return round(1000*(t-sum(max(0,min(t,b)-a) for a,b in spans)))
    lines = [';FFMETADATA1']
    for chapter in chapters:
        a,b = [shift(float(chapter[f'{key}_time'])) for key in ('start','end')]
        if b<=a:
            continue
        title = chapter.get('tags',{}).get('title','').replace('\n',' ').replace('\r',' ')
        title = re.sub(r'([\\=;#])',r'\\\1',title)
        lines.extend(['[CHAPTER]','TIMEBASE=1/1000',f'START={a}',f'END={b}',f'title={title}'])
    dest.write_text('\n'.join(lines)+'\n',encoding='utf8')

def encode_args(ext, meta,fast=False):
    if ext == '.mp3':
        speed = ['-compression_level','7'] if fast else []
        return ['-c:a','libmp3lame','-q:a','2']+speed+['-f','mp3']
    if ext == '.ogg':
        if meta['codec']=='opus':
            speed = ['-compression_level','5'] if fast else []
            return ['-c:a','libopus','-b:a',f"{80*meta['channels']}k"]+speed+['-f','ogg']
        return ['-c:a','libvorbis','-q:a','5','-f','ogg']
    if meta['codec']=='alac' and ext != '.aac':
        return ['-c:a','alac','-f','ipod']
    bitrate = max(80000*meta['channels'],min(meta['bitrate'],160000*meta['channels']))
    container = ['-f','adts' if ext=='.aac' else 'ipod']
    if (fast and os.name=='nt' and meta['rate'] in (44100,48000)
            and meta['channels'] in (1,2)):
        target = next((n for n in (96000,128000,160000,192000) if n>=bitrate),192000)
        return ['-c:a','aac_mf','-b:a',str(target)]+container
    speed = ['-aac_coder','fast'] if fast else []
    return ['-c:a','aac','-b:a',str(bitrate)]+speed+container

def movie_args(path,meta,fast):
    """Input 0 is edited PCM. Copy all other source streams in their original order."""
    n = meta['audio']
    stream = meta['tracks'][n]
    args = []
    for s in meta['streams']:
        args += ['-map','0:a:0' if s['index']==stream['index'] else f"1:{s['index']}"]
    spec = f'a:{n}'
    if meta['offset']:
        args += ['-filter:'+spec,f"asetpts=PTS-STARTPTS+({meta['offset']})/TB"]
    args += ['-map_metadata','1','-map_chapters','1','-c','copy',
             '-map_metadata:s:'+spec,'1:s:'+spec]
    # An unfiltered alternate language/commentary remains selectable, never the default.
    for i in range(len(meta['tracks'])):
        args += [f'-disposition:a:{i}','+default' if i==n else '-default']
    title = stream.get('tags',{}).get('title','')
    name = (title+' · ' if title else '')+'Clean'
    args += ['-metadata:s:'+spec,'title='+name,'-metadata:s:'+spec,'handler_name='+name]
    mkv = path.suffix.lower()=='.mkv'
    codec,ch = meta['codec'],meta['channels']
    if codec in ('ac3','eac3') and ch<=6:
        args += ['-c:'+spec,codec,'-b:'+spec,'640k' if ch>2 else '256k']
    elif mkv and (codec!='aac' or ch>2):
        args += ['-c:'+spec,'flac','-compression_level:'+spec,'2' if fast else '5']
    elif codec=='alac':
        args += ['-c:'+spec,'alac']
    else:
        opts = encode_args('.m4a',meta,fast)[:-2]
        args += [s+f':{n}' if s in ('-c:a','-b:a') else
                 '-aac_coder:'+spec if s=='-aac_coder' else s for s in opts]
    return args+['-f','matroska' if mkv else 'mp4']

def export(path, meta, spans, mode, folder, stop, progress,fast=False):
    if meta.get('movie') and mode=='Cut':
        raise ValueError('Choose Mute or Beep to keep video in sync, or export a skip map.')
    try:
        return _render(path,meta,spans,mode,folder,stop,progress,fast)
    except (RuntimeError,BrokenPipeError) as exc:
        if not fast or 'aac_mf' not in str(exc):
            raise
        check(stop)
        return _render(path,meta,spans,mode,folder,stop,progress,False)

def _render(path, meta, spans, mode, folder, stop, progress,fast):
    if not spans:
        return None
    check(stop)
    folder = Path(folder) if folder else path.parent
    folder.mkdir(parents=True,exist_ok=True)
    ext = path.suffix.lower()
    rate,ch = meta['rate'],meta['channels']
    frames = [(round(a*rate),round(b*rate)) for a,b in spans]
    with tempfile.TemporaryDirectory(prefix='.hushcut-',dir=folder) as tmp:
        output = Path(tmp)/('output'+ext)
        movie = meta.get('movie',False)
        audio = meta.get('audio',0)
        args = FF + ['-f','f32le','-ar',str(rate),'-ac',str(ch)]
        if meta['layout'] and meta['layout']!='unknown':
            args += ['-channel_layout',meta['layout']]
        args += ['-i','pipe:0','-i',str(path)]
        cut_chapters = mode=='Cut' and meta['chapters'] and ext in ('.m4b','.m4a','.mp3')
        if cut_chapters:
            info = Path(tmp)/'chapters.txt'
            chapters_file(meta['chapters'],spans,info)
            args += ['-f','ffmetadata','-i',str(info)]
        if movie:
            args += movie_args(path,meta,fast)
        else:
            args += ['-map','0:a:0','-map_metadata','1','-map_chapters','2' if cut_chapters else '1']
        if ext=='.ogg':
            args += ['-map_metadata:s:a:0','1:s:a:0']
        if meta['cover'] is not None and ext in ('.m4b','.m4a','.mp3'):
            args += ['-map',f"1:{meta['cover']}",'-c:v','copy','-disposition:v:0','attached_pic']
        if not movie:
            args += encode_args(ext,meta,fast)
        args += [str(output)]
        offset = left = written = 0
        with decode(path,rate,ch,audio=audio) as stream, pipe(args,False) as sink:
            while True:
                check(stop)
                block = stream.read(4*ch*rate*4)
                if not block:
                    break
                data = np.frombuffer(block,dtype='<f4').reshape((-1,ch))
                while left<len(frames) and frames[left][1]+rate*.005<=offset:
                    left += 1
                right = left
                while right<len(frames) and frames[right][0]<offset+len(data)+rate*.005:
                    right += 1
                if right>left:
                    block = edit_block(data.copy(),offset,rate,frames[left:right],mode).tobytes()
                sink.write(block)
                written += len(block)
                offset += len(data)
                progress(offset/rate,meta['duration'])
            if not written:
                raise ValueError('The selection would leave no audio.')
        check(stop)
        result = probe(output,audio)
        if not output.stat().st_size or result['channels']!=ch or result['rate']!=rate:
            raise RuntimeError('Output verification failed.')
        if movie:
            if (len(result['tracks'])!=len(meta['tracks']) or
                [s['codec_type'] for s in meta['streams']] != [s['codec_type'] for s in result['streams']] or
                abs(result['offset']-meta['offset'])>.09 or
                (meta['length'] and abs(result['length']-meta['length'])>.25)):
                raise RuntimeError('Movie timing or stream verification failed. Try a timing map.')
        if ext in ('.m4a','.m4b') and abs(result['duration']-written/(4*ch*rate))>.1:
            raise RuntimeError('aac_mf duration mismatch' if 'aac_mf' in args else 'Output duration mismatch')
        check(stop)
        for number in range(1,100000):
            target = folder/(path.stem+' - clean'+('' if number==1 else f' ({number})')+ext)
            try:
                # Windows rename refuses to replace existing paths. Hard link on POSIX.
                if os.name=='nt':
                    output.rename(target)
                else:
                    os.link(output,target)
                return target
            except FileExistsError:
                continue
        raise RuntimeError('Too many copies with this name.')
