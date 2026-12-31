"""Install only the packaged Contour Pen module for the current Windows user."""
import os,shutil,re
from pathlib import Path

base=Path(__file__).resolve().parent
resource=Path(os.environ['APPDATA'])/'krita'/'pykrita'
config=Path(os.environ['LOCALAPPDATA'])/'kritarc'
source=base/'pykrita'
name='contour_pen'
if __name__=='__main__':
    resource.mkdir(exist_ok=True,parents=True)
    dest=resource/name
    dest.mkdir(exist_ok=True)
    for lib in (source/name).glob('hid*.pyd'):
        if not (dest/lib.name).exists() or (dest/lib.name).read_bytes()!=lib.read_bytes():
            shutil.copyfile(lib,dest/lib.name)
    for file in ('__init__.py','bridge.py','response.py','bosto.py'):
        content=(source/name/file).read_text('utf8')
        if file=='bridge.py':
            content=content.replace(r"Path(r'C:\Zeraviel\projects\Contour')",f'Path({str(base)!r})')
        if file=='response.py':
            assert content==(base/'pen_response.py').read_text('utf8')
        compile(content,file,'exec')
        (dest/file).write_text(content,'utf8')
    shutil.copyfile(source/'contour_pen.desktop',resource/'contour_pen.desktop')
    raw=config.read_bytes()
    newline=b'\r\n' if b'\r\n' in raw else b'\n'
    entry=b'enable_contour_pen=true'
    section=re.search(rb'(?m)^\[python\]\r?$',raw)
    if section:
        pos=raw.find(b'\n',section.start())
        end=raw.find(b'\n[',pos)
        end=len(raw) if end<0 else end
        if pos<0:changed=raw+newline+entry+newline
        elif re.search(rb'(?m)^enable_contour_pen=',raw[pos:end]):
            changed=raw[:pos]+re.sub(rb'(?m)^enable_contour_pen=[^\r\n]*',entry,raw[pos:end])+raw[end:]
        else:changed=raw[:pos]+newline+entry+raw[pos:]
    else:changed=raw+newline+b'[python]'+newline+entry+newline
    if raw!=changed:
        backup=config.with_name('kritarc.before-contour')
        if not backup.exists():backup.write_bytes(raw)
        tmp=config.with_name('kritarc.contour.tmp')
        tmp.write_bytes(changed)
        if config.read_bytes()!=raw:raise RuntimeError('Krita settings changed, retry.')
        tmp.replace(config)
    print('Installed',dest,'enabled:',entry in config.read_bytes())
