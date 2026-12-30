![托特控制台 · Thoth Console · AI 开发全景台](docs/assets/thoth-zh.png)

[官网](https://thothai.net/) · [下载 Windows 桌面预览版](https://github.com/chenpeter1018-netizen/dev-panorama/releases/tag/D28.3) · [界面预览](#界面预览) · [快速上手](D28.md) · [English](README.md)

**源码可见，个人和企业内部使用免费。** 可用于商业开发与客户项目。转售、商业分发或收费托管控制台本身及其修改版，须另获书面授权。[查看适用范围](docs/licensing.md)

**第一次使用**　完整解压后，双击 [START-HERE.html](START-HERE.html) 体验示例。演示无需 Python、Git 或模型密钥。

**Windows x64**　解压桌面包，双击 `Dev Panorama.exe`。无需预装 Python。D28.3 起，可在「数据与升级」中检查并安装 [GitHub 发布的桌面更新](https://github.com/chenpeter1018-netizen/dev-panorama/releases)。[启动和升级指南](D28.md)

<!-- dev-panorama:docs a31621ca8bd87d80276c7ff8371eced94abbc03564de781ac4d692cc79cc5d2d -->
# 托特控制台 · Thoth Console

[English](README.md)

让每一个项目都拥有完整的记忆、清晰的地图、持续的计划，以及随时可以接手的 AI 开发团队。D28 是本机开发预览，项目数据保存在用户电脑上。

[架构文档](ARCHITECTURE.zh-CN.md)

## 本地运行

- 完整解压后双击 START-HERE.html 即可离线体验，无需安装 Python。
- Windows x64 桌面包完整解压后双击 Dev Panorama.exe，自带运行环境。托盘右键可创建快捷方式、检查启动环境或退出。请使用 http://127.0.0.1:19453/。
- 源码版需要 Python 3.12 或更高版本。Windows 双击 start-D28.cmd，macOS / Linux 在解压目录运行 sh start-D28.sh。
- 源码版打开 http://127.0.0.1:19452/，从一句话立项或选择已有项目目录。打开「AI 项目策划师」进行深度策划，保存并比较草稿、跨工具续谈，预览并导出界面和架构图。进入「立项与方案」补录或修订方案，核对差异、增量任务与验收条件。在任务详情点「推荐团队」或进入「AI 能力中心」，按任务和工具选择分工，复核调用记录。在「开发工作流」确认步骤，关联当前待办或加入队列。进入「执行回执」查看记账和交接证据，在「AI 接手中心」选择任务、接手工具与会话，查看接手体检和下一步，进入「版本演进」保存基线和比较变化，进入「架构文档」查看 README 和技术依据，进入「接入健康」查看工具事件。
- 无需已有项目。在「AI 接力验证」选择两款工具，用隔离案例练习跨工具接手。在「查看验证报告」预览和下载脱敏 Markdown 或 JSON。在任务详情中打开「协作报告」追溯正式任务的交接和验收。
- 在「数据与升级」备份项目、查看旧版数据或恢复副本。备份含知识库原件，请在 Git 之外单独保存，并另行保管源码。详见 D28.md。

## 技术栈

| 项目 | 当前识别结果 |
| --- | --- |
| 项目形态 | 网页与服务端 · 数据访问 |
| 语言与标记 | Python · JavaScript · CSS · HTML · C# · Shell |
| 界面 | HTML / CSS / JavaScript |
| 服务端 | Python HTTP |
| 数据库与缓存 | SQLite |

## 从哪里开始

- `START-HERE.html` — 双击体验光屿预约，示例状态只保留在当前页面。
- `panorama/desktop.py` — Windows 桌面启动。校验程序清单与本机目录，复用同一工作台或启动服务，托盘退出时关闭。
- `panorama/edition.py` — 区分桌面和源码运行环境，选择数据路径、端口与项目入口。
- `panorama/launch.py` — 跨平台启动器，检查 Python、SQLite 和应用文件，启动本机服务。
- `panorama/backup.py` — 逐条校验备份，将项目恢复到独立副本，保留历史并清除执行授权。

## 验证方法

- 在应用目录运行 python -B -m unittest discover -s tests。
- 安装 Playwright 和 Chrome 后可运行 python -B tests/browser_smoke.py 复核交互。
- 在已启用的项目根目录运行 python -B .panorama/project.py doctor，核对实际送达的事件。

依据当前目录中的源码和依赖清单判断。未检测到的组件也可能由外部服务提供。部署状态和实际连接情况需要单独验证。
<!-- /dev-panorama:docs -->

[D28 使用指南](D28.md) · [源码许可](LICENSE) · [使用与分发说明](docs/licensing.md)

## 界面预览

### 先体验离线示例

在 D28 的「光屿预约」里试着添加日历功能。把想法排进队列，核对交接记录，退回一次，再决定是否验收。全程使用模拟数据，不调用 AI，不修改项目。

[![光屿预约 · 模拟 Codex 交给 DeepSeek Harness](docs/assets/sample-zh.png)](docs/assets/sample-zh.png)

### 完整程序中的项目

「光屿预约」要为预约确认页增加中英文切换。以下为 D24 真实界面截图，使用隔离的演示数据，展示不同阶段的状态。平台记录仅用于说明流程，未连接真实 AI 客户端。点击图片可查看原图。

### 项目全景

30 秒了解当前任务、下一步和最近一次交付。

[![项目全景 · 30 秒了解当前任务、下一步和最近一次交付。](docs/assets/overview-zh.png)](docs/assets/overview-zh.png)

### 任务与想法

先记下灵感，再决定哪些值得排队。排队不会启动 Agent。

[![任务与想法 · 先记下灵感，再决定哪些值得排队。排队不会启动 Agent。](docs/assets/tasks-zh.png)](docs/assets/tasks-zh.png)

### AI 接手中心

回看 Codex 交给 DeepSeek Harness 的那一步。先核对授权与检查点，再复制接手提示词。

[![AI 接手中心 · 回看 Codex 交给 DeepSeek Harness 的那一步。先核对授权与检查点，再复制接手提示词。](docs/assets/handoff-zh.png)](docs/assets/handoff-zh.png)

### 任务协作报告

经过三次执行、两次跨平台接手和一次退回，Claude Code 已重新提交，等待用户验收。

[![任务协作报告 · 经过三次执行、两次跨平台接手和一次退回，Claude Code 已重新提交，等待用户验收。](docs/assets/task-report-zh.png)](docs/assets/task-report-zh.png)
