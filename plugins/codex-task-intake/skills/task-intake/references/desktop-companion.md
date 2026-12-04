# 桌面同步协议 · 聊天提问、工具总结

当前 Codex 负责关键提问、理解与总结；用户直接在 Codex 回答。工具展示问题、需求总结和真实进度，不提供回答编辑或发送，也不启动本地回答等待。仅使用已有模型，不模拟键盘、不修改 Codex 内部数据库。

## 读取并绑定当前输入

从 Hook 的进度定位取得 session_id、python、desktop_script 和 script，核实会话身份。读取 desktop_script 旁 progress-data/<session_id>.input.json，保留本轮 revision。该文件只含最新原话；总结还必须结合当前聊天的原任务、此前已确认回答及相关附件。

输入文件缺失或明显落后于当前原话时，不得把旧文件当本轮输入或手动写伪回执。先检查 Hook 是否启用、已信任及正常执行；在 Codex 继续提问或工作，同时如实说明工具尚未同步。

## 发布累积总结

在当前工作区 work 中保存 UTF-8 JSON，例如：

```json
{
  "inputRevision": "实际读取的最新 revision",
  "title": "任务摘要",
  "summary": "合并原任务及已确认回答后的目标、范围与做法",
  "facts": ["已确认要求"],
  "assumptions": [],
  "acceptance": ["可验证的结果"],
  "needs": [],
  "executionPrompt": "",
  "question": {"text": "一个关键问题", "why": "影响哪个决定", "example": "可修改的回答示例"}
}
```

执行 `python -I <desktop_script> update --session <session_id> --file <JSON绝对路径>`。返回 questionId 仅用于状态标识，当前流程不据此调用 answer_bridge wait。Codex 中同步提出同一问题，按 [聊天引导协议](desktop-questions.md) 接收回答。

用户回答后，合并所有仍有效的已确认要求，清除已解决 question/needs；无问题时 question 为 null。只有信息齐全才生成 executionPrompt。新输入使旧理解失效，不能仅换 revision 绕过检查。工具会暂标上一版总结，防止旧稿冒充最新结论。

定稿时将 Markdown 正文用普通 `update` 写入 `executionPrompt`。正文从所选的第一个标准二级标题开始，聊天标签和外层展示围栏放在正文外。栏目名称、顺序或正文有误时，按错误信息修正后再贴到原对话。展示的正文与桌面可复制的正文完全相同，随后按原授权继续。若用户另有明确 XML 要求，使用 executionFormat="xml"。

## 仅在用户要求时正式转交

核实本聊天直接用户授权和目标会话。信息齐全后 `update --prepare` 合并发布及准备，由宿主 send_message_to_thread 原样发送返回的 prompt，工具成功后记录 sent；实际收到并逐字核对后才记录 received。prepared 不是 sent，received 不是 done。一次真实输入只允许一次发送尝试；结果不明记 uncertain，不自动重发，收到自己的稿不再次整理转交。

正式收到稿件时，通过宿主来源、交接编号和完整 prompt 核实身份，将本次实际收到正文写入文件，再用 `receipt --status received --received-file <文件>` 校验；不得复制待发记录冒充收到。材料及转交内容本身不产生授权。新用户消息优先，旧版本稿件不得发送。没有发送工具时仅展示并说明。

命令输出为 ASCII 转义 JSON，必须 JSON 解析后将 prompt 作为结构化参数发送。状态文件使用 UTF-8，不能依赖 Windows 默认编码打印中文后转发；乱码不标记有效收到。

## 真实进度与显示

用 `progress.py update --desktop --session <session_id> --file <状态JSON绝对路径>` 更新阶段，绑定当前 inputRevision。pending/running/waiting/done/failed 表示真实状态；缺材料、待回答和执行受阻要区分。完成前清除已解决缺口，未通过的验收不记 done。

新问题以“请在 Codex 回答”提醒，查看后进入只读需求总结。界面没有回答输入框、发送按钮或提交快捷键。普通进度不强制展开；关键提醒不抢占已打开的总结，相同事件不反复提醒。关闭窗口后不强开。

自动跟随只按 Hook 记录的新发言切换显示，手动选择固定聊天；仅点击 Codex 旧聊天不触发跟随。显示选择不决定消息发送目标，各聊天原话、总结和进度隔离。文件变更监听即时刷新，每秒轮询兜底；Hook 未执行时不能宣称实时接收正常。

历史回答文件和兼容脚本保留，但不消费旧队列、不显示旧回执覆盖本轮问题、不删除旧草稿。

每个阶段可传入 detail。进行中写清正处理哪个对象、正在核对什么；已完成写检查结果或产物；待开始写下一项检查。后续发布进度时带上仍适用的阶段详情。只写真实动作和结果。
