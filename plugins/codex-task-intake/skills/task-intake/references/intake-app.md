# 旧版 0.7 网页引导参考

当前默认是 [Windows 桌面模式](desktop-companion.md)：用户在 Codex 交流，程序只展示。不自动启动下方旧版表单和提交流程。

# 提问助手应用协议

## 打开当前聊天

调用插件MCP工具open_task_intake，参数session_id取本轮Hook的已验证UUID。seed仅填已有明确答案的original、context、constraints、acceptance、output；不要把猜测填入。已知项会跳过，引导一次只显示一个问题。工具还提供当前聊天入口；每个聊天拥有自己的应用实例。

UI资源通过官方MCP Apps渲染。用户点击“提交给当前 Codex 聊天”后，使用ui/message，role=user，target=active，send=true。不要创建新聊天，不替用户点击真实任务的提交按钮。接收结果成功才显示已提交；失败/超时保留草稿，不自动重发。

## 进度

继续用progress.py更新当前session状态，应用通过get_task_progress读取。未给会话ID的手动入口仍可引导并提交；在模型用session_id打开应用前，不显示其他会话的进度。不得猜测当前聊天UUID。

## 兼容与诊断

本机需要Node.js 20+运行已打包MCP服务，Python3.10+运行钩子/进度脚本。mcp.json将服务包含在插件内；不要额外注册一个同名独立服务器。

如果本轮工具列表尚未刷新，先核对mcpServerStatus/list的实际发现结果。工具发现不等于页面渲染成功。可创建包含本会话session_id和可选seed的.task-intake JSON文件，用open_in_codex打开；文件入口只接受宿主提供的实际路径。返回queued时不能宣称已显示。

progress.py本地URL下app/是可交互预览：支持填写、草稿与复制，但没有宿主桥接，直接提交禁用。必须明确区分预览与原生应用。不要读写内部会话数据库或借另一个app-server进程续写当前线程来伪装桥接成功。

## 编辑保护

回答可前后切换，未保存输入保留。手工编辑草稿后，修改回答导致重建草稿时需明确确认。新任务也会确认清空当前草稿。已成功提交同一文本后禁用重复提交。暂不确定的字段列为待确认，不编造值。
