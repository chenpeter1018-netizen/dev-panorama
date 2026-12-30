<!-- dev-panorama:docs 3696b1c26e8d410bac2340b83579720343ba90b5a06d12611e2f6284c347f12b -->
# 托特控制台 · Thoth Console · 架构文档

[English](ARCHITECTURE.md)

让每一个项目都拥有完整的记忆、清晰的地图、持续的计划，以及随时可以接手的 AI 开发团队。D28 是本机开发预览，项目数据保存在用户电脑上。

[README](README.zh-CN.md)

## 系统概况

| 项目 | 当前识别结果 |
| --- | --- |
| 项目形态 | 网页与服务端 · 数据访问 |
| 语言与标记 | Python · JavaScript · CSS · HTML · C# · Shell |
| 界面 | HTML / CSS / JavaScript |
| 服务端 | Python HTTP |
| 数据库与缓存 | SQLite |

已分析 128 份文件，其中包含 26 份测试相关文件。跳过 0 份，解析不完整 0 份。

依据当前目录中的源码和依赖清单判断。未检测到的组件也可能由外部服务提供。部署状态和实际连接情况需要单独验证。

## 运行流程与数据边界

- task_report.py 在同一事务内读取单项正式任务的执行回执，区分认领、原会话继续、接手、退回与本机用户验收。仅导出脱敏报告。
- relay_report.py 只读核对单个隔离案例，按固定字段生成中英文协作验证报告，区分记账、跨平台认领和核实的交接。复制与下载前重新读取。静态示例独立于用户案例。
- relay.py 管理独立的预约按钮案例。用户逐次授权，两个工具的三个会话接力。核对规则、摘要、交接标记与文件快照，最后由用户复核。平台由会话自报。
- readiness.py 核对接手项目、具体会话、规则、授权、工作区、交接检查点与执行记录。接手中心复制前重新检查。选择会话仅供比对，目标会话还要核实身份和任务简报。
- workflow.py 将用户确认的步骤与任务关联。只安排当前一步，固定分工、输入、交付物、检查和交接条件。进度取自任务状态，支持暂停、退回、换工具接手和负责人手动验收。
- team.py 结合任务状态、标题和原始验收条件选择分工。默认读取最近的版本快照或架构缓存，主动重新识别才扫描当前源码。按所选工具核对技能证据，提供替代做法。网页仅在确认保存后更新项目配置。
- catalog.py 按已确认的方案推荐岗位和技能。capabilities.py 在项目事件中保存配置、安装登记和逐条复核结果，读取项目内 Skill 文件头。CLI 与 MCP 的使用报告绑定执行者和配置版本。网页只展示和管理这些记录，不运行外部插件。
- drafts.py 在本机目录库中按工作区与模式隔离策划快照。studio.js 引导目标、路线和验收讨论，比较草稿，生成单一方法的续谈提示词。方案版本过期后禁止恢复，草稿不会自动进入项目台账。
- 项目管家通过 progress.py 读取用户所选项目的任务、摘要和文件变化。模型只返回文本。steward.py 只解析记录建议，用户确认后才写台账。报告保存到全景台自己的 reports 目录。
- records.py 保存手工开发支出和模块文档副本，原文件保持只读。metrics.py 汇总项目活跃日、代码行数、实际模型与已上报的 Token。
- advisor.py 根据用户回答和选中的摘录生成草稿。用户可预览提示词、导入模型建议，或确认后调用本机模型。visuals.js 从方案绘制界面示意和建议拓扑。确认前不写入项目或任务。
- revisions.py 支持补录和修订。保存时校验原方案版本和项目修订号。方案历史、项目理念、每项新增排队任务与事件在同一事务提交，旧任务保持原验收条件。自动同步仅更新可安全写入的受管文档。

## 入口与职责

- `START-HERE.html` — 双击体验光屿预约，示例状态只保留在当前页面。
- `panorama/desktop.py` — Windows 桌面启动。校验程序清单与本机目录，复用同一工作台或启动服务，托盘退出时关闭。
- `panorama/edition.py` — 区分桌面和源码运行环境，选择数据路径、端口与项目入口。
- `panorama/launch.py` — 跨平台启动器，检查 Python、SQLite 和应用文件，启动本机服务。
- `panorama/backup.py` — 逐条校验备份，将项目恢复到独立副本，保留历史并清除执行授权。
- `panorama/storage.py` — 本机数据入口。核对快捷方式，从系统选择器读取旧目录或备份，预览后再确认。
- `panorama/__main__.py` — CLI 入口。选择数据目录和项目，分发项目命令、HTTP 服务与 MCP 请求。
- `panorama/server.py` — 本机 HTTP 服务。校验来源和请求令牌，向浏览器提供页面和项目接口。
- `panorama/web/app.js` — 浏览器工作台。负责项目与页面导航、任务操作和界面语言。
- `panorama/store.py` — 项目目录、任务状态、会话身份、检查点和追加式事件记录。
- `panorama/bridge.py` — 从项目目录进入已安装的应用，支持 CLI 和 MCP 标准输入输出。
- `panorama/architecture.py` — 在不运行项目代码的情况下识别语言、入口和技术证据。
- `panorama/web/index.html`
- `skills/dev-panorama/SKILL.md`

## 技术依据

| 组件 | 证据类型 | 源码位置 |
| --- | --- | --- |
| SQLite | 连接调用 | `panorama/backup.py:81` |
| Python HTTP | 源码导入 | `panorama/server.py:8` |

## 模块与目录

| 模块 | 文件数 | 代表文件 |
| --- | --- | --- |
| 项目管家 / 对话项目 | 8 | `panorama/progress.py`, `panorama/steward.py`, `panorama/web/progress.js` |
| 项目大数据 | 3 | `panorama/metrics.py`, `panorama/web/metrics.js`, `tests/test_d28.py` |
| 模块资料库 / 开发成本 | 3 | `panorama/records.py`, `panorama/web/records.js`, `tests/test_d28.py` |
| Windows 桌面版 / 免安装 | 9 | `panorama/desktop.py`, `panorama/edition.py`, `tools/Desktop.cs` |
| 项目备份 / 数据与升级 | 5 | `panorama/backup.py`, `panorama/storage.py`, `panorama/web/data.js` |
| 首次启动 / 离线体验 | 3 | `panorama/launch.py`, `start-D28.sh`, `tests/test_d25.py` |
| 示例项目 / 光屿预约 | 4 | `panorama/web/tour.js`, `panorama/web/tour.css`, `START-HERE.html` |
| 任务协作报告 / 正式任务报告 | 4 | `panorama/task_report.py`, `panorama/web/task-report.js`, `panorama/web/task-report.css` |
| AI 协作验证报告 / 脱敏报告 | 4 | `panorama/relay_report.py`, `panorama/web/relay-report.js`, `panorama/web/relay-report.css` |
| AI 接力验证 / 接力验证向导 | 4 | `panorama/relay.py`, `panorama/web/relay.js`, `panorama/web/relay.css` |
| 接手体检 / 跨工具接手检查 | 4 | `panorama/readiness.py`, `panorama/web/readiness.js`, `panorama/web/readiness.css` |
| 开发工作流 / 步骤编排 | 4 | `panorama/workflow.py`, `panorama/web/workflow.js`, `panorama/web/workflow.css` |
| AI 团队推荐 / 智能推荐 | 5 | `panorama/team.py`, `panorama/web/recommend.js`, `panorama/web/recommend.css` |
| AI 能力中心 / 岗位库 / 技能库 / 插件中心 | 5 | `panorama/capabilities.py`, `panorama/catalog.py`, `panorama/web/capabilities.js` |
| 策划记忆 / 草稿箱 / 深度策划 | 5 | `panorama/drafts.py`, `panorama/web/studio.js`, `panorama/web/advisor.js` |
| AI 项目策划师 | 5 | `panorama/advisor.py`, `panorama/web/advisor.js`, `panorama/web/advisor.css` |
| 方案修订 / 需求演进 | 4 | `panorama/revisions.py`, `panorama/web/planning.js`, `panorama/web/planning.css` |
| 立项与方案 / 项目策划 | 4 | `panorama/planning.py`, `panorama/web/planning.js`, `panorama/web/planning.css` |
| 执行回执 | 5 | `panorama/receipts.py`, `panorama/rehearsal.py`, `panorama/web/receipts.js` |
| AI 接手中心 | 6 | `panorama/handoff.py`, `panorama/guide.py`, `panorama/web/handoff.js` |
| 版本演进与对比 | 4 | `panorama/versions.py`, `panorama/web/versions.js`, `panorama/web/versions.css` |
| 架构文档与 README | 4 | `panorama/architecture.py`, `panorama/documents.py`, `panorama/web/project.js` |
| 接入与运行健康 | 4 | `panorama/doctor.py`, `panorama/hooks.py`, `panorama/web/project.js` |
| 任务与交接 | 4 | `panorama/__main__.py`, `panorama/store.py`, `panorama/workspace.py` |

## 主要静态依赖

- `panorama/__main__.py` → `panorama/capabilities.py`
- `panorama/__main__.py` → `panorama/connect.py`
- `panorama/__main__.py` → `panorama/doctor.py`
- `panorama/__main__.py` → `panorama/documents.py`
- `panorama/__main__.py` → `panorama/edition.py`
- `panorama/__main__.py` → `panorama/enable.py`
- `panorama/__main__.py` → `panorama/guide.py`
- `panorama/__main__.py` → `panorama/handoff.py`
- `panorama/__main__.py` → `panorama/hooks.py`
- `panorama/__main__.py` → `panorama/mcp.py`
- `panorama/__main__.py` → `panorama/observe.py`
- `panorama/__main__.py` → `panorama/planning.py`

## 如何验证

- 在应用目录运行 python -B -m unittest discover -s tests。
- 安装 Playwright 和 Chrome 后可运行 python -B tests/browser_smoke.py 复核交互。
- 在已启用的项目根目录运行 python -B .panorama/project.py doctor，核对实际送达的事件。
<!-- /dev-panorama:docs -->
