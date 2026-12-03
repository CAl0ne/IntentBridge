"""No PDF decoder or on-screen keyboard is needed for this read-only UI."""
from pathlib import Path
from PyInstaller.utils.hooks.qt import add_qt6_dependencies

hiddenimports, binaries, datas = add_qt6_dependencies(__file__)
binaries = [entry for entry in binaries if Path(entry[0]).name.lower() not in {'qpdf.dll', 'qtvirtualkeyboardplugin.dll'}]
