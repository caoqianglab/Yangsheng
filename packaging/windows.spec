# Build from the project root using PyInstaller on x64 Windows.
from pathlib import Path
root = Path(SPECPATH).parent
a = Analysis([str(root/'launch.py')], pathex=[str(root)], binaries=[],
             datas=[(str(root/'yangsheng'/'web'), 'yangsheng/web')],
             hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[],
             excludes=['matplotlib','IPython','pandas','scipy','tkinter','pytest','openpyxl','PyQt5','PySide6'],
             noarchive=False)
pyz = PYZ(a.pure)
def launcher(name,console):
    return EXE(pyz,a.scripts,[],exclude_binaries=True,name=name,debug=False,
        bootloader_ignore_signals=False,strip=False,upx=False,console=console,
        icon=str(root/'packaging'/'Yangsheng.ico'))
gui = launcher('Yangsheng',False)
cli = launcher('Yangsheng-CLI',True)
bundle = COLLECT(gui,cli,a.binaries,a.datas,strip=False,upx=False,name='Yangsheng')
