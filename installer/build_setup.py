"""Build an offline x64 Setup using an existing desktop build and embedded Python."""
import argparse
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED = {'__pycache__', 'build-cache', 'progress-data', 'backup', 'backups',
            '.git', '.pytest_cache', '.venv', 'bin', 'dist'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iscc', type=Path, required=True)
    parser.add_argument('--python-runtime', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT.parent)
    args = parser.parse_args()
    executable = ROOT / 'desktop/bin/需求助手/需求助手.exe'
    binary = executable.read_bytes()
    offset = struct.unpack_from('<I', binary, 0x3c)[0]
    assert binary[offset:offset+4] == b'PE\0\0' and struct.unpack_from('<H', binary, offset+4)[0] == 0x8664
    assert (args.python_runtime / 'python.exe').is_file()
    args.output.mkdir(parents=True, exist_ok=True)
    build_root = ROOT / 'desktop/build-cache'
    build_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='setup-', dir=build_root) as temp:
        stage = Path(temp)
        shutil.copytree(executable.parent, stage / 'app')
        shutil.copytree(args.python_runtime, stage / 'runtime', ignore=shutil.ignore_patterns('__pycache__'))
        for source in ROOT.rglob('*'):
            relative = source.relative_to(ROOT)
            if not source.is_file() or EXCLUDED.intersection(relative.parts):
                continue
            if source.suffix in {'.pyc', '.log', '.bak'} or source.name == 'desktop.json' or source.name.startswith('.env') or '.backup-' in source.name:
                continue
            target = stage / 'source' / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if relative.as_posix() in {'验证记录.md', 'docs/images/capsule-preview.png'}:
                continue
            shutil.copy2(source, target)
        subprocess.run([str(args.iscc.resolve()), '/Qp', '/DStageDir=' + str(stage.resolve()),
                        '/DOutputDir=' + str(args.output.resolve()), str(ROOT / 'installer/IntentBridge.iss')], check=True)
    output = args.output / 'IntentBridge-v0.17.0-alpha.4-Setup.exe'
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix('.sha256').write_text(digest + '  ' + output.name + '\n', encoding='ascii')
    print(str(output.resolve()))
    print(f'{output.stat().st_size / 1024 / 1024:.1f} MiB; SHA256 {digest}')


if __name__ == '__main__':
    main()
