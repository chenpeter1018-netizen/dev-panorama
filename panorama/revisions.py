"""Owner-approved changes to an existing project's plan, including pre-D14 projects."""

import json
from contextlib import closing

from .planning import DELIVERY, OPTION_NAMES, proposal, saved, text
from .store import OWNER, digest, mutate, now, pack, require, revision

DELIVERY_FIELDS = ("market", "kind", "launch", *DELIVERY)
LABELS = {
    **DELIVERY,
    "customOptions": ("自定义能力", "Custom features"),
    "accent": ("主题色", "Accent"),
    "focus": ("重点需求", "Priority requirement"),
    "idea": ("项目描述", "Description"),
    "kind": ("项目类型", "Project type"),
    "vision": ("项目理念", "Vision"),
    "audience": ("目标用户", "Audience"),
    "flow": ("主流程", "User flow"),
    "options": ("功能范围", "Features"),
    "launch": ("交付目标", "Launch goal"),
    "market": ("发布地区", "Market"),
    "extra": ("补充需求", "New requirement"),
    "tasks": ("任务排队", "Queue"),
}
FEATURES = {
    "data": (
        "重开后数据仍可读取，验证备份恢复。",
        "Reopen saved data and verify recovery from a backup.",
    ),
    "accounts": (
        "验证登录、登出和无权限访问被拒绝。",
        "Check sign-in, sign-out and denied access.",
    ),
    "files": (
        "验证上传、下载权限和超限文件提示。",
        "Check uploads, download permissions and size limits.",
    ),
    "payment": (
        "用模拟订单验证成功、退款和重复回调不重复扣款。",
        "Test payment, refund and duplicate callbacks with a simulated order.",
    ),
    "notify": (
        "用测试收件人验证送达、退订和失败重试。",
        "Verify delivery, unsubscribe and retry with a test recipient.",
    ),
    "ai": (
        "用样例验证结果、超时提示和调用限额。",
        "Test response, timeout and quota handling with sample input.",
    ),
}


def timeline(db):
    """Return metadata only. D14 has one row, no schema migration is needed to read it."""
    if not saved(db):
        return []
    return [
        {
            "version": row["id"],
            "rev": row["rev"],
            "created": row["created"],
            "labels": json.loads(row["labels"] or "[]"),
            "queued": json.loads(row["queued"] or "[]"),
        }
        for row in db.execute("""
            SELECT p.id, e.rev, e.created, json_extract(p.body,'$.change.labels') AS labels,
                   json_extract(p.body,'$.change.queued') AS queued
            FROM plan p JOIN events e ON e.rev=COALESCE(json_extract(p.body,'$.change.rev'),
                (SELECT rev FROM events WHERE op='plan.confirm' ORDER BY rev LIMIT 1))
            ORDER BY p.id DESC""")
    ]


def inspect_plan(store, pid, version=None):
    store.project(pid)
    with closing(store.open(pid)) as db:
        db.execute("BEGIN")
        history = timeline(db)
        result = {"project": pid, "history": history}
        if version is not None:
            require(
                type(version) is int
                and any(row["version"] == version for row in history),
                "NOT_FOUND",
            )
            result["plan"] = json.loads(
                db.execute("SELECT body FROM plan WHERE id=?", (version,)).fetchone()[0]
            )
        return result


def identity(job):
    return job["phase"], job["title"], job["accept"]


def delta_jobs(plan, old, extra, fields, t):
    """Keep still-relevant suggestions. Feature changes get their own acceptance tests."""
    spec = plan["spec"]
    jobs = plan["tasks"]
    if old:
        prior = old["spec"]
        changed = set(prior["options"]) ^ set(spec["options"])
        old_deltas = {j["feature"]: j for j in old["tasks"] if "feature" in j}
        # D14 bundled all features in one check. Retain that check until the selection changes.
        deferred_bundle = any(
            j["phase"] == 1
            and not j.get("task")
            and (
                j.get("aggregate")
                or (
                    not old.get("version")
                    and len(old["tasks"]) == 7
                    and j is old["tasks"][4]
                )
            )
            for j in old["tasks"]
        )
        if changed or old_deltas:
            jobs[:] = [j for j in jobs if not j.get("aggregate")]
            for key in OPTION_NAMES:
                if key not in changed and key in old_deltas:
                    jobs.append(dict(old_deltas[key]))
                elif key not in changed and key in spec["options"] and deferred_bundle:
                    jobs.append(
                        {
                            "phase": 1,
                            "feature": key,
                            "deferred": True,
                            "title": t("验证", "Verify")
                            + " · "
                            + t(*OPTION_NAMES[key]),
                            "accept": t(*FEATURES[key]),
                        }
                    )
                elif key in changed:
                    enabled = key in spec["options"]
                    verb = t("接入", "Add") if enabled else t("停用", "Retire")
                    name = t(*OPTION_NAMES[key])
                    check = (
                        t(*FEATURES[key])
                        if enabled
                        else t(
                            "确认入口和调用已停用，核对既有数据的保留方式，避免误删。",
                            "Verify that the feature is disabled and existing data is preserved.",
                        )
                    )
                    jobs.append(
                        {
                            "phase": 1,
                            "feature": key,
                            "title": verb + " · " + name,
                            "accept": check,
                        }
                    )
        for job in old["tasks"]:
            if job.get("custom"):
                jobs.append(dict(job))
        context = [k for k in DELIVERY_FIELDS if k in fields]
        if context:
            names = t("、", ", ").join(t(*LABELS[k]) for k in context)
            jobs.append(
                {
                    "phase": 0,
                    "context": True,
                    "title": t("复核变更", "Review changes") + " · " + names,
                    "accept": t(
                        "依据新方案复核入口、托管和适用条件，标记新增准备项及风险。",
                        "Review entry points, hosting and prerequisites for the new plan. Identify new requirements and risks.",
                    ),
                }
            )
        else:
            jobs.extend(dict(j) for j in old["tasks"] if j.get("context"))
    if extra:
        require(
            isinstance(extra, dict) and set(extra) == {"title", "accept"}, "BAD_COMMAND"
        )
        new = {
            "phase": 1,
            "custom": True,
            "title": text(extra, "title", 120),
            "accept": text(extra, "accept", 500),
        }
        require(all(identity(j) != identity(new) for j in jobs), "DUPLICATE_JOB")
        jobs.append(new)
    jobs.sort(key=lambda j: j["phase"])


def preview(db, project, data):
    existing = {
        r["title"]: r["id"]
        for r in db.execute("SELECT id,title FROM tasks ORDER BY rowid")
    }
    return build(project, data, saved(db), existing, revision(db))


def build(project, data, old, existing, rev):
    require(
        isinstance(data, dict)
        and set(data) == {"spec", "base", "extra"}
        and type(data["base"]) is int
        and isinstance(data["extra"], dict),
        "BAD_COMMAND",
    )
    version = old.get("version", 1) if old else 0
    require(version == data["base"], "PLAN_CONFLICT")
    spec = data["spec"]
    require(
        isinstance(spec, dict)
        and spec.get("id") == project["id"]
        and spec.get("name") == project["name"],
        "PLAN_TARGET",
    )
    plan = proposal(spec)["plan"]
    s = plan["spec"]
    s["name"] = project["name"]  # Preserve intentional whitespace in legacy names.
    require(not old or old["spec"]["lang"] == s["lang"], "PLAN_TARGET")

    def t(zh, en):
        return zh if s["lang"] == "zh" else en

    fields = [
        k
        for k in LABELS
        if k in s.keys() | (old["spec"].keys() if old else set())
        and (not old or s.get(k) != old["spec"].get(k))
    ]
    if data["extra"]:
        fields.append("extra")
    delta_jobs(plan, old, data["extra"], fields, t)
    prior = {identity(j): j for j in old["tasks"]} if old else {}
    choices, carried, similar, suggested = [], [], {}, []
    for index, job in enumerate(plan["tasks"]):
        before = prior.get(identity(job))
        if job.get("context") and any(
            k in fields for k in DELIVERY_FIELDS
        ):
            before = None
        if before and before.get("task"):
            job["task"] = before["task"]
            carried.append(job["task"])
        else:
            choices.append(index)
            if job["title"] in existing:
                similar[index] = existing[job["title"]]
            elif not before and old and not job.get("deferred"):
                suggested.append(index)
    retired = (
        [j["task"] for j in old["tasks"] if j.get("task") and j["task"] not in carried]
        if old
        else []
    )
    plan["version"] = version + 1
    return {
        "plan": plan,
        "fields": fields,
        "choices": choices,
        "similar": similar,
        "suggested": suggested,
        "retired": retired,
        "rev": rev,
        "expected": digest(pack([project["id"], version, plan, fields, rev])),
    }


def example(lang):
    """Read-only, deterministic example. No project, file or revision is saved."""
    require(lang in ("zh", "en"), "BAD_COMMAND")
    zh = lang == "zh"
    before = proposal(
        {
            "idea": "宠物预约小程序" if zh else "Pet booking mini program",
            "lang": lang,
            "id": "booking-example",
            "options": ["data", "notify"],
        }
    )["plan"]
    for n, job in enumerate(before["tasks"], 1):
        job["task"] = f"T-{n:03}"
    spec = {
        **before["spec"],
        "launch": "public",
        "market": "cn" if zh else "global",
        "options": ["accounts", "data", "payment", "notify"],
    }
    extra = {
        "title": "支持改约" if zh else "Reschedule a booking",
        "accept": "改约成功释放旧时段，失败时保留原预约。"
        if zh
        else "Free the old slot only after a successful change.",
    }
    result = build(
        before["spec"], {"base": 1, "spec": spec, "extra": extra}, before, {}, 0
    )
    return {**result, "before": before}


def compare(store, pid, data):
    project = store.project(pid)
    with closing(store.open(pid)) as db:
        db.execute("BEGIN")
        return preview(db, project, data)


def save(db, project, actor, data):
    """Run only inside Store.apply's write transaction, together with every new task."""
    require(actor == OWNER, "FORBIDDEN")
    require(set(data) == {"spec", "extra", "base", "expected", "queue"}, "BAD_COMMAND")
    out = preview(db, project, {k: data[k] for k in ("spec", "extra", "base")})
    require(data["expected"] == out["expected"], "PLAN_STALE")
    queue = data["queue"]
    require(
        isinstance(queue, list)
        and all(type(i) is int and i in out["choices"] for i in queue)
        and queue == sorted(set(queue)),
        "BAD_COMMAND",
    )
    require(out["fields"] or queue, "NO_PLAN_CHANGE")
    plan = out["plan"]
    queued = []
    for index in queue:
        job = plan["tasks"][index]
        item, title = mutate(
            db, project, actor, "task.queue", {"title": job["title"]}, ""
        )
        job["task"] = item["task"]
        queued.append(item["task"])
        db.execute(
            "INSERT INTO events(op,actor,task,note,created) VALUES ('task.queue',?,?,?,?)",
            (actor, item["task"], title, now()),
        )
    labels = [
        LABELS[key][int(plan["spec"]["lang"] == "en")]
        for key in out["fields"] or ["tasks"]
    ]
    plan["change"] = {
        "labels": labels,
        "queued": queued,
        "rev": revision(db) + 1,
        "retired": out["retired"],
    }
    db.execute(
        "CREATE TABLE IF NOT EXISTS plan(id INTEGER PRIMARY KEY, body TEXT NOT NULL)"
    )
    db.execute("INSERT INTO plan VALUES(?,?)", (plan["version"], pack(plan)))
    db.execute(
        "UPDATE catalog.projects SET vision=? WHERE id=?",
        (plan["spec"]["vision"], project["id"]),
    )
    return {
        "version": plan["version"],
        "queued": queued,
    }, f"v{plan['version']} · " + " / ".join(labels)
