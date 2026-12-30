"""Read-only, deterministic team suggestions. No repository crawl or client launch."""

import re
from collections import Counter
from contextlib import closing
from pathlib import PurePosixPath

from . import architecture, planning
from .capabilities import CLIENTS, entries, evidence, manifests, selection
from .store import Problem, one, require, revision

# Ordered matches apply to the title first, then to the original acceptance criterion.
# Only the signal name leaves the matcher, never fragments of user content.
SIGNALS = {
    "handoff": r"交接|接手|跨工具|换工具|\b(?:handoff|takeover|hand[- ]?off|take over)\b",
    "debug": r"调试|排查|报错|修复|崩溃|故障|异常|闪退|\b(?:bug|fix|debug|crash|error|regression)s?\b",
    "release": r"发布|上线|部署|回滚|运维|\b(?:deploy(?:ment)?|release|rollback|ci/cd)\b",
    "test": r"测试|验证|验收|回归|\b(?:qa|e2e|test(?:ing)?|verify|validation|acceptance)\b",
    "discovery": r"需求|策划|立项|用户故事|\b(?:requirements?|discovery|brainstorm(?:ing)?|user stor(?:y|ies))\b",
    "architecture": r"架构|技术选型|技术方案|拆分任务|\b(?:architect(?:ure)?|system design|tech stack)\b",
    "database": r"数据库|数据表|查询|索引优化|慢查|迁移数据|\b(?:sql|sqlite|mysql|postgres(?:ql)?|database|schema|migration|quer(?:y|ies))s?\b",
    "design": r"原型|视觉|配色|交互设计|设计界面|界面设计|\b(?:mockups?|prototypes?|ux|wireframes?|visual design)\b",
    "frontend": r"前端|布局|页面|界面|表单|按钮|样式|小程序|\b(?:ui|front[- ]?end|pages?|layout|css|vue|react|form|button|dashboard)\b",
    "integration": r"插件|命令行|工具接入|集成|\b(?:cli|mcp|plugins?|skills?|integrat(?:e|ion))\b",
    "backend": r"接口|后端|服务端|路由|服务器|\b(?:back[- ]?end|api|server|endpoint|service)s?\b",
    "security": r"安全|鉴权|权限|凭证|密钥|授权|登录|支付|隐私|\b(?:security|auth(?:entication|orization)?|login|permissions?|credentials?|privacy|payments?)\b",
}

# Keep the first role responsible for the output. Secondary roles are individual checks.
ROUTES = {
    "handoff": ("integrator", "qa", "dev-panorama"),
    "debug": ("qa", None, "systematic-debugging"),
    "release": ("ops", "qa", "verification-before-completion"),
    "test": ("qa", None, "e2e-testing-patterns"),
    "discovery": ("product", None, "brainstorming"),
    "architecture": ("architect", None, "writing-plans"),
    "database": ("database", "qa", "sql-optimization-patterns"),
    "design": ("designer", "frontend", "brainstorming"),
    "frontend": ("frontend", "qa", "e2e-testing-patterns"),
    "integration": ("integrator", "qa", "test-driven-development"),
    "backend": ("backend", "qa", "test-driven-development"),
    "security": ("security", "backend", "verification-before-completion"),
    "general": ("product", "qa", "verification-before-completion"),
}
DUTIES = {
    "product": (
        "明确目标用户和首版范围，写出可验收的结果。",
        "Define users, first-release scope and a measurable outcome.",
    ),
    "designer": (
        "画出主流程，标出空白、加载和出错时的界面。",
        "Map the main journey and design empty, loading and error states.",
    ),
    "frontend": (
        "核对界面状态、交互和不同屏幕下的布局。",
        "Check UI states, interactions and responsive layout.",
    ),
    "architect": (
        "明确模块边界、依赖方向和分步实施计划。",
        "Map module boundaries, dependencies and implementation steps.",
    ),
    "database": (
        "核对数据结构、查询成本和迁移后的数据一致性。",
        "Review schema, query cost and data integrity after migration.",
    ),
    "backend": (
        "核对接口契约、输入输出、异常和兼容性。",
        "Check API contracts, inputs, outputs, errors and compatibility.",
    ),
    "integrator": (
        "核对工具接入、权限范围和输入输出格式。",
        "Check client setup, allowed scope and input/output formats.",
    ),
    "security": (
        "核对权限边界、敏感数据流向和拒绝访问的结果。",
        "Review permissions, sensitive data flows and denied requests.",
    ),
    "ops": (
        "列出发布前置条件、健康检查和回滚步骤。",
        "List release prerequisites, smoke checks and rollback steps.",
    ),
    "qa": (
        "覆盖主流程和一个失败场景，保留可复现的检查结果。",
        "Check the main flow and one failure case. Record reproducible results.",
    ),
}
SPECIAL = {
    "handoff": (
        "核对上一工具的进度、任务持有人、检查点与接手条件。",
        "Check the previous tool, holder, checkpoint and handoff conditions.",
    ),
    "debug": (
        "先稳定复现问题，确认触发条件，修复后做回归验证。",
        "Reproduce the issue, isolate the trigger and verify the fix.",
    ),
    "test": (
        "把验收条件转换为前提、操作、预期与实际结果。",
        "Translate acceptance criteria into setup, actions, expected and actual results.",
    ),
}
FALLBACKS = {
    "dev-panorama": (
        "在接手中心核对进度和权限，复制接手提示词，先只读复核。",
        "Review progress and permissions in Handoff, then copy the read-only takeover prompt.",
    ),
    "brainstorming": (
        "先问清一个关键限制，再列出两种方案与取舍。",
        "Clarify one constraint, then compare two approaches and tradeoffs.",
    ),
    "writing-plans": (
        "按依赖顺序拆分任务，为每步写一条验收条件。",
        "Order tasks by dependency and give each a testable criterion.",
    ),
    "test-driven-development": (
        "先写一个能复现缺口的测试，再做最小修改并复测。",
        "Write a failing case, make the smallest change and rerun the test.",
    ),
    "systematic-debugging": (
        "记录复现步骤，固定输入，一次只验证一个原因。",
        "Record the steps, hold inputs constant and test one cause at a time.",
    ),
    "e2e-testing-patterns": (
        "用测试数据手动走通一次成功路径和一次失败路径。",
        "Use test data to walk through one success and one failure manually.",
    ),
    "sql-optimization-patterns": (
        "用样例数据对照查询计划、耗时和返回行数。",
        "Compare query plans, timing and row counts on sample data.",
    ),
    "verification-before-completion": (
        "逐项核对验收条件，列出通过、失败和未执行项。",
        "Check each criterion and list passed, failed and untested items.",
    ),
}


def stack_snapshot(store, pid):
    """Summarise the existing architecture cache. Only known names may cross this boundary."""
    known = Counter()
    layers = {}
    for rel, item in architecture.cache_for(store, pid).items():
        if not isinstance(item, dict) or item.get("test"):
            continue
        lang = architecture.LANGUAGES.get(PurePosixPath(rel).suffix.lower())
        if lang:
            known[lang] += 1
        matches = item.get("matches")
        if isinstance(matches, dict):
            for key in matches:
                if key in architecture.PACKAGES:
                    layer, product = architecture.PACKAGES[key]
                    layers.setdefault(layer, set()).add(product)
    return {
        "languages": [k for k, _ in known.most_common(6)],
        "layers": {k: sorted(v) for k, v in layers.items()},
    }


def signals(value):
    return [
        topic
        for topic, pattern in SIGNALS.items()
        if re.search(pattern, value or "", re.IGNORECASE | re.ASCII)
    ]


def project_focus(spec, stack):
    layers = stack["layers"]
    ui = "ui" in layers or bool(
        set(stack["languages"]) & {"HTML", "CSS", "Vue", "Svelte", "WXML"}
    )
    if spec:
        if spec["kind"] in ("skill", "cli"):
            return "integration", "plan"
        return "frontend", "plan"
    if ui:
        return "frontend", "stack"
    if "server" in layers:
        return "backend", "stack"
    if "database" in layers or "data" in layers or "SQL" in stack["languages"]:
        return "database", "stack"
    return "discovery", "default"


def choose(task, criterion, spec, stack):
    title_hits = signals(task["title"]) if task else []
    criteria_hits = signals(criterion)
    context = list(dict.fromkeys(title_hits + criteria_hits))
    if task and task["status"] == "interrupted":
        topic, source = "handoff", "hold"
    elif task and task["status"] == "review":
        topic, source = "test", "review"
    elif context:
        topic, source = context[0], "title" if title_hits else "criterion"
    else:
        topic, source = project_focus(spec, stack)
        if task and source == "default":
            topic = "general"
    primary, secondary, skill = ROUTES[topic]
    roles = [primary]
    if secondary:
        roles.append(secondary)
    if topic in ("test", "debug", "architecture"):
        specialist = next(
            (
                key
                for key in context
                if key
                in {
                    "frontend",
                    "database",
                    "backend",
                    "integration",
                    "design",
                    "security",
                }
            ),
            None,
        )
        if specialist:
            roles.append(ROUTES[specialist][0])
    needs_security = "security" in context
    if not task or (not context and source == "plan"):
        opts = set(spec["options"]) if spec else set()
        if topic == "frontend" and (
            "server" in stack["layers"] or opts or (spec and spec["kind"] == "saas")
        ):
            roles.insert(1, "backend")
        needs_security = bool(opts & {"payment", "accounts", "ai", "files"})
    if needs_security and "security" not in roles:
        roles = roles[:2] + ["security"]
    if (
        topic == "test"
        and not any(k in context for k in ("frontend", "design"))
        and not (
            "ui" in stack["layers"]
            or "HTML" in stack["languages"]
            or (spec and spec["kind"] not in ("cli", "skill"))
        )
    ):
        skill = "verification-before-completion"
    if topic == "database" and not re.search(
        r"查询|慢查|索引优化|\b(?:sql|select|quer(?:y|ies)|index(?:es)?)\b",
        task["title"] if task else "",
        re.IGNORECASE | re.ASCII,
    ):
        skill = "verification-before-completion"
    return topic, source, roles, skill


def stack_for(store, pid, db, refresh):
    from . import versions
    from .store import digest

    empty = {"source": "none", "languages": [], "layers": {}}
    try:
        root = architecture.root_for(store, pid)
    except (Problem, OSError, RuntimeError):
        return empty
    if refresh:
        snapshot = architecture.scan(store, pid)
        raw = snapshot["evidence"]
        source = {"source": "current"}
    else:
        versions_list = versions.timeline(db)
        if not versions_list:
            detail = stack_snapshot(store, pid)
            return dict(detail, source="cache") if any(detail.values()) else empty
        name = versions_list[0]["name"]
        _, snapshot = versions.saved(db, name)
        if snapshot["root"] != digest(str(root)):
            return empty
        raw = snapshot["tech"]
        source = {"source": "version", "version": name}
    known = set(architecture.PACKAGES.values())
    layers = {}
    for item in raw:
        layer, name = item["layer"], item["name"]
        if (layer, name) in known:
            layers.setdefault(layer, set()).add(name)
    langs = Counter(
        {
            key: n
            for key, n in snapshot["languages"].items()
            if key in architecture.LANGUAGES.values()
        }
    )
    return {
        **source,
        "layers": {k: sorted(v) for k, v in layers.items()},
        "languages": [k for k, _ in langs.most_common(6)],
        "partial": bool(snapshot.get("partial")),
    }


def signal(item, client):
    """Installed, reported, file and verified are different evidence classes."""
    if client == "Other":
        return {"status": "unknown"}
    install = item["installs"].get(client)
    report = item["uses"][0] if item["uses"] else None
    if install and not install["installed"]:
        return {"status": "removed", "rev": install["rev"]}
    if report and (not install or report["rev"] > install["rev"]):
        review = report["review"]
        status = (
            ("verified" if review["passed"] else "failed") if review else "reported"
        )
        return {"status": status, "rev": report["rev"]}
    if install:
        return {"status": "installed", "rev": install["rev"]}
    prefix = {"Codex": ".agents/", "Claude Code": ".claude/"}.get(client)
    if prefix and any(path.startswith(prefix) for path in item.get("paths", [])):
        return {"status": "file"}
    return {"status": "unknown"}


def team(store, pid, task=None, client="Codex", refresh=False):
    """Suggest duties and one method. Only the owner can change project preferences."""
    require(client in CLIENTS and type(refresh) is bool, "BAD_COMMAND")
    require(
        task is None
        or (isinstance(task, str) and re.fullmatch(r"T-[0-9]{3,20}", task)),
        "BAD_COMMAND",
    )
    store.project(pid)
    with closing(store.open(pid)) as db:
        db.execute("BEGIN")
        rev = revision(db)
        current = (
            one(db, "SELECT title,status FROM tasks WHERE id=?", (task,))
            if task
            else None
        )
        criterion = planning.acceptance(db, task) if task else None
        plan = planning.saved(db)
        selected = selection(db)
        items = entries(db)
        evidence(db, items, platform=client)
        stack = stack_for(store, pid, db, refresh)
    spec = plan["spec"] if plan else None
    topic, reason, roles, skill = choose(current, criterion, spec, stack)
    item = items[skill]
    manifests(store, pid, {skill: item})
    clue = signal(item, client)
    provider = item.get("provider")
    via = signal(items[provider], client) if provider in items else {}
    # A bundle being present never proves availability of a particular skill.
    include = clue["status"] in {"installed", "verified", "file"}
    workflow = next((k for k in selected if items[k]["workflow"]), None)
    return {
        "project": pid,
        "rev": rev,
        "client": client,
        "task": task,
        "status": current["status"] if current else None,
        "plan": {"version": plan.get("version", 1), "kind": spec["kind"]}
        if spec
        else None,
        "stack": stack,
        "topic": topic,
        "reason": reason,
        "roles": [
            {
                "id": key,
                "duty": list(
                    SPECIAL.get(topic, DUTIES[key]) if i == 0 else DUTIES[key]
                ),
            }
            for i, key in enumerate(roles)
        ],
        "skill": {
            "id": skill,
            **clue,
            "provider": provider,
            "provider_status": via.get("status", "unknown"),
            "fallback": list(FALLBACKS[skill]),
        },
        "workflow": workflow,
        "suggested": roles + ([skill] if include else []),
        "enabled": [k for k in roles + [skill] if k in selected],
        "read_only": True,
    }
