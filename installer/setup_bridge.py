"""Install only IntentBridge's Hook; leave Codex trust and chat data untouched."""
import argparse
from contextlib import contextmanager, redirect_stdout
import datetime
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

LABEL = '需求整理助手：按任务类型整理要求'
STATE = 'setup-state.json'


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig')) if path.exists() else {}


def validate_config(base):
    doc = read_json(base / 'hooks.json')
    if not isinstance(doc, dict) or not isinstance(doc.get('hooks', {}), dict):
        raise ValueError('hooks.json 格式无效，原文件未修改。')
    groups = doc.get('hooks', {}).get('UserPromptSubmit', [])
    if not isinstance(groups, list) or any(
        not isinstance(g, dict) or not isinstance(g.get('hooks'), list)
        or any(not isinstance(h, dict) for h in g['hooks']) for g in groups
    ):
        raise ValueError('UserPromptSubmit 格式无效，原文件未修改。')
    return doc


def write_json(path, value):
    temporary = path.with_name(path.name + '.intentbridge.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def preflight(install_root, base):
    if not install_root.is_absolute() or not base.is_absolute():
        raise ValueError('安装目录和 Codex 数据目录必须是绝对路径。')
    install_root, base = install_root.resolve(), base.resolve()
    if base == install_root or install_root in base.parents or base in install_root.parents:
        raise ValueError('程序安装目录与 Codex 数据目录不能互相包含。')
    state = read_json(install_root / STATE)
    if state and Path(state['codexHome']).resolve() != base:
        raise ValueError('升级必须沿用原 Codex 数据目录；更换前请先卸载意桥，聊天数据会保留。')
    validate_config(base)
    base.mkdir(parents=True, exist_ok=True)
    probe = base / ('.intentbridge-write-' + str(os.getpid()))
    try:
        probe.write_bytes(b'')
    finally:
        probe.unlink(missing_ok=True)


@contextmanager
def locked(base):
    import msvcrt
    with (base / '.intentbridge-setup.lock').open('a+b') as handle:
        if handle.tell() == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise ValueError('另一个意桥安装进程正在修改配置，请稍后重试。') from None
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def verify_hook(python, base):
    script = base / 'hooks/codex-task-intake/prompt_intake.py'
    result = subprocess.run(
        [str(python), '-I', str(script)],
        input=json.dumps({'hook_event_name': 'UserPromptSubmit', 'prompt': '安装运行检查'}).encode(),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    result.check_returncode()
    output = json.loads(result.stdout.decode('utf-8'))['hookSpecificOutput']
    if output['hookEventName'] != 'UserPromptSubmit' or not output.get('additionalContext'):
        raise ValueError('Hook 未返回有效的需求整理规则。')
    skill = script.parent / 'skills/task-intake'
    for name in ('SKILL.md', 'references/prompt-engineering-standard.md',
                 'references/terminology-standard.md', 'references/xml-prompt-template.md',
                 'references/role-generator.md'):
        if not (skill / name).is_file():
            raise ValueError('缺少规则文件：' + name)


def install(install_root, base):
    preflight(install_root, base)
    source = install_root / 'source/install_hook.py'
    spec = importlib.util.spec_from_file_location('intentbridge_install_hook', source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = base / 'hooks.json'
    with locked(base):
        validate_config(base)
        original = config.read_bytes() if config.exists() else None
        installed = None
        try:
            with redirect_stdout(io.StringIO()):
                module.install(base)
            installed = config.read_bytes()
            verify_hook(sys.executable, base)
            handler = module.make_handler(base / 'hooks/codex-task-intake/prompt_intake.py')
            write_json(install_root / STATE, {
                'product': 'IntentBridge', 'version': '0.17.0-alpha.4',
                'codexHome': str(base), 'command': handler['command'],
            })
        except Exception:
            # Restore only our exact registration, never a concurrent third-party edit.
            if installed is not None and config.read_bytes() == installed:
                if original is None:
                    config.unlink()
                else:
                    temporary = config.with_name('hooks.intentbridge-rollback.tmp')
                    temporary.write_bytes(original)
                    temporary.replace(config)
            raise
    return '已安装程序、规则并通过 Hook 运行检查；Codex 信任和消息通道需在 Codex 中确认。'


def uninstall(install_root):
    state = read_json(install_root / STATE)
    if not state:
        raise ValueError('缺少安装记录，无法安全确定 Hook 归属；请重新运行安装器修复后卸载。')
    base = Path(state['codexHome'])
    config = base / 'hooks.json'
    if not config.exists():
        return '没有已注册的 Hook；聊天数据保留。'
    with locked(base):
        doc = validate_config(base)
        kept, removed = [], False
        for group in doc.get('hooks', {}).get('UserPromptSubmit', []):
            handlers = []
            for handler in group['hooks']:
                if handler.get('statusMessage') == LABEL and handler.get('command') == state['command']:
                    removed = True
                else:
                    handlers.append(handler)
            if handlers or not group['hooks']:
                kept.append({**group, 'hooks': handlers})
        if removed:
            doc['hooks']['UserPromptSubmit'] = kept
            stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
            shutil.copy2(config, config.with_name('hooks.json.backup-' + stamp))
            write_json(config, doc)
    return '已移除本次安装注册的 Hook；其他 Hook、信任设置和聊天数据保留。'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['preflight', 'install', 'uninstall'])
    parser.add_argument('--install-root', type=Path, required=True)
    parser.add_argument('--codex-home', type=Path)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == 'uninstall':
            message = uninstall(args.install_root.resolve())
        else:
            if args.codex_home is None:
                raise ValueError('未指定 Codex 数据目录。')
            if args.action == 'preflight':
                preflight(args.install_root, args.codex_home)
                message = '安装前检查通过。'
            else:
                message = install(args.install_root.resolve(), args.codex_home.resolve())
        args.report.write_text(message, encoding='utf-8-sig')
        return 0
    except Exception as error:
        message = '操作失败：' + str(error)
        args.report.write_text(message, encoding='utf-8-sig')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
