# 桌面模式优先

0.8 起使用独立 Windows 程序。先读 [桌面同步协议](desktop-companion.md)；以下 schema 沿用，update 命令加 `--desktop`，不执行网页打开步骤。仅当用户明确选择旧网页模式时使用下方 URL 流程。

# 当前聊天进度工具协议

用户正常提问即可；以下命令由助手执行。Python标准库提供本地只读应用页，不需额外LLM或前端依赖。默认每个聊天一页，数据保存在已安装脚本旁progress-data目录，业务文件不变。

## 更新

1. 从本轮Hook的“进度工具定位”取python、script和session_id。只能使用本聊天的已验证UUID。沿用已有任务；如需恢复，只读脚本旁progress-data/<session_id>.json，不扫描其他聊天。
2. 在当前工作区work目录写UTF-8状态JSON，名称含session_id。字段：title（任务简称）、action（当前动作或最终验证结果）、blocker（卡点，无则空字符串）、stages（1—12个{name,status}）。状态只允许pending、running、waiting、done、failed。完成阶段必须在前；最多一个当前阶段，必须是首个未完成阶段。waiting必须有具体blocker。
3. 用参数数组或正确shell引用执行：python -I <script> update --session <session_id> --file <状态JSON绝对路径>。不要将用户原话拼接为命令。PowerShell的Python路径带空格时用 & 调用。脚本返回url、status、completed、total。
4. 优先复用open_task_intake打开的应用，其执行进度页会读取同一session。无应用入口时才用open_in_codex的target={type:"browser",url:<返回url>}和placement:"right"打开一次；不要指定其他threadId。CLI缺少面板时给URL和简报，不启动外部浏览器窗口。
5. 每次修改同一状态JSON并重复update；服务复用URL，页面约1.2秒自动读取。当前步骤耗时未知时只显示活动状态，绝不按经过时间增加完成数。

以下仅为格式示例，不能作为实际完成证据：

```json
{"title":"修复保存失败","action":"检查失败请求与校验规则","blocker":"","stages":[{"name":"定位原因","status":"running"},{"name":"修复与验证","status":"pending"}]}
```

## 等待与结束

缺材料时把当前阶段设waiting，并在blocker写清需要哪段日志/哪张截图及用途；前面已完成阶段保留。发现错误设failed，修复后恢复running。所有验收已执行且通过才可全部done；action记录实际验证与结果。未跑验证直接写NOT RUN，不冒充完成。

页面只连接127.0.0.1；会话隔离，随机访问路径，无上传或写HTTP接口，不加载外部资源。不要把包含私密卡点的URL发给其他人。页面关闭后服务无访问约30分钟退出，下次update自动重启并返回新URL；重启系统后也需update恢复。用户主动关闭不要强行重开。

连接中断时页面保留上次状态并提示异常。助手检查update的错误；不要改成假进度或无限重试。缺工具或页面打开被宿主排队时如实报告并用正文继续。此面板显示助手明确写入的真实阶段，不能读取模型隐藏思考，也不保证模型每轮都遵循更新规则。
