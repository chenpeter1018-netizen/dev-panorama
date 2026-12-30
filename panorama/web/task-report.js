import { button, mountReport } from "./relay-report.js";

const row = (label, value) =>
  `<div class="trPair"><span>${label}</span><strong>${esc(value)}</strong></div>`;
const mark = (yes, name) =>
  `<span class="trMark ${yes ? "trYes" : ""}">${ic(yes ? "circle-check" : "circle-dashed", 15)}${name}</span>`;
function execution(run) {
  const paused = run.decision === "task.return" || run.end === "task.hold";
  return `<details class="rpStage rp-${paused ? "incomplete" : run.end ? "verified" : "running"}">
 <summary><span class="rpStep">${String(run.number).padStart(2, "0")}</span>
 <div class="rpGrow"><div class="rpLine"><strong>${esc(run.worker)}</strong><span class="trStatus">${esc(run.transition)}</span></div>
 <div class="rpMeta">${esc(run.log)} · ${t("上报检查", "Checks reported")} ${run.check_records} · ${t("检查点", "Checkpoints")} ${run.checkpoints}</div></div>
 <strong class="rpState">${esc(run.result)}</strong>${ic("chevron-down", 15)}</summary>
 <div class="rpMore rpLine">${mark(run.granted, t("用户授权", "Grant"))}${mark(run.acknowledged, t("确认上下文", "Context"))}${mark(run.rules_declared, t("声明规则", "Rules declared"))}${mark(run.summary, t("有执行摘要", "Summary"))}${mark(run.check_records, t("有检查记录", "Checks reported"))}</div></details>`;
}
function draw({ report: r }, notice, task) {
  const m = r.metrics,
    handoffs = m.platform_changes + m.session_changes;
  const stat = (name, value, hint, icon) =>
    `<div class="rpStat"><div>${ic(icon, 16)}${name}</div><b>${value}</b><span>${hint}</span></div>`;
  const alert = ["paused", "workflow_paused", "returned", "unknown"].includes(r.phase);
  const timeline = [...r.timeline]
    .reverse()
    .map(
      (e) =>
        `<li><span>${e.sequence}</span><strong>${esc(e.label)}</strong><div>${esc(e.actor)}${e.target ? " → " + esc(e.target) : ""}</div></li>`,
    )
    .join("");
  return `<div id="rp" class="taskReport" data-phase="${r.phase}">
 <div class="rpRow"><div><h1>${esc(r.title)}</h1><p>${ic("lock-keyhole", 14)}${esc(task)} · ${t("默认隐藏名称与正文", "Names and text hidden")}</p></div>
 <div class="rpButtons">${button("back", t("执行回执", "Receipts"), "arrow-left", "quiet")}${button("copy", t("复制报告", "Copy report"), "copy")}${button("md", t("下载 Markdown", "Download Markdown"), "download", "primary")}${button("json", "JSON", "download")}</div></div>
 <div class="rpNotice" role="status">${esc(notice)}</div>
 <section class="rpBanner ${alert ? "rpAlert" : ""}">
 <div class="rpRow"><div class="rpLine"><span class="rpSource">${ic("git-branch", 15)}${t("项目任务", "Project task")}</span>${m.runs ? t("首位执行者", "Started by") + " · " + esc(r.runs[0].worker) : t("暂无执行者", "No claims yet")}</div>
 <div class="rpButtons">${button("details", t("查看本机明细", "Local details"), "eye", "soft")}${button("refresh", t("刷新", "Refresh"), "refresh-cw", "quiet")}</div></div>
 <div class="rpLead"><div class="rpBadge">${ic(alert ? "circle-alert" : r.phase === "accepted" ? "badge-check" : "activity", 26)}</div><div><h2>${esc(r.outcome)}</h2><p>${r.assigned ? esc(r.assigned) + " · " : ""}${esc(r.next)}</p></div></div>
 <div class="rpStats">
 ${stat(t("执行次数", "Runs"), m.runs, t("执行会话 ", "Sessions ") + m.executors, "square-terminal")}
 ${stat(t("会话接手", "Handoffs"), handoffs, t("跨平台 ", "Across tools ") + m.platform_changes + t(" · 同平台 ", " · Same tool ") + m.session_changes, "git-compare-arrows")}
 ${stat(t("执行摘要覆盖", "Closed runs logged"), m.closed ? `${m.logged}<small> / ${m.closed}</small>` : "—", t("主动记账 ", "Explicit ") + m.explicit + t(" · 自动摘要 ", " · Auto ") + m.automatic, "notebook-pen")}
 ${stat(t("用户退回", "Returns"), m.returns, t("暂停 ", "Pauses ") + m.pauses + t(" · 提交 ", " · Submissions ") + m.submissions, "undo-2")}</div></section>
 <div class="rpCols"><div class="rpRail">
 <section class="rpCard"><div class="rpRow"><h2>${ic("route", 19)}${t("执行过程", "Execution history")}</h2><small>${t("按认领顺序", "In claim order")}</small></div>
 ${r.runs.map(execution).join("") || `<div class="trEmpty">${ic("clock-3", 21)}${t("还没有会话认领这项任务。任务级记账保留在操作时间线。", "No session has claimed this task. Task notes appear in the event sequence.")}</div>`}
 <p class="rpHint">${esc(r.evidence)}</p></section>
 <section class="rpCard"><div class="rpRow"><h2>${ic("history", 19)}${t("操作时间线", "Task timeline")}</h2><small>${t("最近的操作在前", "Latest first")}</small></div><ol class="trTimeline">${timeline}</ol></section></div>
 <div class="rpRail"><section class="rpCard"><h2>${ic("list-checks", 19)}${t("交付与验收", "Delivery and review")}</h2>
 ${row(t("验收状态", "Decision"), r.verdict)}
 ${row(t("原会话继续", "Resumptions"), m.resumptions)}
 ${row(t("上报检查记录", "Check records"), m.checks)}
 ${row(t("未绑定执行的记账", "Notes outside runs"), m.task_notes)}
 ${row(t("任务提醒", "Task reminders"), m.reminders)}
 </section>
 <section class="rpCard"><h2>${ic("shield-check", 19)}${t("分享范围", "What’s shared")}</h2><p class="rpHint">${esc(r.privacy)}</p>
 <div class="rpButtons">${button("preview-md", t("预览 Markdown", "Preview Markdown"), "eye", "soft")}${button("preview-json", t("预览 JSON", "Preview JSON"), "code-xml", "quiet")}</div></section></div></div></div>`;
}
function details(q) {
  const local = (label, text) =>
    text ? `<p><b>${label}</b>　${esc(text)}</p>` : "";
  const lines = q.history
    .map((e) => {
      const who =
        e.actor === "@web" ? t("本机用户", "Local owner") : actor(e.actor);
      const info = e.point || e;
      return `<div class="trEvent"><strong>${esc(who)} · ${esc(e.op)}</strong><small>r${e.rev} · ${stamp(e.created)}</small>${local(t("记录", "Note"), e.note)}${local(t("上报检查", "Reported checks"), info.checks)}${local(t("阻塞", "Blockers"), info.blockers)}${local(t("下一步", "Next"), info.next)}</div>`;
    })
    .join("");
  popup(
    t("仅本机查看", "Local details"),
    `<div id="trPrivate"><h2>${esc(q.title)}</h2><p>${t("以下原始记录不包含在复制和下载的报告中。", "These original records are excluded from copied and downloaded reports.")}</p>${lines}</div>`,
    true,
  );
}
export async function mountTaskReport(host, project, task) {
  if (!$("#trStyle"))
    document.head.insertAdjacentHTML(
      "beforeend",
      '<link id="trStyle" rel="stylesheet" href="/task-report.css">',
    );
  const lang = en ? "en" : "zh";
  return mountReport(host, {
    read: () => api("task-report", { project, task, lang }),
    draw: (payload, notice) => draw(payload, notice, task),
    back: () => go("receipts/" + task, project),
    details: async (payload, live) => {
      const d = await api("receipts", { project, task });
      if (!live() || pid !== project) return;
      if (d.rev !== state.rev || d.tasks[0]?.id !== task) {
        await refresh();
        notify(
          t("任务已更新，请重新核对。", "The task changed. Please review."),
        );
        return;
      }
      details(d.tasks[0]);
    },
  });
}
