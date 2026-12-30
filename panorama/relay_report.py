"""Shareable, localized evidence from one isolated case. Never serialize the source case."""

from .doctor import HOSTS
from .relay import report
from .store import require

CHECKS = {
    "identity": ("平台与新会话", "Platform and fresh session"),
    "grant": ("逐次授权", "User grant"),
    "chain": ("接力顺序", "Handoff order"),
    "ack": ("规则确认", "Rules acknowledged"),
    "summary": ("工作摘要", "Work summary"),
    "point": ("交接检查点", "Checkpoint"),
    "marker": ("接力标记", "Relay marker"),
    "files": ("文件快照", "File snapshot"),
}
ROLES = [
    ("修改中文按钮", "Edit Chinese"),
    ("接手英文按钮", "Edit English"),
    ("新会话复核", "Review in a fresh session"),
]
WORKSPACE = {
    "zh.txt": ("中文按钮", "Chinese label"),
    "en.txt": ("英文按钮", "English label"),
    "draft.txt": ("用户草稿", "User draft"),
    "only_expected": ("文件清单", "File list"),
    "head": ("Git 版本", "Git HEAD"),
    "rules": ("协作规则", "Project rules"),
    "entry": ("本机入口", "Local entry"),
}
STATES = {
    "verified": ("已核对", "Verified"),
    "running": ("执行中", "In progress"),
    "incomplete": ("证据不足", "Incomplete"),
    "pending": ("未开始", "Not started"),
    "unknown": ("无法核对", "Unknown"),
    "ok": ("已核对", "Verified"),
    "missing": ("未通过", "Not verified"),
    "waiting": ("待核对", "Pending"),
    "explicit": ("主动记账", "Explicit log"),
    "auto": ("检查点自动摘要", "Checkpoint summary"),
    "absent": ("缺少摘要", "Missing summary"),
}
PHASES = {
    "join": ("等待新会话登记", "Awaiting registration"),
    "authorize": ("等待用户授权", "Awaiting access"),
    "granted": ("已授权，等待认领", "Granted, awaiting claim"),
    "working": ("正在执行", "Work in progress"),
    "blocked": ("验证暂停", "Verification paused"),
    "review": ("三棒已核对，等待人工复核", "Three stages verified, awaiting review"),
    "unavailable": ("案例无法核对", "Case unavailable"),
}
GUIDANCE = {
    "join": (
        "在指定工具中新建会话，打开案例目录，发送登记提示词。",
        "Open the case in a fresh session and send the registration prompt.",
    ),
    "authorize": (
        "核对工具返回的会话编号，再到向导授权。",
        "Check the session ID before granting access in the lab.",
    ),
    "granted": (
        "将执行提示词粘贴回刚授权的会话，等待认领。",
        "Send the work prompt to the authorized session and wait for its claim.",
    ),
    "working": (
        "等待当前会话完成记账并提交检查点，再刷新报告。",
        "Refresh after the current session logs its work and saves a checkpoint.",
    ),
    "review": (
        "请对照三次会话和文件内容复核结果。报告不会代替用户验收。",
        "Compare the three sessions with the files. Only the owner can accept the result.",
    ),
    "rules": (
        "检查案例的本机入口、规则和 Skill 是否仍是生成时的版本。",
        "Check the generated entry, project rules and Skill for changes.",
    ),
    "chain": (
        "任务或交接顺序发生变化，请核对认领顺序和任务状态。",
        "The sequence changed. Check claims and task state.",
    ),
    "files": (
        "文件清单、草稿或 Git 版本发生变化。先保护用户改动，再检查差异。",
        "The file list, draft or Git revision changed. Preserve user edits and inspect the differences.",
    ),
    "identity": (
        "核对接手平台、登记时间和授权会话。每一棒都需要新会话。",
        "Verify platform, registration order and grant. Use a fresh session at each stage.",
    ),
    "drift": (
        "当前文件与最近的基线或检查点不一致，先查看差异。",
        "Compare current files with the last baseline or checkpoint before continuing.",
    ),
    "receipts": (
        "查看尚未解决的记账提醒，核对实际执行结果。",
        "Inspect outstanding log reminders against the actual work.",
    ),
    "evidence": (
        "展开对应步骤，核对缺少的证据。保留原始记录，必要时另建案例重试。",
        "Inspect the missing checks. Preserve the original record and retry in a new case if needed.",
    ),
    "marker": (
        "检查上一棒的检查点和本棒提交的标记是否一致。保留原记录，另建案例重试。",
        "Compare the submitted marker with the preceding checkpoint. Preserve the record and retry in a new case.",
    ),
    "hold": (
        "用户已暂停执行，本棒没有完整的交接记录。请保留当前文件并核对暂停原因。",
        "The owner paused this run before a complete handoff. Preserve the files and review the pause.",
    ),
    "first_marker": (
        "首棒检查点缺少正确标记。请核对首棒提示词与交接记录。",
        "Check the first work prompt and checkpoint for the required marker.",
    ),
    "unavailable": (
        "临时目录已清理或资料无法安全读取。请返回向导核对案例。",
        "The temporary folder may be gone or unsafe to read. Check the case in the lab.",
    ),
}


def example_case(gap):
    """Illustrations only. No client, files or live case."""
    stages = []
    for index, client in enumerate(("Codex", "DeepSeek Harness", "Codex")):
        if gap and index == 2:
            stages.append({"client": client, "state": "pending"})
            continue
        missing = gap and index == 1
        checks = dict.fromkeys(CHECKS, True)
        checks["marker"] = not missing
        start = 4 + index * 6
        stages.append(
            {
                "client": client,
                "reported": client,
                "checks": checks,
                "grant_rev": start,
                "claim": start + 1,
                "ack": start + 2,
                "summary_rev": start + 3,
                "end": start + 4,
                "state": "incomplete" if missing else "verified",
                "summary": "turn.auto" if index == 1 else "turn.record",
            }
        )
    return {
        "phase": "blocked" if gap else "review",
        "reason": "evidence" if gap else None,
        "stages": stages,
        "transfers": 1 if gap else 2,
        "rev": 14 if gap else 20,
        "files": dict.fromkeys(WORKSPACE, True),
        "entry": True,
        "rules": True,
        "issues": 0,
        "pending_logs": 0,
    }


def number(value):
    return value if type(value) is int and 0 <= value <= 2**53 - 1 else None


def client(value):
    return value if isinstance(value, str) and value in HOSTS else None


def stage_data(row, i, lang):
    state = row.get("state")
    if not isinstance(state, str) or state not in (
        "pending",
        "verified",
        "incomplete",
        "running",
    ):
        state = "unknown"
    closed = state in ("verified", "incomplete")
    started = closed or state == "running"
    flags = row.get("checks", {})
    codes = {}
    for key in CHECKS:
        if state == "unknown":
            code = "unknown"
        elif not started:
            code = "waiting"
        elif flags.get(key) is True:
            code = "ok"
        elif closed or key in ("identity", "grant", "chain"):
            code = "missing"
        else:
            code = "waiting"
        codes[key] = code
    log = "unknown" if state == "unknown" else "absent" if closed else "waiting"
    if codes["summary"] == "ok":
        if row.get("summary") == "turn.record":
            log = "explicit"
        elif row.get("summary") == "turn.auto":
            log = "auto"
        else:
            codes["summary"] = "missing" if closed else "waiting"
    if closed and "missing" in codes.values():
        state = "incomplete"
    return {
        "step": i + 1,
        "role": ROLES[i][lang],
        "planned": client(row.get("client")),
        "reported": client(row.get("reported")) if started else None,
        "state": state,
        "summary": log,
        "checks": codes,
        "events": {
            k: number(row.get(k)) if started else None
            for k in ("grant_rev", "claim", "ack", "summary_rev", "end")
        },
    }


def build(case, language, example=None):
    """Allowlist every output field. Never include user-provided strings or identifiers."""
    lang = int(language == "en")

    def t(zh, en):
        return en if lang else zh

    phase = case.get("phase")
    if not isinstance(phase, str) or phase not in PHASES:
        phase = "unavailable"
    available = phase != "unavailable"
    stages = [
        stage_data(row, i, lang)
        for i, row in enumerate(case["stages"] if available else [{}, {}, {}])
    ]
    completed = [s for s in stages if s["state"] in ("verified", "incomplete")]
    verified = 0
    for s in stages:
        if s["state"] != "verified":
            break
        verified += 1
    explicit = sum(s["summary"] == "explicit" for s in completed)
    auto = sum(s["summary"] == "auto" for s in completed)
    issues = number(case.get("issues")) if available else None
    pending = number(case.get("pending_logs")) if available else None
    reason = phase
    if phase == "blocked":
        raw = case.get("reason")
        reason = (
            raw
            if raw
            in ("files", "rules", "chain", "evidence", "identity", "drift", "receipts")
            else "evidence"
        )
        if reason == "evidence":
            for s in stages:
                if s["checks"]["marker"] == "missing":
                    reason = "first_marker" if s["step"] == 1 else "marker"
                    break
    if available and any(row.get("held") is True for row in case["stages"]):
        reason = "hold"
    target = {0: "zh.txt", 1: "en.txt"}.get(case.get("index"))
    workspace = {}
    for name in WORKSPACE:
        value = (case if name in ("rules", "entry") else case.get("files", {})).get(
            name
        )
        if not available:
            code = "unknown"
        elif value is True:
            code = "ok"
        elif phase == "working" and name == target:
            code = "waiting"
        else:
            code = "missing"
        workspace[name] = code
    if phase == "review" and (
        verified != 3 or issues != 0 or set(workspace.values()) != {"ok"}
    ):
        phase = "blocked"
        reason = "evidence"
    labels = {k: v[lang] for k, v in {**CHECKS, **STATES, **WORKSPACE}.items()}
    labels.update(
        {
            k: v[lang]
            for k, v in {
                "grant_rev": ("授权", "Grant"),
                "claim": ("认领", "Claim"),
                "ack_event": ("确认规则", "Rules"),
                "summary_rev": ("记账", "Log"),
                "end": ("交接或提交", "Handoff or submission"),
            }.items()
        }
    )
    return {
        "schema": "dev-panorama.relay-report.v1",
        "language": language,
        "source": "example" if example else "local",
        "example": example,
        "origin": t("示例数据 · 未运行客户端", "Illustration · No clients run")
        if example
        else t("本机隔离案例", "Local isolated case"),
        "title": t("AI 协作验证报告", "AI collaboration report"),
        "scenario": t("双语预约按钮", "Bilingual booking button"),
        "revision": number(case.get("rev")) if available else None,
        "phase": phase,
        "outcome": PHASES[phase][lang],
        "reason": reason,
        "next": GUIDANCE[reason][lang],
        "metrics": {
            "verified": verified if available else None,
            "handoffs": max(0, verified - 1) if available else None,
            "claims_across_platforms": number(case.get("transfers"))
            if available
            else None,
            "closed": len(completed) if available else None,
            "logged": explicit + auto if available else None,
            "explicit": explicit if available else None,
            "automatic": auto if available else None,
            "reminders": issues,
            "pending_logs": pending,
        },
        "stages": stages,
        "workspace": workspace,
        "labels": labels,
        "scope": t(
            "交接只统计从第一棒起连续核对通过的相邻步骤。记账按已结束的步骤计算，每棒取最后一份有效摘要。提醒另计，可能包含仍在执行的轮次。",
            "Handoffs count consecutive verified stages from the start. Logs count the final valid summary per closed stage. Reminders may include active turns.",
        ),
        "privacy": t(
            "已排除目录、原始编号、接力标记、凭据、对话和备注。保留平台名称及事件修订号。平台由会话自报，记录无法证明模型身份或每轮自动记账。",
            "Excludes paths, raw IDs, markers, credentials, conversations and notes. Keeps platform names and event revisions. Self-reports cannot prove model identity or automatic logging on every turn.",
        ),
    }


def markdown(doc):
    def t(zh, en):
        return en if doc["language"] == "en" else zh

    def n(v):
        return "—" if v is None else str(v)

    m = doc["metrics"]
    label = doc["labels"]
    rev = f" · r{doc['revision']}" if doc["revision"] is not None else ""
    coverage = f"{m['logged']}/{m['closed']}" if m["closed"] else "—"
    lines = [
        f"# {doc['title']} · {doc['scenario']}",
        "",
        f"**{doc['origin']}**{rev}",
        "",
        "## " + doc["outcome"],
        "",
        doc["next"],
        "",
        f"- {t('已核对步骤', 'Verified stages')} {n(m['verified'])}/3",
        f"- {t('已核实交接', 'Verified handoffs')} {n(m['handoffs'])}/2 · {t('跨平台认领', 'Cross-platform claims')} {n(m['claims_across_platforms'])}",
        f"- {t('已结束步骤的摘要', 'Closed stages with logs')} {coverage} · {t('主动记账', 'Explicit')} {n(m['explicit'])} · {t('自动摘要', 'Automatic')} {n(m['automatic'])}",
        f"- {t('记账提醒', 'Log reminders')} {n(m['reminders'])} · {t('其中仍在等待', 'Still pending')} {n(m['pending_logs'])}",
        "",
        doc["scope"],
        "",
        "## " + t("执行过程", "Execution history"),
        "",
    ]
    for stage in doc["stages"]:
        planned = stage["planned"] or "—"
        actual = stage["reported"] or "—"
        lines.extend(
            [
                f"### {stage['step']}. {stage['role']} · {label[stage['state']]}",
                "",
                f"- {t('计划平台', 'Planned')} {planned} · {t('自报平台', 'Reported')} {actual} · {label[stage['summary']]}",
            ]
        )
        events = [
            f"{label['ack_event' if k == 'ack' else k]} r{stage['events'][k]}"
            for k in ("grant_rev", "claim", "ack", "summary_rev", "end")
            if stage["events"][k] is not None
        ]
        if events:
            lines.append("- " + " → ".join(events))
        for code in ("missing", "waiting", "ok", "unknown"):
            names = [label[k] for k in CHECKS if stage["checks"][k] == code]
            if names:
                lines.append(f"- {label[code]} · " + " / ".join(names))
        lines.append("")
    lines.extend(["## " + t("当前工作区", "Current workspace"), ""])
    lines.extend(f"- {label[k]} · {label[doc['workspace'][k]]}" for k in WORKSPACE)
    lines.extend(["", doc["privacy"], "", f"Thoth Console · {doc['origin']}"])
    return "\n".join(lines)


def generate(store, language, *, key=None, example=None):
    require(language in ("zh", "en"), "BAD_COMMAND")
    if example is not None:
        require(example in ("complete", "gap") and key is None, "BAD_COMMAND")
        return build(example_case(example == "gap"), language, example)
    data = report(store, key)["case"]
    require(data is not None, "NOT_FOUND")
    return build(data, language)


def preview(store, body):
    require(isinstance(body, dict), "BAD_COMMAND")
    if set(body) == {"lang", "example"}:
        require(body["example"] in ("complete", "gap"), "BAD_COMMAND")
        doc = generate(None, body["lang"], example=body["example"])
    else:
        require(
            set(body) == {"lang", "id"} and isinstance(body["id"], str), "BAD_COMMAND"
        )
        doc = generate(store, body["lang"], key=body["id"])
    return {"report": doc, "markdown": markdown(doc)}
