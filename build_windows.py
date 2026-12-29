"""Build the Windows x64 single-file distribution in a clean Python 3.12 environment."""
from pathlib import Path
from importlib import metadata
import os
import subprocess
import sys
import tempfile
import hashlib
import zipfile
import urllib.request

ARCHIVE = 'ffmpeg-9.1-essentials_build.zip'
URL = 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/'+ARCHIVE
DIGEST = 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'

def media_tools(root):
    """Fetch the pinned Windows static tools at build time, never at app startup."""
    archive = root/ARCHIVE
    if os.environ.get('HUSHCUT_FFMPEG_ZIP'):
        archive = Path(os.environ['HUSHCUT_FFMPEG_ZIP'])
    else:
        urllib.request.urlretrieve(URL,archive)
    with archive.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=DIGEST:
            raise ValueError('Unexpected FFmpeg archive checksum')
    with zipfile.ZipFile(archive) as z:
        for name in ('ffmpeg.exe','ffprobe.exe'):
            (root/name).write_bytes(z.read(ARCHIVE[:-4]+'/bin/'+name))
        return '\n\nFFmpeg and ffprobe\n'+URL+'\n'+''.join(
            z.read(ARCHIVE[:-4]+'/'+doc).decode('utf8')+'\n' for doc in ('README.txt','LICENSE'))

def build():
    if os.name!='nt':
        raise SystemExit('Run this build on Windows x64.')
    src = Path(__file__).resolve().parent
    dest = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else src/'dist'
    dest.mkdir(parents=True,exist_ok=True)
    from hushcut import VERSION,application,icon
    app = application()
    name = f'Hushcut-v{VERSION}-windows-x64'
    with tempfile.TemporaryDirectory(prefix='hushcut-build-') as temp:
        root = Path(temp)
        ico = root/'Hushcut.ico'
        if not icon().pixmap(80,80).save(str(ico),'ICO'):
            raise RuntimeError('Icon creation failed')
        info = root/'version.txt'
        version = tuple(map(int,VERSION.replace('b','.').split('.')))
        version += (0,)*(4-len(version))
        flags = 2 if 'b' in VERSION else 0
        info.write_text(f"""VSVersionInfo(ffi=FixedFileInfo(filevers={version},prodvers={version},
        mask=0x3f,flags={flags},OS=0x40004,fileType=1,subtype=0,date=(0,0)),
        kids=[StringFileInfo([StringTable('040904B0',[
        StringStruct('FileDescription','Hushcut audio and movie editor'),
        StringStruct('FileVersion','{VERSION}'),StringStruct('ProductName','Hushcut'),
        StringStruct('OriginalFilename','{name}.exe'),StringStruct('ProductVersion','{VERSION}')])]),
        VarFileInfo([VarStruct('Translation',[1033,1200])])])""",encoding='utf8')
        notices = root/'THIRD-PARTY-NOTICES.txt'
        with notices.open('w',encoding='utf8') as out:
            out.write(media_tools(root))
            out.write('Python\n'+(Path(sys.base_prefix)/'LICENSE.txt').read_text(encoding='utf8')+'\n')
            for pkg in sorted(metadata.distributions(),key=lambda d:d.name.lower()):
                if pkg.name.lower() in ('pip','pefile','pywin32-ctypes','altgraph'):
                    continue
                out.write(f'\n\n{pkg.name} {pkg.version}\n')
                for f in pkg.files or []:
                    if f.name.lower().startswith(('license','copying','notice','thirdpartynotices')) and f.suffix.lower() in ('','.txt','.md','.rst'):
                        out.write(pkg.locate_file(f).read_text(encoding='utf8',errors='replace')+'\n')
        args = [sys.executable,'-m','PyInstaller','--noconfirm','--onefile','--windowed',
                '--noupx','--name',name,'--icon',str(ico),'--version-file',str(info),
                '--distpath',str(dest),'--workpath',str(root/'work'),'--specpath',str(root),
                '--collect-data','faster_whisper','--collect-binaries','ctranslate2',
                '--collect-binaries','onnxruntime','--collect-binaries','av',
                '--collect-submodules','av','--copy-metadata','huggingface_hub',
                '--hidden-import','huggingface_hub._snapshot_download',
                '--hidden-import','huggingface_hub.file_download',
                '--hidden-import','huggingface_hub.hf_api',
                '--hidden-import','huggingface_hub.utils',
                '--exclude-module','tkinter','--exclude-module','matplotlib',
                '--exclude-module','torch','--exclude-module','tensorflow']
        # Some Python distributions load a supplemental trust file beside ssl.py.
        import ssl
        bundled_ca = Path(ssl.__file__).with_name('codex-rejected-cas.pem')
        if bundled_ca.is_file():
            args.extend(['--add-data',str(bundled_ca)+os.pathsep+'.'])
        for tool in ('ffmpeg.exe','ffprobe.exe'):
            args.extend(['--add-data',str(root/tool)+os.pathsep+'media'])
        for f in (src/'theme.qss',src/'check.svg',src/'up.svg',src/'down.svg',src/'pending.svg',
                  src/'up_dark.svg',src/'down_dark.svg',notices):
            args.extend(['--add-data',str(f)+os.pathsep+'.'])
        subprocess.run(args+[str(src/'start.pyw')],cwd=src,check=True)
        (dest/'THIRD-PARTY-NOTICES.txt').write_bytes(notices.read_bytes())
    print(dest/(name+'.exe'))

if __name__=='__main__':
    build()
