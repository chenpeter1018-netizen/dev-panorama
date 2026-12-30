"""Bilingual capability directory. Links are informational and never executed."""

# id, name, English name, group, Chinese brief, English brief.
ROLES = [
    (
        "product",
        "产品经理",
        "Product manager",
        "plan",
        "澄清需求、用户和首版范围，写出可验收的目标。",
        "Clarify users and scope. Define measurable goals for the first release.",
    ),
    (
        "architect",
        "系统架构师",
        "System architect",
        "plan",
        "比较技术路线，明确模块边界、数据流和依赖。",
        "Compare designs and map dependencies, data flow and module boundaries.",
    ),
    (
        "designer",
        "UI / UX 设计师",
        "UI / UX designer",
        "design",
        "梳理关键路径，设计页面、空状态与异常反馈。",
        "Design the user journey, screens, empty states and error feedback.",
    ),
    (
        "frontend",
        "前端工程师",
        "Frontend engineer",
        "build",
        "实现页面、交互与无障碍体验，核对不同屏幕尺寸。",
        "Build accessible interfaces and test interactions across screen sizes.",
    ),
    (
        "backend",
        "后端工程师",
        "Backend engineer",
        "build",
        "设计接口与业务逻辑，检查输入、权限和失败分支。",
        "Design APIs and business logic. Check input, access and error cases.",
    ),
    (
        "database",
        "数据库工程师",
        "Database engineer",
        "build",
        "设计数据结构、索引、迁移及恢复方案。",
        "Design data models, indexes, migrations and recovery procedures.",
    ),
    (
        "integrator",
        "工具集成工程师",
        "Integration engineer",
        "build",
        "核对 CLI、Skill 与 MCP 的输入输出和兼容性。",
        "Check CLI, Skill and MCP interfaces for compatibility.",
    ),
    (
        "security",
        "安全审查员",
        "Security reviewer",
        "review",
        "核对身份、数据边界、敏感信息和最小权限。",
        "Review identity, data boundaries, sensitive information and permissions.",
    ),
    (
        "qa",
        "测试工程师",
        "QA engineer",
        "review",
        "按验收条件覆盖主流程和异常路径，保留复现步骤。",
        "Test the main flow and edge cases. Keep reproducible checks.",
    ),
    (
        "ops",
        "发布工程师",
        "Release engineer",
        "ship",
        "检查环境、监控、版本及回退步骤，等待发布授权。",
        "Check environments, monitoring, versions and rollback. Await approval to deploy.",
    ),
]
SKILLS = [
    (
        "dev-panorama",
        "项目记忆与交接",
        "Project handoff",
        "plan",
        "核对项目规则、任务范围及上次进度，完成后记录结果。",
        "Review rules, scope and previous work, then record the outcome.",
    ),
    (
        "brainstorming",
        "需求澄清与方案比较",
        "Brainstorming",
        "plan",
        "先问清最重要的约束，再比较可行路线。",
        "Clarify constraints before comparing feasible alternatives.",
    ),
    (
        "writing-plans",
        "开发计划拆分",
        "Writing plans",
        "plan",
        "把确认后的设计分成有文件范围和检查步骤的小任务。",
        "Break approved work into scoped tasks with verification steps.",
    ),
    (
        "test-driven-development",
        "测试驱动开发",
        "Test-driven development",
        "build",
        "先写失败用例，再实现并重构。",
        "Write a failing test, implement the change, then refactor.",
    ),
    (
        "systematic-debugging",
        "系统化调试",
        "Systematic debugging",
        "build",
        "复现问题，沿调用链定位根因，再验证修复。",
        "Reproduce errors, trace root causes and verify the fix.",
    ),
    (
        "e2e-testing-patterns",
        "端到端测试",
        "End-to-end testing",
        "review",
        "把关键用户旅程转换为可重复的浏览器测试。",
        "Turn critical user journeys into repeatable browser tests.",
    ),
    (
        "sql-optimization-patterns",
        "SQL 查询优化",
        "SQL optimization",
        "build",
        "检查查询计划和索引，通过实测比较变化。",
        "Review query plans and indexes, then measure the impact.",
    ),
    (
        "verification-before-completion",
        "完成前验证",
        "Verification before completion",
        "review",
        "用最新检查结果说明哪些工作完成，哪些仍未验证。",
        "Use fresh checks to separate confirmed results from outstanding work.",
    ),
]
PLUGINS = [
    (
        "superpowers",
        "Superpowers",
        "Superpowers",
        "plan",
        "以需求澄清、计划、测试和审查组织开发流程。",
        "Structure work around design, planning, testing and review.",
    ),
    (
        "essentials",
        "developer-essentials",
        "developer-essentials",
        "build",
        "wshobson/agents 中的通用技能包，覆盖 Git、SQL 和端到端测试等。",
        "General development skills from wshobson/agents, including Git, SQL and E2E tests.",
    ),
    (
        "wshobson",
        "wshobson/agents",
        "wshobson/agents",
        "build",
        "多岗位和工作流插件目录。按需选取子插件，避免重复配置。",
        "A marketplace of specialists and workflows. Choose individual plugins as needed.",
    ),
    (
        "ecc",
        "ECC",
        "ECC",
        "plan",
        "包含规划、规则、专项审查和钩子。此处指完整工作流。",
        "Planning, rules, reviews and hooks. This entry represents the full workflow.",
    ),
    (
        "bmad",
        "BMAD Method",
        "BMAD Method",
        "plan",
        "用于多阶段产品规划、架构设计和迭代管理。",
        "Plan multi-stage products, architecture and development iterations.",
    ),
    (
        "voltagent",
        "VoltAgent Subagents",
        "VoltAgent Subagents",
        "build",
        "Claude Code 专业子 Agent 集合，可按职责选择。",
        "A collection of specialist subagents for Claude Code.",
    ),
]
# Repository, client examples documented upstream. These are not runtime checks.
SOURCES = {
    "panorama": ("chenpeter1018-netizen/dev-panorama", "CLI · MCP · Skill"),
    "superpowers": ("obra/superpowers", "Claude Code · Codex · OpenCode"),
    "wshobson": ("wshobson/agents", "Claude Code · Codex CLI · OpenCode"),
    "essentials": (
        "wshobson/agents/tree/main/plugins/developer-essentials",
        "Claude Code",
    ),
    "ecc": ("affaan-m/ECC", "Claude Code · Codex · OpenCode"),
    "bmad": ("bmad-code-org/BMAD-METHOD", "Claude Code · Codex"),
    "voltagent": ("VoltAgent/awesome-claude-code-subagents", "Claude Code"),
}
WORKFLOWS = {"superpowers", "ecc", "bmad"}
PROVIDERS = {
    "dev-panorama": "panorama",
    "sql-optimization-patterns": "essentials",
    "e2e-testing-patterns": "essentials",
}


def catalog():
    items = {}
    for kind, group in (("role", ROLES), ("skill", SKILLS), ("plugin", PLUGINS)):
        for key, zh, en, phase, brief, summary in group:
            provider = (
                key
                if kind == "plugin"
                else PROVIDERS.get(key, "superpowers")
                if kind == "skill"
                else None
            )
            item = {
                "id": key,
                "kind": kind,
                "name": [zh, en],
                "details": [brief, summary],
                "phase": phase,
                "workflow": key in WORKFLOWS,
                "provider": provider,
            }
            if provider:
                repo, clients = SOURCES[provider]
                item.update(repo=repo, clients=clients, license="MIT")
            items[key] = item
    return items


def recommend(spec):
    """Use the approved plan only. No project names, inferred secrets or source text."""
    reasons = {
        "product": "core",
        "qa": "core",
        "dev-panorama": "core",
        "verification-before-completion": "core",
    }
    if not spec:
        reasons["brainstorming"] = "unplanned"
        return reasons
    kind = spec["kind"]
    opts = set(spec["options"])
    if kind in ("cli", "skill"):
        reasons["integrator"] = "tool"
    else:
        reasons["frontend"] = "screen"
        reasons["designer"] = "screen"
        reasons["e2e-testing-patterns"] = "screen"
    if opts or kind == "saas":
        reasons["backend"] = "service"
        reasons["architect"] = "service"
    if opts.intersection({"accounts", "payment", "files", "ai"}):
        reasons["security"] = "protected"
    if "data" in opts or kind == "saas":
        reasons["database"] = "storage"
    if spec["launch"] == "public":
        reasons["ops"] = "public"
    return reasons


OPERATIONS = {
    "capability.select": {"selected"},
    "capability.add": {"id", "kind", "name", "details", "repo", "workflow"},
    "capability.retire": {"id"},
    "capability.install": {"id", "client", "installed", "note"},
    "capability.review": {"id", "receipt", "passed", "note"},
}
