"""Build the native Qt Quick companion with its Python and Qt runtime."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument('--builder-path', type=Path)
parser.add_argument('--runtime-path', type=Path)
args = parser.parse_args()
if args.builder_path:
    sys.path.insert(0, str(args.builder_path.resolve()))
if args.runtime_path:
    sys.path.insert(0, str(args.runtime_path.resolve()))
import PyInstaller.__main__

root = Path(__file__).resolve().parent
PyInstaller.__main__.run([
    '--noconfirm', '--windowed', '--onedir', '--name', '需求助手',
    '--icon', str(root/'intake.ico'), '--add-data', str(root/'intake.ico')+';.',
    '--add-data', str(root/'qml')+';qml',
    '--additional-hooks-dir', str(root/'build-hooks'),
    '--paths', str(root.parent/'plugins/codex-task-intake/hooks'),
    '--exclude-module', 'tkinter', '--exclude-module', 'PySide6.QtWebEngineCore',
    '--exclude-module', 'PySide6.QtWebEngineQuick', '--exclude-module', 'PySide6.QtWebEngineWidgets',
    '--exclude-module', 'PySide6.QtPdf', '--exclude-module', 'PySide6.QtPdfWidgets',
    '--distpath', str(root/'bin'), '--workpath', str(root/'build-cache'),
    '--specpath', str(root/'build-cache'), str(root/'qt_app.py'),
])
executable = root/'bin/需求助手/需求助手.exe'
report=root/'build-cache/self-test-result.json'
report.unlink(missing_ok=True)
result = subprocess.run([str(executable), '--self-test','--self-test-report',str(report)], timeout=30)
if result.returncode or not report.exists() or json.loads(report.read_text(encoding='utf-8')).get('status')!='passed':
    raise SystemExit('Native packaged self-test failed: '+str(result.returncode))
print('PASS: packaged native application and window lifecycle')
