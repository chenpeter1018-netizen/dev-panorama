// D13: display only recorded evidence. A missing event is never inferred from a later state.
const who = (s) => (s ? esc(s.platform + " · " + s.agent) : "—");
const fmt = (e) => (e ? `r${e.rev} · ${stamp(e.created)}` : "—");
const none = () => t("无回执", "No receipt");
const box = (name, text) =>
  text ? `<div class="rcFact"><small>${name}</small>${esc(text)}</div>` : "";
function report(e) {
  if (!e) return "";
  const details = e.point || e;
  const usage = e.op==="turn.record" ? `<small>${t("实际模型","Reported model")} · ${esc(e.model || t("未上报","Not reported"))}　Token · ${Number.isSafeInteger(e.tokens)? e.tokens.toLocaleString():t("未上报","Not reported")}</small>` : "";
  return `${usage}<p>${esc(e.note)}</p>${box(t("上报验证", "Reported checks"), details.checks)}
    ${box(t("遗留问题", "Open issues"), details.blockers)}${box(t("下一步", "Next"), details.next)}`;
}
function rules(ack) {
  return ack && ack.note !== "—" ? ack.note : null;
}
function stage(label, value, status = "") {
  return `<div class="rcStep ${status}"><span class="rcSignal"></span><b>${label}</b><small>${esc(value)}</small></div>`;
}
function ackSteps(ack) {
  return (
    stage(
      t("读取上下文", "Read context"),
      ack ? t("已回传", "Returned") + " · r" + ack.rev : none(),
      ack ? "ok" : "",
    ) +
    stage(
      t("确认规则", "Rules"),
      rules(ack)
        ? t("自报", "Reported") + " · " + ack.note
        : t("未声明", "Not reported"),
      rules(ack) ? "info" : "",
    )
  );
}
function opName(e) {
  return h(ops[e.op] || e.op);
}
function line(e, person, body, extra = "") {
  return `<div class="rcLine"><div class="rcDot">${ic(e.actor === "@web" ? "users-round" : "bot", 15)}</div>
    <div><div class="row wrap"><b>${opName(e)} · ${person}</b><small>${fmt(e)}</small></div>${body}
    <small>${esc([e.actor, ["task.grant", "task.revoke"].includes(e.op) ? null : e.run, e.point?.id, extra].filter(Boolean).join(" · "))}</small></div></div>`;
}
function projectDetail(w) {
  const { start, ack, summary, stop, resolved, worker } = w;
  const sorted = [start, ack, summary, stop, resolved]
    .filter(Boolean)
    .sort((a, b) => b.rev - a.rev);
  const exit = stop?.op === "work.exit";
  const stopLabel = exit
    ? stop.note
    : stop
      ? opName(stop)
      : t("未采集", "Not captured");
  const steps =
    stage(
      t("开始工作", "Start"),
      start ? "r" + start.rev : none(),
      start ? "ok" : "",
    ) +
    ackSteps(ack) +
    stage(
      t("工作摘要", "Summary"),
      summary
        ? opName(summary) + " · r" + summary.rev
        : resolved
          ? t("用户已补记", "Owner note")
          : t("待核对", "Check"),
      summary ? "ok" : "warn",
    ) +
    stage(
      t("结束信号", "End signal"),
      stopLabel,
      exit && stop.note !== "exit 0" ? "warn" : stop ? "info" : "",
    );
  return `<article class="rcWindow card">
    <div class="row wrap"><h2>${ic("bot")}${who(worker)}</h2>${tag(fmt(start || summary), "blue")}</div>
    <div class="rcTrack">${steps}</div>
    ${summary ? report(summary) : mut(t("暂未收到本轮摘要。", "No summary for this turn yet."))}${box(t("用户补记", "Owner note"), resolved?.note)}
    <details><summary>${t("逐条回执", "Event details")} · ${sorted.length}</summary>${sorted.map((e) => line(e, esc(actor(e.actor)), e === summary || e === resolved ? "" : `<p>${esc(e.note)}</p>`)).join("")}</details>
  </article>`;
}
function sessionList(data) {
  const turns = data.turns;
  if (!turns.length)
    return empty(
      t(
        "尚无项目级工作记录，任务执行请在上方选择任务查看。",
        "No project work recorded. Select a task above for run details.",
      ),
      btn("go:connect", t("工具接入", "Integrations"), "cable", "soft"),
    );
  return `<div class="rcColumns"><div id="rcFocus">${projectDetail(turns[0])}</div><div class="card rcList">
    <h2>${ic("history")}${t("项目工作轮次", "Project turns")}</h2>
    <div>${turns
      .map(
        (
          w,
          i,
        ) => `<button type="button" data-turn="${i}" aria-pressed="${i === 0}">
      <span>${who(w.worker)}<small>${fmt(w.start || w.summary)}${w.summary ? `<br>${t("模型","Model")} · ${esc(w.summary.model || t("未上报","Not reported"))}　Token · ${Number.isSafeInteger(w.summary.tokens)?w.summary.tokens.toLocaleString():t("未上报","Not reported")}` : ""}</small></span>
      ${tag(w.summary ? t("已记账", "Logged") : w.resolved ? t("已补记", "Noted") : t("待核对", "Check"), w.summary ? "teal" : w.resolved ? "blue" : "amber")}</button>`,
      )
      .join("")}</div>
    </div></div>`;
}
function runLabel(r) {
  return (
    {
      platform: t("跨工具接手", "Cross-tool takeover"),
      session: t("新会话接手", "New session"),
      resume: t("原会话恢复", "Same session"),
    }[r.transfer] || t("首次执行", "First run")
  );
}
function actionHint(q) {
  if (q.verdict === "manual")
    return t(
      "用户手动结单，没有执行验收记录。",
      "Closed manually. No run accepted.",
    );
  if (q.verdict === "accepted")
    return t("用户已验收本次提交。", "The owner accepted this submission.");
  if (q.grant)
    return t(
      "已授权，等待指定会话认领。",
      "Granted. Waiting for the assigned session to claim.",
    );
  if (q.status === "review")
    return t("已提交，等待用户验收。", "Submitted. Waiting for owner review.");
  if (q.status === "interrupted")
    return q.checkpoint
      ? t(
          "执行已中断，核对检查点后再授权。",
          "Interrupted. Verify the checkpoint before granting access.",
        )
      : t(
          "本轮缺少检查点，请人工复核。",
          "No checkpoint for the latest run. Owner review is needed.",
        );
  if (q.status === "queued")
    return t("仅排队，尚未授权。", "Queued. No grant yet.");
  return t(
    "任务执行中，换工具前请原会话交接。",
    "Running. Request a handoff before switching tools.",
  );
}
function runPanel(q, r, index) {
  const rows = q.history.filter((e) => r.events.includes(e.rev));
  const last = rows.find((e) =>
    ["run.interrupt", "run.submit", "task.hold"].includes(e.op),
  );
  const decision = rows.find((e) =>
    ["task.accept", "task.return"].includes(e.op),
  );
  const handoff = q.runs[index + 1];
  const transfer = handoff
    ? runLabel(handoff) + " · r" + handoff.claim_rev
    : last?.op === "run.interrupt"
      ? t("等待接手", "Awaiting takeover")
      : last
        ? opName(last)
        : t("执行中", "Running");
  const steps =
    stage(
      t("用户授权", "Grant"),
      r.grant_rev ? "r" + r.grant_rev : none(),
      r.grant_rev ? "ok" : "",
    ) +
    stage(t("认领执行", "Claim"), "r" + r.claim_rev, "ok") +
    ackSteps(r.ack) +
    stage(
      t("工作摘要", "Summary"),
      r.summary ? opName(r.summary) + " · r" + r.summary.rev : none(),
      r.summary ? "ok" : "",
    ) +
    stage(
      t("交接或提交", "Hand off / submit"),
      transfer,
      handoff ? "ok" : last ? "info" : "",
    ) +
    stage(
      t("用户验收", "Review"),
      decision
        ? opName(decision)
        : last?.op === "run.submit"
          ? t("待验收", "Pending")
          : t("未提交", "Not submitted"),
      decision?.op === "task.accept"
        ? "ok"
        : decision || last?.op === "run.submit"
          ? "warn"
          : "",
    );
  return `<article class="card rcRun"><div class="row wrap"><h2>${ic("bot")}${who(r.worker)}</h2>
    ${tag(runLabel(r), r.transfer === "platform" ? "teal" : "blue")}</div>
    <small>${r.from ? who(r.from) + " → " : ""}${esc(r.worker.id)} · ${esc(r.id)}</small>
    <div class="rcTrack">${steps}</div>
    ${last?.op === "task.hold" ? box(t("用户暂停原因", "Paused by owner"), last.note) : ""}
    ${last && last.op !== "task.hold" ? report(last) : r.summary ? report(r.summary) : mut(t("暂无该执行者的本轮摘要。", "No summary from this worker for this run."))}
    ${last && last.op !== "task.hold" && r.summary?.blockers ? box(t("摘要中的遗留问题", "Open issues in summary"), r.summary.blockers) : ""}
    ${rows
      .filter((e) => e.op === "turn.incomplete")
      .map((e) => tag(opName(e) + " · r" + e.rev, "amber"))
      .join(" ")}
  </article>`;
}

function taskDetail(q) {
  const log = q.history
    .map((e) =>
      line(
        e,
        esc(actor(e.actor)),
        e.target ? `<p>${who(e.target)} · ${esc(e.note)}</p>` : report(e),
        e.anchor ? "↳ r" + e.anchor : "",
      ),
    )
    .join("");
  return `<div class="rcTask stack"><div class="card rcTitle">
    <div class="row wrap"><h2>${esc(q.id)} · ${esc(q.title)}</h2>${badge(q)}</div>
    <div class="row wrap"><p>${actionHint(q)} ${q.grant ? who(q.grant) : ""}</p>
    ${actions(
      ["D24", "D25", "D26", "D27", "D28"].includes(release) ? btn("taskReport:"+q.id,t("协作报告","Task report"),"chart-column","primary") : "",
      btn("task:" + q.id, t("查看任务", "View task"), "list-checks", "soft"),
      btn(
        "transfer:" + q.id,
        t("切换工具", "Switch tools"),
        "git-compare-arrows",
        "soft",
      ),
    )}</div></div>
    ${q.runs
      .map((r, i) => runPanel(q, r, i))
      .reverse()
      .join("")}
    ${card("history", t("任务回执明细", "Task events"), log)}
    </div>`;
}
function attention(data) {
  const issues = data.issues;
  if (!issues.length) return "";
  const reasons = {
    work_pending: t("正在工作，等待摘要", "Work started, awaiting summary"),
    waiting: t("等待结束信号", "Waiting for end signal"),
    incomplete: t("未收到正常结束信号", "Missing or invalid end signal"),
    no_summary: t("缺少本轮摘要", "Missing turn summary"),
  };
  return card(
    "circle-alert",
    t("待核对", "Needs attention") + " · " + issues.length,
    issues
      .map(
        (x) => `<div class="rcIssue row wrap"><div><b>${reasons[x.reason]}</b>
      <small>${esc(actor(x.session))} · ${esc(x.task || t("项目会话", "Project"))} · r${x.anchor} · ${stamp(x.created)}</small></div>
      ${actions(
        x.task
          ? btn(
              "receipts:" + x.task,
              t("任务详情", "Task history"),
              "history",
              "quiet",
            )
          : "",
        btn(
          "resolve:" + x.anchor,
          t("人工补记", "Add owner note"),
          "notebook-pen",
          "soft",
        ),
      )}</div>`,
      )
      .join(""),
    "",
    "rcIssues",
  );
}
function metrics(c) {
  return `<div class="rcCounts">${[
    [
      t("工作摘要", "Summaries"),
      c.summaries,
      t("含检查点代记", "From checkpoints") + " " + c.auto,
    ],
    [
      t("跨工具接手", "Tool changes"),
      c.transfers,
      t("已认领执行", "Runs claimed") + " " + c.runs,
    ],
    [
      t("用户验收", "Accepted"),
      c.accepted,
      t("另有手动结单", "Manual closures") + " " + c.manual,
    ],
    [
      t("待核对", "To check"),
      c.issues,
      t("仅统计已收到的信号", "Known signals only"),
    ],
  ]
    .map(
      ([label, n, sub], i) =>
        `<div class="${i === 3 && n ? "rcCaution" : ""}"><span>${label}</span><strong>${n}</strong><small>${sub}</small></div>`,
    )
    .join("")}</div>`;
}
function tasks(data) {
  if (!data.tasks.length) return "";
  return card(
    "git-compare-arrows",
    t("按任务追踪", "Track by task"),
    data.tasks
      .map(
        (q) =>
          `<button type="button" class="rcRow" data-a="receipts:${q.id}"><span>${esc(q.id + " · " + q.title)}
    <small>${q.runs.length ? q.runs.map((r) => esc(r.worker.platform)).join(" → ") : actionHint(q)}</small></span>
    ${badge(q)}${chev()}</button>`,
      )
      .join(""),
  );
}
export async function mount(host, project) {
  if (!$("#receiptStyle")) {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.id = "receiptStyle";
    link.href = "/receipts.css";
    document.head.append(link);
  }
  const task = sourceFocus?.pid === project ? sourceFocus.task : "";
  if(["D24", "D25", "D26", "D27", "D28"].includes(release) && task && location.hash==="#"+project+"/receipts/"+task+"/report"){
    const {mountTaskReport}=await import("./task-report.js")
    if(host.isConnected) return mountTaskReport(host,project,task)
    return
  }
  const title = heading(
    t("执行回执", "Execution receipts"),
    t(
      "查看谁接手了工作、记录了什么，以及哪些步骤还需核对。",
      "See who took over, what they reported and which steps still need review.",
    ),
    actions(
      btn(
        "go:handoff",
        t("AI 接手中心", "AI handoff"),
        "git-compare-arrows",
        "soft",
      ),
      btn("reload", t("刷新", "Refresh"), "refresh-cw", "quiet"),
    ),
  );
  host.innerHTML = title + mut(t("正在核对回执…", "Checking receipts…"));
  const data = await api("receipts", { project, ...(task ? { task } : {}) });
  if (!host.isConnected || project !== pid || page !== "receipts") return;
  if (data.rev !== state.rev) {
    host.innerHTML =
      title +
      mut(
        t("记录已更新，请刷新。", "New records arrived. Refresh to continue."),
      );
    return;
  }
  const select = `<div class="rcControls"><label>${t("查看范围", "Scope")}<select id="rcScope">
    <option value="">${t("整个项目", "Whole project")}</option>
    ${state.tasks.map((q) => `<option value="${q.id}" ${task === q.id ? "selected" : ""}>${esc(q.id + " · " + q.title)}</option>`).join("")}</select></label>
    ${tag("r" + data.rev, "blue")}${btn("go:doctor", t("核对工具信号", "Check client signals"), "activity", "link")}</div>`;
  host.innerHTML =
    title +
    `<div id="rcCenter" class="stack"><section class="card rcHero">${select}${metrics(data.counts)}</section>
    <div class="rcLab"><div class="row wrap"><div class="grow"><b>${t("隔离交接自检", "Isolated handoff check")}</b>
      <small>${t("仅测试本机 MCP。使用临时 Git 项目和两个模拟会话，不调用模型，不改当前项目。", "Two simulated sessions use local MCP in a temporary Git repo. No model or project changes.")}</small></div>
      ${actions(
        btn("example", t("D06 历史实测", "D06 prior trial"), "route", "quiet"),
        `<button id="rcCheck" class="soft">${ic("activity")}${t("运行自检", "Run check")}</button>`,
      )}</div>
      <div id="rcResult" role="status"></div></div>
    ${attention(data)}${task ? taskDetail(data.tasks[0]) : sessionList(data) + tasks(data)}
    <div class="rcCaveat">${t("平台和规则阅读由会话自报。上下文回传能核对版本，无法证明理解。未接入的对话不可见，补记不替代原始摘要。", "Platform and rule reading are self-reported. A returned receipt correlates a revision, not comprehension. Unobserved turns are unknown. Owner notes are separate.")}</div></div>`;
  const check = host.querySelector("#rcCheck"),
    result = host.querySelector("#rcResult");
  check.onclick = async () => {
    check.disabled = true;
    result.textContent = t("正在验证临时会话…", "Checking isolated sessions…");
    try {
      const trial = await api("rehearsal", {});
      result.innerHTML = `<div class="rcFact">${tag(t("模拟交接通过", "Simulation passed"), "teal")} ${t("随机标记一致，已提交待验收。真实客户端和钩子仍需独立验证。", "Label matched. Submitted for review. Clients and hooks need separate verification.")}${trial.stages.map((s, i) => `<small>${i ? "B" : "A"} · ${t("认领", "Claim")} r${s.claim} → ${t("回传", "Acknowledge")} r${s.ack} → ${t("摘要", "Summary")} r${s.summary} → ${i ? t("提交", "Submit") : t("交接", "Hand off")} r${s.end}</small>`).join("")}</div>`;
    } catch (e) {
      result.textContent = msg(e);
    } finally {
      check.disabled = false;
    }
  };
  host.querySelector("#rcScope").onchange = (e) =>
    go("receipts" + (e.target.value ? "/" + e.target.value : ""));
  host.querySelectorAll("[data-turn]").forEach(
    (b) =>
      (b.onclick = () => {
        const idx = Number(b.dataset.turn);
        host
          .querySelectorAll("[data-turn]")
          .forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
        host.querySelector("#rcFocus").innerHTML = projectDetail(
          data.turns[idx],
        );
        if (window.innerWidth < 980)
          host.querySelector("#rcFocus").scrollIntoView({ block: "nearest" });
      }),
  );
}
