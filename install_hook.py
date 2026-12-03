"""Register the intake hook as a user hook; never edit hook trust or permissions."""
import argparse
import datetime
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

LABEL = '需求整理助手：按任务类型整理要求'
ROOT = Path(__file__).resolve().parent


def make_handler(script):
    args = [sys.executable, '-I', str(script)]
    command = subprocess.list2cmdline(args) if os.name == 'nt' else shlex.join(args)
    return {'type': 'command', 'command': command, 'timeout': 3,
            'additionalContextLimit': 2200, 'statusMessage': LABEL}


def install(base, uninstall=False):
    config = base / 'hooks.json'
    script = base / 'hooks/codex-task-intake/prompt_intake.py'
    doc = json.loads(config.read_text(encoding='utf-8-sig')) if config.exists() else {}
    if not isinstance(doc, dict) or not isinstance(doc.get('hooks', {}), dict):
        raise ValueError('hooks.json structure is invalid; original file left unchanged')
    hooks = doc.setdefault('hooks', {})
    groups = hooks.get('UserPromptSubmit', [])
    if not isinstance(groups, list) or any(not isinstance(g, dict) or not isinstance(g.get('hooks'), list) or any(not isinstance(h, dict) for h in g['hooks']) for g in groups):
        raise ValueError('UserPromptSubmit structure is invalid; original file left unchanged')
    # Only replace our own handler. Other events, handlers and matcher fields survive.
    kept = []
    for group in groups:
        handlers = [h for h in group['hooks'] if h.get('statusMessage') != LABEL]
        if handlers or not group['hooks']:
            kept.append({**group, 'hooks': handlers})
    if not uninstall:
        kept.append({'hooks': [make_handler(script)]})
    hooks['UserPromptSubmit'] = kept
    base.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    if not uninstall:
        script.parent.mkdir(parents=True, exist_ok=True)
        for name in ('progress.py', 'panel.html', 'desktop_state.py', 'prompt_intake.py', 'answer_bridge.py'):
            source = ROOT / 'plugins/codex-task-intake/hooks' / name
            destination = script.parent / name
            if destination.exists() and destination.read_bytes() != source.read_bytes():
                shutil.copy2(destination, destination.with_name(name + '.backup-' + stamp))
            temp_script = destination.with_name(name + '.install-' + stamp + '.tmp')
            shutil.copy2(source, temp_script)
            temp_script.replace(destination)
        # Give existing chats a stable current entrypoint even if their plugin catalog is cached.
        shutil.copytree(ROOT/'plugins/codex-task-intake/skills/task-intake',
                        script.parent/'skills/task-intake', dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__'))
        app_source = ROOT / 'plugins/codex-task-intake/app/index.html'
        if app_source.exists():
            app_destination = script.parent / 'app'
            app_destination.mkdir(exist_ok=True)
            temp_app = app_destination / ('index.install-' + stamp + '.tmp')
            shutil.copy2(app_source, temp_app)
            temp_app.replace(app_destination / 'index.html')
    new_text = json.dumps(doc, ensure_ascii=False, indent=2) + '\n'
    if config.exists():
        if config.read_text(encoding='utf-8-sig') == new_text:
            print('Already configured:', config)
            return
        shutil.copy2(config, config.with_name(config.name + '.backup-' + stamp))
    temp = config.with_name('hooks.intake-' + stamp + '.tmp')
    temp.write_text(new_text, encoding='utf-8')
    temp.replace(config)
    print('Removed registration:' if uninstall else 'Registered (trust unchanged):', config)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codex-home', type=Path, default=Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex'))))
    parser.add_argument('--uninstall', action='store_true')
    args = parser.parse_args()
    install(args.codex_home.resolve(), args.uninstall)
