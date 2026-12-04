# Desktop runtime notices

The Windows Setup distribution additionally includes the official Python 3.13.17 x64 embeddable runtime for Hooks, separate from the desktop runtime. Its license is installed at `runtime/LICENSE.txt`. Upstream: https://www.python.org/downloads/release/python-31317/ . The installer/uninstaller is built with Inno Setup 7.1.1; its license is included in `source/installer/licenses/Inno-Setup-LICENSE.txt` (upstream: https://github.com/jrsoftware/issrc/tree/is-7_1_1).

This native distribution includes Python 3.10.11, PySide6/Shiboken6 and Qt 6.8.3, plus the PyInstaller 6.22.3 bootloader. Qt libraries are dynamically linked and stored as replaceable DLLs in `_internal`; this program does not restrict replacing those libraries or debugging modifications to them. The application source and build instructions are included alongside the binary distribution.

- Python: licenses/Python-3.10.11.txt.
- PyInstaller: licenses/PyInstaller-6.22.3.txt, including its bootloader distribution exception.
- Qt for Python and Qt: the LGPL/GPL license texts and Qt's attribution index are in licenses/Qt-6.8.3/. The Qt components used here are distributed under their applicable open-source terms. See the Qt attribution index for third-party component notices.

Matching upstream sources are available from:

- https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.8.3-src/
- https://download.qt.io/official_releases/qt/6.8/6.8.3/submodules/
- https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v6.8.3
- https://code.qt.io/cgit/qt/qtbase.git/tree/?h=v6.8.3
- https://code.qt.io/cgit/qt/qtdeclarative.git/tree/?h=v6.8.3

The new runtime does not use Tcl/Tk or an embedded browser. The old Tk source is retained only as a reference. Build dependency versions are recorded in requirements-build.txt.
