"""Exercise the compiled installer in an isolated Codex home; retain logs for review."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time


def run(executable, args, expected=0):
    result = subprocess.run([str(executable), *args], timeout=240,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if expected == 'failure':
        assert result.returncode != 0, 'Expected an explicit failure exit code'
    else:
        assert result.returncode == expected, (executable, result.returncode)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--setup', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='setup 验证 ', dir=args.work.resolve()))
    app, home = root / '应用 安装', root / 'Codex 数据'
    home.mkdir()
    config = home / 'hooks.json'
    baseline = {'trust': {'unrelated': 'retained'}, 'hooks': {
        'Stop': [{'hooks': [{'type': 'command', 'command': 'keep-stop'}]}],
        'UserPromptSubmit': [{'matcher': 'keep', 'hooks': [{'type': 'command', 'command': 'keep-prompt'}]}]}}
    config.write_text(json.dumps(baseline), encoding='utf-8')
    data = home / 'hooks/codex-task-intake/progress-data/sentinel.json'
    data.parent.mkdir(parents=True)
    data.write_text('{"draft":"keep me"}')
    fixed = ['/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/SP-',
             '/GROUP=IntentBridge Installer Test', '/MERGETASKS=!desktopicon',
             '/DIR=' + str(app), '/CODEXHOME=' + str(home)]
    run(args.setup, [*fixed, '/LOG=' + str(root / 'install.log')])
    assert (app / '需求助手.exe').is_file()
    assert (app / 'source/docs/安装说明.md').is_file()
    state = json.loads((app / 'setup-state.json').read_text(encoding='utf-8'))
    assert state['codexHome'] == str(home)
    assert str(app / 'runtime/python.exe') in state['command']
    installed = config.read_bytes()
    doc = json.loads(installed)
    assert doc['trust'] == baseline['trust']
    assert doc['hooks']['Stop'] == baseline['hooks']['Stop']
    assert doc['hooks']['UserPromptSubmit'][0] == baseline['hooks']['UserPromptSubmit'][0]
    assert len(doc['hooks']['UserPromptSubmit']) == 2
    run(app / '需求助手.exe', ['--self-test'])
    script = home / 'hooks/codex-task-intake/prompt_intake.py'
    hook = subprocess.run([str(app / 'runtime/python.exe'), '-I', str(script)],
                          input=b'{"hook_event_name":"UserPromptSubmit","prompt":"Test"}',
                          capture_output=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
    assert hook.returncode == 0
    assert json.loads(hook.stdout)['hookSpecificOutput']['additionalContext']
    print('PASS: fresh install, embedded Hook execution, packaged UI self-test, config isolation', flush=True)
    run(args.setup, [*fixed, '/LOG=' + str(root / 'upgrade.log')])
    assert config.read_bytes() == installed
    assert data.read_text() == '{"draft":"keep me"}'
    print('PASS: repeat install / upgrade, no duplicate Hook, draft retained', flush=True)
    # A malformed configuration must abort uninstall before the runtime is removed.
    config.write_bytes(b'{broken')
    run(app / 'unins000.exe', ['/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
                            '/LOG=' + str(root / 'uninstall-rejected.log')], expected='failure')
    assert (app / 'runtime/python.exe').exists() and config.read_bytes() == b'{broken'
    config.write_bytes(installed)
    run(app / 'unins000.exe', ['/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
                            '/LOG=' + str(root / 'uninstall.log')])
    for _ in range(30):
        if not (app / 'runtime/python.exe').exists():
            break
        time.sleep(0.1)
    assert not (app / 'runtime/python.exe').exists()
    assert json.loads(config.read_bytes()) == baseline
    assert data.read_text() == '{"draft":"keep me"}'
    print('PASS: failed uninstall aborts safely; successful uninstall removes only own Hook and program', flush=True)
    config.write_bytes(b'{invalid')
    run(args.setup, [*fixed, '/LOG=' + str(root / 'install-rejected.log')], expected='failure')
    assert config.read_bytes() == b'{invalid' and not (app / '需求助手.exe').exists()
    print('PASS: invalid configuration rejected before installing files', flush=True)
    report = {'setup': str(args.setup.resolve()), 'sha256': hashlib.sha256(args.setup.read_bytes()).hexdigest(),
              'result': 'PASS', 'checks': ['install', 'hook', 'ui-self-test', 'upgrade', 'uninstall', 'invalid-config']}
    (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('Logs: ' + str(root), flush=True)


if __name__ == '__main__':
    main()
