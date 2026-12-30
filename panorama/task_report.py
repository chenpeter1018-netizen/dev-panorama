"""Per-task evidence from one read transaction. Export is an explicit projection."""

from .doctor import HOSTS
from .receipts import platform, receipts
from .store import OWNER, require

OPS = {
    "task.queue": ("任务排队", "Queued"),
    "task.grant": ("用户授权", "Access granted"),
    "task.revoke": ("用户撤回授权", "Grant revoked"),
    "run.claim": ("认领执行", "Claimed"),
    "context.ack": ("确认上下文", "Context acknowledged"),
    "turn.record": ("主动记账", "Explicit log"),
    "turn.auto": ("检查点自动摘要", "Checkpoint summary"),
    "turn.backfill": ("补充历史记录", "Backfilled log"),
    "turn.started": ("执行轮次开始", "Turn started"),
    "turn.observed": ("收到结束信号", "End signal"),
    "turn.incomplete": ("结束信号异常", "Incomplete turn"),
    "turn.resolve": ("用户补记", "Owner note"),
    "run.checkpoint": ("保存检查点", "Checkpoint saved"),
    "run.interrupt": ("主动交接", "Handed off"),
    "task.hold": ("用户暂停", "Paused by owner"),
    "task.return": ("用户退回", "Returned by owner"),
    "task.recheck": ("用户复核文件", "Workspace reviewed"),
    "run.submit": ("提交验收", "Submitted"),
    "task.accept": ("本机用户验收", "Accepted by local owner"),
    "task.finish": ("用户直接完成", "Closed manually"),
}
FLOW = {
    "first": ("首次认领", "First claim"),
    "platform": ("跨平台接手", "Switched platforms"),
    "session": ("同平台换会话", "New session"),
    "resume": ("原会话继续", "Session resumed"),
}
STATUS = {
    "workflow_paused": (
        "工作流已暂停", "Workflow paused",
        "请先在开发工作流中核对暂停原因并恢复流程。", "Review the pause in Workflow and resume before continuing.",
    ),
    "owner": (
        "等待本机用户处理", "Owner action required",
        "这一步由用户负责。请核对要求，在任务详情中直接完成。", "This step belongs to the owner. Check the requirements and close it from task details.",
    ),
    "queued": (
        "排队中，等待授权",
        "Queued, awaiting a grant",
        "请先选定执行会话和工作范围。",
        "Choose an executor and scope.",
    ),
    "granted": (
        "已授权，等待认领",
        "Granted, awaiting claim",
        "请在获授权的会话中核对任务简报并认领。",
        "Review the brief and claim the task in the authorized session.",
    ),
    "running": (
        "正在执行",
        "Work in progress",
        "等待执行者记录工作摘要，交接或提交验收。",
        "Await the worker’s summary, handoff or submission.",
    ),
    "interrupted": (
        "已交接，等待接手",
        "Ready for takeover",
        "核对上次检查点，再向接手会话授权。",
        "Review the checkpoint before granting the next session access.",
    ),
    "recovered": (
        "恢复副本时已暂停",
        "Paused on restore",
        "核对源码并重新绑定目录，再确认检查点和授权。",
        "Verify and link the source, then review the checkpoint and grant access.",
    ),
    "paused": (
        "用户已暂停",
        "Paused by owner",
        "核对暂停原因和文件，确认检查点后再授权。",
        "Review the pause and files before authorizing a restart.",
    ),
    "returned": (
        "已退回，等待修改",
        "Returned for changes",
        "查看用户退回意见，再安排修改。",
        "Review owner feedback before assigning changes.",
    ),
    "review": (
        "已提交，等待用户验收",
        "Awaiting owner review",
        "请核对交付物和上报的检查结果，再决定验收或退回。",
        "Review the work and reported checks before accepting or returning it.",
    ),
    "accepted": (
        "本机用户已验收",
        "Accepted by local owner",
        "记录来自本机网页的验收操作，未采集验收人实名。",
        "The local web app recorded acceptance. It does not identify a person.",
    ),
    "manual": (
        "用户直接完成",
        "Closed manually",
        "用户直接完成了排队任务，没有 Agent 提交验收记录。",
        "The owner closed a queued task without an agent submission.",
    ),
    "unknown": (
        "验收记录待核对",
        "Review evidence missing",
        "请核对原始回执。",
        "Inspect the original receipts.",
    ),
}
END = ("run.interrupt", "run.submit", "task.hold")


def compile_report(trace, lang):
    idx = int(lang == "en")

    def t(zh, en):
        return en if idx else zh

    task = trace["tasks"][0]
    history = list(reversed(task["history"]))
    timeline = []
    by_run = {}
    numbers = {r["id"]: n for n, r in enumerate(task["runs"], 1)}
    aliases = {}
    actors = []
    actors_by_id = {r["session"]: r["worker"] for r in task["runs"]}
    actors_by_id.update(trace.get("actors", {}))
    for e in history:
        if e.get("target"):
            actors_by_id[e["target"]["id"]] = e["target"]

    def alias(sid):
        if sid == "@local":
            return t("本机恢复", "Local recovery")
        if sid == OWNER:
            return t("本机用户", "Local owner")
        if sid not in aliases:
            worker = actors_by_id.get(sid)
            name = platform(worker["platform"]) if worker else None
            label = name if name in HOSTS else t("其他平台", "Other platform")
            aliases[sid] = (
                label + " · " + t("会话 ", "Session ") + str(len(actors) + 1).zfill(2)
            )
            actors.append(aliases[sid])
        return aliases[sid]

    # Assign aliases by first claim, even if a grant was withdrawn earlier.
    for r in task["runs"]:
        alias(r["session"])
    pending_grant = None
    control = None
    for e in history:
        op = e["op"]
        if op not in OPS:
            continue
        if op == "task.grant":
            pending_grant = e.get("target")
        target = pending_grant if op in ("task.grant", "task.revoke") else None
        if op in ("task.revoke", "run.claim"):
            pending_grant = None
        if op in ("task.hold", "task.return", "run.interrupt", "run.claim"):
            control = "restore" if op == "task.hold" and e["actor"] == "@local" else op
        # Grants and revocations on interrupted tasks can refer to the preceding run.
        run = None if op in ("task.grant", "task.revoke") else e["run"]
        if run in numbers:
            by_run.setdefault(run, []).append(e)
        timeline.append(
            {
                "sequence": len(timeline) + 1,
                "event": op,
                "label": t("恢复时暂停", "Paused on restore") if op=="task.hold" and e["actor"]=="@local" else OPS[op][idx],
                "actor": alias(e["actor"]),
                "target": alias(target["id"]) if target else None,
                "attempt": numbers.get(run),
            }
        )

    rows = []
    for r in task["runs"]:
        events = by_run.get(r["id"], [])
        end = next((e["op"] for e in events if e["op"] in END), None)
        decision = next(
            (
                e["op"]
                for e in reversed(events)
                if e["op"] in ("task.accept", "task.return")
            ),
            None,
        )
        ack = r.get("ack")
        summary = r.get("summary")
        flow = r.get("transfer") or "first"
        checks = sum(
            bool((e.get("point") or e).get("checks"))
            for e in events
            if e["actor"] == r["session"]
        )
        logged = summary["op"] if summary else None
        rules = bool(
            ack and ack["note"] in ("AGENTS.md", "CLAUDE.md", "AGENTS.md+CLAUDE.md")
        )
        outcome = decision or end
        restored = outcome == "task.hold" and any(
            e["op"] == "task.hold" and e["actor"] == "@local" for e in events
        )
        rows.append(
            {
                "number": len(rows) + 1,
                "worker": alias(r["session"]),
                "transfer": flow,
                "transition": FLOW[flow][idx],
                "result": t("恢复时暂停", "Paused on restore") if restored else (
                    OPS[outcome][idx] if outcome else t("执行中", "In progress")
                ),
                "end": end,
                "decision": decision,
                "granted": bool(r.get("grant_rev")),
                "acknowledged": bool(ack),
                "rules_declared": rules,
                "summary": logged,
                "log": OPS[logged][idx]
                if logged
                else (
                    t("缺少摘要", "Missing log")
                    if end
                    else t("等待摘要", "Awaiting log")
                ),
                "check_records": checks,
                "checkpoints": sum(
                    bool(e.get("point")) for e in events if e["actor"] == r["session"]
                ),
            }
        )
    phase = task["status"]
    if phase == "accepted":
        phase = task.get("verdict", "unknown")
    elif task.get("flow_paused"):
        phase = "workflow_paused"
    elif task.get("owner_step") and phase == "queued":
        phase = "owner"
    elif task["grant"]:
        phase = "granted"
    elif phase == "interrupted":
        phase = {"restore": "recovered", "task.hold": "paused", "task.return": "returned"}.get(
            control, "interrupted"
        )
    if phase not in STATUS:
        phase = "unknown"
    counts = {k: sum(e["event"] == k for e in timeline) for k in OPS}
    moves = {k: sum(row["transfer"] == k for row in rows) for k in FLOW}
    closed = [row for row in rows if row["end"]]
    metrics = {
        "runs": len(rows),
        "executors": len({row["worker"] for row in rows}),
        "platform_changes": moves["platform"],
        "session_changes": moves["session"],
        "resumptions": moves["resume"],
        "pauses": counts["task.hold"],
        "returns": counts["task.return"],
        "submissions": counts["run.submit"],
        "closed": len(closed),
        "logged": sum(bool(row["summary"]) for row in closed),
        "task_notes": sum(
            e["event"] == "turn.record" and not e["attempt"] for e in timeline
        ),
        "explicit": counts["turn.record"],
        "automatic": counts["turn.auto"],
        "checks": sum(r["check_records"] for r in rows),
        "reminders": len(trace["issues"]),
    }
    return {
        "schema": "dev-panorama.task-report.v1",
        "language": lang,
        "title": t("任务协作报告", "Task collaboration report"),
        "phase": phase,
        "outcome": STATUS[phase][idx],
        "next": STATUS[phase][idx + 2],
        "assigned": alias(task["grant"]["id"]) if task["grant"] else None,
        "verdict": OPS["task.accept"][idx]
        if phase == "accepted"
        else OPS["task.finish"][idx]
        if phase == "manual"
        else t("未验收", "Not accepted"),
        "metrics": metrics,
        "runs": rows,
        "timeline": timeline,
        "evidence": t(
            "接手按新会话成功认领计数。检查数为执行者上报检查的记录数，未独立复测。摘要覆盖按已结束的执行统计。",
            "A handoff counts when a new session claims the task. Check records are self-reports, not independent tests. Log coverage counts ended runs.",
        ),
        "privacy": t(
            "导出仅保留标准平台名、任务内会话代号和操作顺序。隐藏项目、任务正文、人员姓名、原始编号、时间、路径和备注。",
            "Exports keep standard platform names, task-local aliases and event order. They omit project and task text, names, original IDs, times, paths and notes.",
        ),
    }


def generate(store, project, task, lang):
    require(
        isinstance(project, str)
        and isinstance(task, str)
        and task
        and lang in ("zh", "en"),
        "BAD_COMMAND",
    )
    return compile_report(receipts(store, project, task, include_actors=True), lang)


def markdown(doc):
    def t(zh, en):
        return en if doc["language"] == "en" else zh

    m = doc["metrics"]
    lines = ["# " + doc["title"], "", "## " + doc["outcome"], "", doc["next"], ""]
    if doc["assigned"]:
        lines.extend(
            [t("获授权会话", "Authorized session") + " · " + doc["assigned"], ""]
        )
    lines.extend(
        [
            f"- {t('执行次数', 'Runs')} {m['runs']} · {t('执行会话', 'Executors')} {m['executors']}",
            f"- {t('跨平台接手', 'Platform changes')} {m['platform_changes']} · {t('同平台换会话', 'Session changes')} {m['session_changes']} · {t('原会话继续', 'Resumptions')} {m['resumptions']}",
            f"- {t('用户暂停', 'Pauses')} {m['pauses']} · {t('退回', 'Returns')} {m['returns']} · {t('提交', 'Submissions')} {m['submissions']}",
            f"- {t('已结束执行的摘要', 'Closed runs logged')} {str(m['logged']) + '/' + str(m['closed']) if m['closed'] else '—'} · {t('主动记账', 'Explicit logs')} {m['explicit']} · {t('自动摘要', 'Automatic logs')} {m['automatic']}",
            f"- {t('未绑定执行的记账', 'Logs outside runs')} {m['task_notes']}",
            f"- {t('上报检查', 'Reported checks')} {m['checks']} · {t('任务提醒', 'Task reminders')} {m['reminders']}",
            "- " + doc["verdict"],
            "",
            doc["evidence"],
            "",
        ]
    )
    if doc["runs"]:
        lines.extend(["## " + t("执行过程", "Execution history"), ""])
    for r in doc["runs"]:
        lines.extend(
            [
                f"### {r['number']}. {r['worker']} · {r['transition']}",
                "",
                r["result"] + " · " + r["log"],
                " · ".join(
                    name + " " + (t("有", "Yes") if r[k] else t("无", "No"))
                    for k, name in [
                        ("granted", t("授权", "Grant")),
                        ("acknowledged", t("上下文确认", "Context")),
                        ("rules_declared", t("规则声明", "Rules declared")),
                    ]
                ),
                f"{t('检查点', 'Checkpoints')} {r['checkpoints']} · {t('上报检查', 'Check records')} {r['check_records']}",
                "",
            ]
        )
    lines.extend(["## " + t("操作时间线", "Event sequence"), ""])
    for e in doc["timeline"]:
        lines.append(
            f"{e['sequence']}. {e['actor']} · {e['label']}"
            + (" → " + e["target"] if e["target"] else "")
        )
    lines.extend(["", doc["privacy"]])
    return "\n".join(lines)


def preview(store, body):
    require(
        isinstance(body, dict) and set(body) == {"project", "task", "lang"},
        "BAD_COMMAND",
    )
    doc = generate(store, body["project"], body["task"], body["lang"])
    return {"report": doc, "markdown": markdown(doc)}
