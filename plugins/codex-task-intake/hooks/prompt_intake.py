"""Supply compact guidance, never rewrite or execute user input."""

import json
import importlib.util
from pathlib import Path
import re
import sys

MAX_INPUT_BYTES = 1_048_576
ACKNOWLEDGEMENTS = frozenset({'继续', '好的', '好', '谢谢', '嗯', 'ok', 'thanks', 'continue'})
ACK_GUIDANCE = '承接当前任务和已有授权，检查随附新材料；短确认不代表无附件或批准待同意事项。继续工作时中文简报当前阶段，并更新本会话已打开的进度页，不重建或覆盖其他任务。纯致谢不新开任务。若在补问，读取当前 skill 及 references/desktop-questions.md 接通本地回答等待。'
GUIDANCE = """需求整理助手（底层辅助规则；保留用户原意、明确选择和已有授权）：
入口：读取进度工具定位中的 skill 入口，自动应用现有 task-intake/SKILL.md 判断任务与调度，不要求用户额外调用 Skill。先区分新任务、补充、纠正、讨论、短确认、取消和已转交稿；讨论只回答，继续承接原任务，取消停止相应工作，收到自己的转交稿不再整理或转发。
复杂度：按影响范围、依赖、风险和缺口选择流程。简单明确任务直接整理并最小执行；复杂任务先查相关项目、AGENTS.md、依赖与测试，说明方案和验收，再按依赖实施。Bug 先取证定位，重构先明确保留行为。已有授权不重复确认。
补问：区分用户要求、已验证事实、假设与缺口；先取可访问证据，不编未知信息。仅缺少会改变方向或验收的信息时一次补问一个关键问题，说明用途并给建议；已有答案不重复问，依赖答案的工作等待，独立检查可继续。确缺截图/日志时用普通聊天具体索取，不索取无关全量日志或密钥。
语言与术语：默认中文，遵从用户语言；技术标识、路径、配置、命令、日志、单位和指定文案保持原样。按真实代码、依赖与必要官方文档动态查证术语，不编译名、不机械翻译全文。不能断言英文更好或更省 Token，不另调模型翻译。
按需规则：复杂术语问题读 references/terminology-standard.md；复杂结构或明确 XML 要求读 references/xml-prompt-template.md；需要完整对照才读 references/prompt-engineering-standard.md。不要每轮全量注入。复杂稿按需分目标、背景、范围、需求、约束、验收和交付；MUST/SHOULD/MAY 区分强度，不改变权限。发现冲突明确处理，不静默忽略。
格式：小任务不强制 XML。实际 XML 必须正确闭合嵌套并转义，用 executionFormat="xml" 发布；格式校验不等于语义正确。只使用已确认要求，未知信息保留缺口，不用模板占位符假装完整。
可见转交：按 references/desktop-companion.md 发布最新 inputRevision 对应的 executionPrompt。信息齐全且当前聊天已有用户直接自动转交授权时，desktop_state.py prepare 后调用 send_message_to_thread 发回本聊天，按真实结果记 sent/failed/uncertain；收到匹配稿后记 received 并执行。没有授权问一次，已有授权不重复问。无工具/结果不明如实说明，不假称发送，不自动重试；面板选择不能决定发送目标或继承授权。用户新补充优先，旧稿失效。
执行与验证：有证据的原因假设后做最小有效检查；同类失败无新证据时换路径或补材料，不盲改。独立读取并行，依赖操作顺序执行，复用有效上下文。检查目标、范围、约束、验收与相关测试，分开报告真实运行、模拟和构建的 PASS/FAIL/BLOCKED/NOT RUN，未验证不称完成。
可见引导：关键补问按 references/desktop-questions.md 发布问答卡并用 answer_script wait 接通等待，不能只追问就结束。用户点击发送后按问题版本正式回传原聊天；未连接保留草稿，不能假称已发送。窗口展示各聊天原话、问题、整理稿、回执与进度。用 desktop_state.py、progress.py --desktop 更新当前聊天；关闭后不强开，不打开网页。长任务约30—60秒简报真实动作和卡点，不编百分比、剩余时间或隐藏推理。整理稿本身是示范，必要时最多解释一个改写点；用户要求直接做或停止教学时停止额外教学。"""


def build_output(event):
    if not isinstance(event, dict) or event.get('hook_event_name') != 'UserPromptSubmit':
        return None
    prompt = event.get('prompt')
    if not isinstance(prompt, str) or not prompt.strip():
        return None
    normalized = prompt.strip().casefold().rstrip('。.!！?？ ')
    # The hook schema does not reliably expose attachments. Let Codex inspect them.
    context = ACK_GUIDANCE if normalized in ACKNOWLEDGEMENTS else GUIDANCE
    session = event.get('session_id')
    if isinstance(session, str) and re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', session):
        # Only validated host metadata is promoted, never user text or arbitrary paths.
        location = {'session_id': session, 'python': sys.executable, 'script': str(Path(__file__).resolve().with_name('progress.py')), 'desktop_script': str(Path(__file__).resolve().with_name('desktop_state.py')), 'answer_script': str(Path(__file__).resolve().with_name('answer_bridge.py'))}
        skill = Path(__file__).resolve().parent/'skills/task-intake/SKILL.md'
        if skill.is_file():location['skill'] = str(skill)
        context += '\n进度工具定位：' + json.dumps(location, ensure_ascii=False)
    return {'hookSpecificOutput': {
        'hookEventName': 'UserPromptSubmit',
        'additionalContext': context,
    }}


def main():
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        return
    try:
        event = json.loads(raw.decode('utf-8-sig'))
    except (ValueError, UnicodeError, RecursionError):
        return
    output = build_output(event)
    if output is not None:
        session = event.get('session_id')
        if isinstance(session, str) and re.fullmatch(r'[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}', session):
            try:
                spec = importlib.util.spec_from_file_location('intake_desktop_state', Path(__file__).resolve().with_name('desktop_state.py'))
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                module.capture_input(module.ROOT, session, event['prompt'])
            except Exception:
                # Display failures must never block a user prompt or expose its contents.
                pass
        sys.stdout.buffer.write((json.dumps(output, ensure_ascii=False) + '\n').encode('utf-8'))


if __name__ == '__main__':
    main()
