# 意桥 · IntentBridge

意桥是给 Windows 版 Codex 用的需求整理助手。你点发送后，如果一句话有两种做法，意桥会引导 Codex 在动手前问出那个会影响结果的问题。你在原对话回答，Codex 把确认过的要求贴成一份提示词，接着按它做。桌面顶部条跟着当前对话，随时能看是轮到你回答，还是 Codex 正在处理。

**适用环境**　Windows 10/11 x64，已登录并支持 Hook 的 Codex 桌面版。使用当前 Codex 即可，无需额外的模型 API Key。[Windows 安装包](https://github.com/CAl0ne/IntentBridge/releases) · [安装说明](docs/安装说明.md) · [Alpha 4 更新说明](docs/更新说明.md)

## 一句「把订单导出成 CSV」，还差哪个决定？

**你**　帮我把订单导出成 CSV。

**Codex 可以先问**　导出当前筛选结果，还是全部订单？

**你**　只导出筛选后的订单，列顺序跟页面一样。

这个回答同时决定了实现和验收。假如库里有 500 笔订单，页面筛选后有 12 笔，导出的文件就该有 12 行订单，列顺序也要与页面一致。Codex 会把这两项一起写进整理稿。你可以核对它有没有听对，也可以点「复制整理稿」，把同一份要求交给验收的人。范围已经说清时，规则会让 Codex 直接往下做。

![顶部条显示待答，问题是导出筛选结果还是全部订单](docs/images/intentbridge-question.png)

*意桥桌面界面实拍，订单为演示数据。回答就在原来的 Codex 对话里。*

## 和直接聊天、找模板、优化提示词相比

| 你想做的事 | 适合的方式 | 拿订单导出举例 |
| --- | --- | --- |
| 要求已经很清楚，直接开工 | 直接在 Codex 里说 | 把导出范围、列顺序和验收条件发给 Codex，就可以开始实现。[Codex 提示指南](https://developers.openai.com/codex/prompting/) |
| 想借一个好写法 | 在 prompts.chat 搜任务或按类别挑模板 | 找到合适的结构，再把自己的订单字段、筛选条件填进去。[prompts.chat 提示词库](https://prompts.chat/prompts) |
| 想知道两版提示词哪版输出更好 | 用 Prompt Optimizer 对照测试 | 把同一份导出需求写成两个版本，用同一模型比较输出。[Prompt Optimizer 项目说明](https://github.com/linshenkx/prompt-optimizer) |
| 想在当前项目边聊边定范围，定下来就做 | 给 Codex 加上意桥 | 你只回答「当前筛选结果」。这个决定会进入原对话的提示词，验收时还能在顶部条找到。 |

意桥适合那些**开头只有一句想法，中途又会补充细节**的任务。直接聊天也可以请 Codex 先提问、再整理。装上意桥，这套约定会随已发送的需求带入对话，省去每次重写「先问我关键问题，问清再开始」。如果你想把限制改成「只导出选中的几笔」，可以在原对话纠正，工具会将旧稿标为待更新。

## 开了好几个对话，怎么知道哪一个在等你？

回到订单对话，顶部条也会切回这份需求。看到「待答」，就去原对话作决定。看到「进行中」，点开可以查看已经记录的阶段和当前动作。下图中的「1/3」代表三步里完成了一步。

![订单导出的阶段列表，范围已确认，正在生成 CSV，下一步核对行数](docs/images/intentbridge-progress.png)

*在这个示例里，范围已经确认，Codex 正处理备注中的逗号和换行。只想留一行进度就点「收起」，需要整个屏幕时可以隐藏到系统托盘。*

## 提示词里的「角色」会怎么写？

如果你说「顶部条点开时会顿一下」，角色可以写成「熟悉 Qt Quick 和原生窗口管理的 Windows 桌面工程师，分别测量点击到首帧、首帧到动画结束的时间」。换成「帮我给第一次安装的人写更新说明」，更合适的是「能对着截图核准按钮名称、说清点完会看到什么的软件产品编辑」。角色跟着任务和已核实的项目资料走。

## 工作方式与当前限制

意桥在你发送消息后，通过 Codex 的 Hook 提供整理规则。Codex 负责理解、补问和执行。工具把已发送的原话、整理稿和阶段记录存在本机，默认随当前对话切换，也可以手动固定。出现新补充时，上一版整理稿会标为待更新。明确要求转交时，另有带回执和重复保护的转交流程。

问题卡是否出现取决于当前需求、Codex 是否遵循规则以及客户端支持情况。对话跟随已在本机 Windows 商店版 Codex 验证。无法识别当前页面时，可在意桥手动选择对话。

本版为未签名的 Alpha 预发布。已在本机验证安装、重复安装和 Hook 运行。一台 Windows 11 测试机的卸载进程在移除程序及 Hook 后退出异常。全新电脑、多显示器和不同 DPI 组合仍待验证。[已知安装兼容性问题](docs/安装说明.md#已知安装兼容性问题)

## 安装与首次配置

### 推荐：双击 Setup.exe 安装

在 [Releases](https://github.com/CAl0ne/IntentBridge/releases) 下载发行版附件 `IntentBridge-v0.17.0-alpha.4-Setup.exe`，双击并按向导完成安装。若页面还没有该附件，表示安装包尚未上传；GitHub 自动生成的 Source code ZIP 不包含安装程序。

安装包已包含 Python、Qt、桌面程序和需求整理规则，**不需要手动安装这些运行环境或执行安装命令**。

- 环境：Windows 10/11 x64，以及已经安装、登录并支持 Hook 的 Codex。
- 位置：默认安装到 `%LOCALAPPDATA%\Programs\IntentBridge`，支持修改；按当前用户安装。
- 配置：确认向导中的 Codex 数据目录，默认 `%USERPROFILE%\.codex`，有 `CODEX_HOME` 时沿用。安装器自动注册本项目 Hook，保留其他 Hook 和聊天数据。
- 启动：双击桌面「意桥 IntentBridge」。如果 Codex 提示 Hook 信任，请在 Codex 中确认，安装器不会代改信任或权限。

安装成功并信任 Hook 后，在 Codex 发起任务，确认胶囊出现该聊天。关键问题直接在 Codex 回答，查看工具中的总结是否随新补充更新。

详细步骤、升级、卸载、安装日志及可复制的发布说明见 [安装说明](docs/安装说明.md)。

### 可选：从源码手动安装

以下命令在完整项目根目录执行，需要本机 Python，以及提供插件命令的 Codex CLI。使用 Setup.exe 的用户无需重复执行。

```powershell
codex plugin marketplace add .
codex plugin add codex-task-intake@local-task-intake
python install_hook.py
```

`codex-task-intake` 和 `local-task-intake` 是当前配置中的实际名称。脚本安装会使用执行它的 Python 配置 Hook，之后不要移动或删除该 Python 环境。Setup.exe 则使用自己携带的独立运行环境，通过 Hook 加载同一套规则，不要求先注册本地插件源。

如果 Codex 提示确认 Hook 信任，请在 Codex 中按提示处理。安装器不会自动修改信任状态或执行权限。新建聊天后，检查是否出现需求整理规则及任务记录。

手动安装桌面程序：

如果拿到的完整发行包包含 `desktop/bin/需求助手/需求助手.exe` 和 `_internal`，执行：

```powershell
powershell -File desktop/install.ps1
```

随后双击桌面「需求助手」。安装位置为 `%LOCALAPPDATA%/Programs/TaskIntakeDesktop/0.17.0`。请保留发行包中的 `_internal` 目录；不能只复制一个 EXE。

使用源码包时，可按下方步骤构建桌面程序。

### 验证连接

在 Codex 发起一个真实任务，确认胶囊出现该聊天。任务确有关键缺口时，核对 Codex 是否提出有用的问题；直接在 Codex 回答后，查看工具是否把补充合并进原有需求总结，并清除已解决的问题。

更详细的交互说明见 [使用说明](使用说明.md)。

## 从源码运行与构建

本机使用 PySide6 6.8.3、Qt Quick/QML 和 PyInstaller 6.22.3。依赖版本记录在 [requirements-build.txt](desktop/requirements-build.txt)。以下命令在 Windows 项目根目录执行：

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r desktop/requirements-build.txt

# 运行桌面程序
.\.venv\Scripts\python.exe desktop/qt_app.py

# 构建 Windows 程序；构建完成后会执行打包自检
.\.venv\Scripts\python.exe desktop/build.py
```

构建产物位于 `desktop/bin/需求助手/`。构建 Setup.exe 的依赖与命令见 [安装说明](docs/安装说明.md#从源码构建安装器)。Hook 使用独立 Python 3.13.17，桌面运行环境保持不变。

运行现有检查：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe desktop/tests/test_qt.py -v
```

Qt 集成检查会创建测试窗口，使用临时聊天数据，不发送真实聊天消息。界面用例覆盖补问、对话切换、窗口点击区域和动画。

## 项目结构

```text
.agents/plugins/marketplace.json       本地插件源配置
plugins/codex-task-intake/
  hooks/                              输入记录、进度、整理稿和回答协议
  skills/task-intake/                  需求整理入口与按需读取的规范
desktop/
  qml/Main.qml                        胶囊界面
  qt_backend.py                       界面状态与聊天选择
  qt_attachment.py                    窗口跟随、拖动和外部点击收起
  qt_app.py                           桌面程序入口
  tests/                              Qt 集成检查
tests/                                协议与规则检查
installer/                            Setup 构建、配置保护与卸载
install_hook.py                       Hook 安装与移除
```

Hook 记录输入并提供规则，当前 Codex 执行补问和整理，桌面程序读取本地状态。真实消息发送由当前 Codex 调用宿主消息工具完成。项目不通过模拟键盘点击或修改 Codex 内部数据库来发送消息。

## 数据与移除

默认本地数据位于 `%USERPROFILE%/.codex/hooks/codex-task-intake/progress-data`；设置了 `CODEX_HOME` 时使用该目录下的对应位置。内容包括各聊天的原话、整理稿、问题、草稿、发送回执和进度。

这些数据可能包含项目内容，提交代码或反馈问题时请排除实际聊天数据、日志中的敏感信息和密钥。回答与整理稿会按已授权的流程发给 Codex；本地存储不代表整个工作流离线。

通过 Setup.exe 安装时，在 Windows「设置 → 应用」卸载「意桥 IntentBridge」。程序、快捷方式和本次安装注册的 Hook 会移除，聊天草稿与进度保留；其他 Hook 和信任设置不变。

如果采用源码脚本安装，移除 Hook 使用：

```powershell
python install_hook.py --uninstall
```

此命令保留其他 Hook，也保留本地数据；它不是桌面程序和插件的一键卸载器。桌面窗口可直接关闭，后续消息不会强行重开。

## 后续计划

- [ ] 完整验收「原话 → 补问 → 规范整理稿 → 发回 → 执行」，覆盖后续补充和多聊天。
- [ ] 改善发送连接的持续性与恢复流程，核实宿主允许的能力。
- [ ] 提供原话与整理稿对照，以及修改、取消未发送稿件的入口。
- [x] 提供 Windows 安装向导、独立 Hook 运行环境和卸载入口。
- [ ] 改进应用内连接诊断和恢复引导。
- [ ] 在干净 Windows 环境验证安装，并扩大 DPI、显示器和客户端兼容性检查。

## 反馈与许可

反馈问题时，请提供 Windows 与 Codex 版本、复现步骤、期望与实际结果，以及相关错误片段。若涉及发送，请说明界面停在「草稿」「已提交」「已发送」还是「已收到」。

本项目的代码许可证尚未选定。打包所含依赖及其许可证说明见 [第三方组件声明](desktop/THIRD_PARTY_NOTICES.md)。项目许可证确定后会单独添加 `LICENSE`。
