# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['C:/Users/A/Documents/Codex/2026-12-02/co-d/outputs/codex-task-intake/desktop/qt_app.py'],
    pathex=['C:/Users/A/Documents/Codex/2026-12-02/co-d/outputs/codex-task-intake/plugins/codex-task-intake/hooks'],
    binaries=[],
    datas=[('C:/Users/A/Documents/Codex/2026-12-02/co-d/outputs/codex-task-intake/desktop/intake.ico', '.'), ('C:/Users/A/Documents/Codex/2026-12-02/co-d/outputs/codex-task-intake/desktop/qml', 'qml')],
    hiddenimports=[],
    hookspath=['C:/Users/A/Documents/Codex/2026-12-02/co-d/outputs/codex-task-intake/desktop/build-hooks'],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineQuick', 'PySide6.QtWebEngineWidgets', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='需求助手',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:/Users/A/Documents/Codex/2026-12-02/co-d/outputs/codex-task-intake/desktop/intake.ico'],
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='需求助手',
)
