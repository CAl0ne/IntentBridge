# 意桥 · IntentBridge

**把你的想法，变成 AI 能执行的需求。**

意桥是配合 Codex 使用的 Windows 桌面需求整理助手。你用熟悉的语言描述想法，助手结合当前上下文补问关键缺口，整理出清楚的目标、约束和验收标准，并在桌面胶囊中展示问题、整理稿和执行进度。

项目希望让你在完成任务的同时，逐渐学会怎样把问题说清楚。

**当前版本：0.16.0 · Alpha。** 本机已验证胶囊交互、整理稿发送和部分真实回答回传。持续发送连接、补问后完整整理执行流程，以及新电脑首次安装仍需完善和验收。

## 界面预览

![意桥的紧凑状态、消息提醒与胶囊内部问答](docs/images/capsule-preview.png)

上图使用示例数据渲染，展示实际 QML 界面的三种状态；其中的任务和问题仅用于说明界面。当前程序、快捷方式和安装目录仍沿用开发名「需求助手」。

## 它怎样帮助你

例如，你在 Codex 中输入：

> 帮我做一个导出功能。

如果上下文中没有答案，助手可以先补问：

> 需要导出哪些数据、使用什么格式？这会影响导出逻辑。比如：只导出当前筛选结果，格式为 CSV。

假设你确认了这个范围，整理后的需求可以是：

> 为当前列表增加 CSV 导出功能。导出内容仅包含当前筛选结果，保留现有筛选逻辑。验收时确认导出记录与列表筛选结果一致。

上面是流程示例。已经明确的要求不应重复询问；缺少的信息不能自动编造。规范表达以清楚、准确、可验证为准，默认使用中文并保留 API、函数名等技术标识。

## 当前能力

| 能力 | 当前实现与边界 |
| --- | --- |
| 需求整理 | 通过 Hook 和 Skill 引导当前 Codex 读取相关上下文、补问并生成结构化需求 |
| 可见整理稿 | 在具备消息工具且用户已授权的聊天中，将整理稿实际发回原聊天，分别记录发送与收到 |
| 胶囊内问答 | 新问题在同一个胶囊内部展开，可填写并保存草稿；发送依赖原聊天正在等待回答 |
| 动态提醒 | 平时保持短胶囊，需要回答、遇到卡点或任务完成时展开；普通进度更新不反复弹出 |
| 多聊天 | 展示插件已记录的聊天，支持跟随最近发言与手动固定；问题和回答按聊天隔离 |
| 窗口交互 | 拖动调整贴附位置，保存相对位置；点击外部空白处收起，保留回答草稿 |
| 执行进度 | 显示实际阶段、当前动作和卡点；阶段完成数不等于耗时百分比 |
| 版本与重复保护 | 新补充使旧整理稿失效；同一输入或回答的重复自动发送受到限制 |

## 使用流程与当前限制

目标流程：

```text
在 Codex 描述想法
        ↓
读取相关上下文，必要时补问
        ↓
在 Codex 或胶囊内回答
        ↓
合并原话与补充，形成规范整理稿
        ↓
将可见整理稿发回对应聊天
        ↓
Codex 执行，并更新真实进度
```

当前版本需要注意以下边界：

- 桌面程序负责显示和收集回答，理解与整理仍由当前 Codex 完成。无需为桌面程序另配模型 API Key。
- 输入框随输入保存草稿，点击「发送回答」或按 Ctrl+Enter 才提交。填写和收起都不会自动发送。
- 回传依赖原聊天的等待进程和宿主提供的消息工具。聊天结束等待后，应用目前不能自行唤醒它；显示「回答通道未连接」时，需要在原聊天发“继续”重新接通。
- 回答已回传、整理稿已发送、任务已完成是不同状态。单次回答回传已验证；「补问后合并成规范稿，再自动发送并执行」仍需完整场景验收。
- 仅在 Codex 中点击打开旧聊天不会触发自动跟随，此时请在胶囊内手动选择。列表只显示插件记录过的聊天。
- 自动整理依赖 Codex 遵循规则；Hook 不会直接替换用户原始消息，也不保证所有版本或客户端都支持同样的发送能力。
- 目前针对 Windows 开发。混合 DPI、多显示器、其他安装渠道和全新电脑上的完整安装尚未全面验证。

## 安装与首次配置

当前采用脚本安装，尚无一键设置向导。以下命令需在**完整项目根目录**执行，该目录应包含 `install_hook.py`、`desktop/`、`plugins/` 和 `.agents/`；只有 README 的仓库暂时不能按这些步骤安装。

### 1. 检查环境

需要 Windows、可正常使用的 Codex 桌面端，以及提供插件命令的 Codex CLI。Hook 安装和运行需要一个长期保留的 Python 环境；本机验证使用 Python 3.10.11。预编译桌面程序已包含自己的运行环境。

```powershell
python --version
codex --version
codex plugin marketplace add --help
```

如果 CLI 没有对应插件命令，或当前聊天没有消息发送工具，完整流程暂不可用。不能仅凭桌面窗口成功打开判断已经接通。

### 2. 注册插件与 Hook

```powershell
codex plugin marketplace add .
codex plugin add codex-task-intake@local-task-intake
python install_hook.py
```

`codex-task-intake` 和 `local-task-intake` 是当前配置中的实际名称，注册时保留原样。安装器使用运行它的 Python 路径配置 Hook；之后不要移动或删除该 Python 环境。

如果 Codex 提示确认 Hook 信任，请在 Codex 中按提示处理。安装器不会自动修改信任状态或执行权限。新建聊天后，检查是否出现需求整理规则及任务记录。

### 3. 安装桌面程序

如果拿到的完整发行包包含 `desktop/bin/需求助手/需求助手.exe` 和 `_internal`，执行：

```powershell
powershell -File desktop/install.ps1
```

随后双击桌面「需求助手」。安装位置为 `%LOCALAPPDATA%/Programs/TaskIntakeDesktop/0.16.0`。请保留发行包中的 `_internal` 目录；不能只复制一个 EXE。

若源码中没有预编译程序，先按下方说明构建。当前本地已有 Windows 构建产物，GitHub Release 尚待发布。

### 4. 验证连接

在 Codex 发起一个真实任务，确认胶囊出现该聊天。任务确有信息缺口时，检查补问能否显示；填写并点击发送后，核对原聊天是否实际收到回答。若通道未连接，草稿会保留，发送按钮不会冒充可用。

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

构建产物位于 `desktop/bin/需求助手/`。Hook 使用的 Python 环境和桌面构建环境可以不同，注册 Hook 的环境必须保持可用。

运行现有检查：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe desktop/tests/test_qt.py -v
```

Qt 集成检查会创建测试窗口，使用临时聊天数据，不发送真实聊天消息。验证范围见 [验证记录](验证记录.md)。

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
install_hook.py                       Hook 安装与移除
```

Hook 记录输入并提供规则，当前 Codex 执行补问和整理，桌面程序读取本地状态。真实消息发送由当前 Codex 调用宿主消息工具完成。项目不通过模拟键盘点击或修改 Codex 内部数据库来发送消息。

## 数据与移除

默认本地数据位于 `%USERPROFILE%/.codex/hooks/codex-task-intake/progress-data`；设置了 `CODEX_HOME` 时使用该目录下的对应位置。内容包括各聊天的原话、整理稿、问题、草稿、发送回执和进度。

这些数据可能包含项目内容，提交代码或反馈问题时请排除实际聊天数据、日志中的敏感信息和密钥。回答与整理稿会按已授权的流程发给 Codex；本地存储不代表整个工作流离线。

移除本项目注册的 Hook：

```powershell
python install_hook.py --uninstall
```

此命令保留其他 Hook，也保留本地数据；它不是桌面程序和插件的一键卸载器。桌面窗口可直接关闭，后续消息不会强行重开。

## 后续计划

- [ ] 完整验收「原话 → 补问 → 规范整理稿 → 发回 → 执行」，覆盖后续补充和多聊天。
- [ ] 改善发送连接的持续性与恢复流程，核实宿主允许的能力。
- [ ] 提供原话与整理稿对照，以及修改、取消未发送稿件的入口。
- [ ] 提供首次设置向导、连接诊断和完整卸载流程。
- [ ] 在干净 Windows 环境验证安装，并扩大 DPI、显示器和客户端兼容性检查。

## 反馈与许可

反馈问题时，请提供 Windows 与 Codex 版本、复现步骤、期望与实际结果，以及相关错误片段。若涉及发送，请说明界面停在「草稿」「已提交」「已发送」还是「已收到」。

本项目的代码许可证尚未选定。打包所含依赖及其许可证说明见 [第三方组件声明](desktop/THIRD_PARTY_NOTICES.md)。项目许可证确定后会单独添加 `LICENSE`。
