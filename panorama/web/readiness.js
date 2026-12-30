// Owner dashboard only. The target client still has to prove its own identity.
export function initStyle() {
  if ($("#rdStyle")) return;
  const s = document.createElement("link");
  s.id = "rdStyle";
  s.rel = "stylesheet";
  s.href = "/readiness.css";
  document.head.append(s);
}
export function request(project, task, client, session) {
  return api("readiness", {
    project,
    task: task || null,
    client,
    session: session || null,
  });
}
export function options(report) {
  const sessions = state.sessions.filter(
    (s) => !s.archived && report.aliases[s.platform.trim().toLowerCase()] === report.client,
  );
  const label = sessions.length
    ? t("选择已登记的会话", "Select a registered session")
    : t("暂无会话，先只读了解", "No session · read only");
  return (
    `<option value="">${label}</option>` +
    sessions
      .map(
        (s) =>
          `<option value="${esc(s.id)}">${esc(s.agent)} · ${esc(s.id)}</option>`,
      )
      .join("")
  );
}
const rows = () => [
  ["project", t("项目身份", "Project")],
  ["identity", t("接手会话", "Session")],
  ["rules", t("项目规则", "Rules")],
  ["access", t("任务授权", "Access")],
  ["workspace", t("工作目录", "Workspace")],
  ["checkpoint", t("交接检查点", "Checkpoint")],
  ["receipts", t("执行记账", "Receipts")],
];
function messages(d) {
  const r = d.checks.receipts,
    count = r.count;
  const files = Object.entries(d.checks.rules.files);
  const issues = files
    .filter(([, s]) => s !== "ready")
    .map(([k]) => k)
    .join(" · ");
  return {
    bound: t("已核对项目入口和 Git 根目录", "Local entry and Git root match"),
    unbound: t("尚未关联本机工作目录", "No local workspace linked"),
    root_invalid: t(
      "工作目录不可用或与登记不符",
      "Workspace unavailable or mismatched",
    ),
    no_git: t(
      "本机目录已启用，未绑定 Git",
      "Local folder enabled without a Git binding",
    ),
    no_head: t("Git 尚无可用的提交基线", "No initial Git commit"),
    entry_mismatch: t(
      "本机入口有变化，暂停使用该脚本",
      "Local entry changed. Do not run it.",
    ),
    entry_missing: t(
      "已绑定 Git，缺少本机入口",
      "Git bound. Local entry missing.",
    ),
    select_session: t("未指定会话，仅检查平台", "No session selected"),
    wrong_client: t("该会话登记的平台不匹配", "Registered platform mismatch"),
    selected: t(
      "已选登记会话，请在目标工具核实身份",
      "Selected record. Verify in the client.",
    ),
    files_present: files.map(([k]) => k).join(" · "),
    check_files: t("待核对 ", "Check ") + issues,
    select_task: t("选择具体任务后检查", "Select a task to check"),
    first_claim: t(
      "首次排队，无需交接检查点",
      "First claim. No checkpoint required.",
    ),
    closed: t("任务已完成，无需接手", "Task already complete"),
    wait_checkpoint: t(
      "执行中，尚无本轮检查点",
      "Active run without a checkpoint",
    ),
    missing_checkpoint: t("未找到本轮检查点", "No checkpoint for this run"),
    bad_checkpoint: t(
      "检查点与任务、执行或基线不符",
      "Checkpoint does not match this run",
    ),
    checkpoint:
      t("与本次执行对应", "Matches this run") + " · " + d.checks.checkpoint.id,
    no_scope: t("等待指定授权范围", "Scope not set"),
    unknown: t("无法核对文件，需人工检查", "Unable to check files"),
    occupied: t("其他任务已占用重叠范围", "Scope reserved by another task"),
    matched: t("范围内文件与基线一致", "Scoped files match the baseline"),
    editing: t("执行尚未结束，改动待交接", "Work in progress. Await handoff."),
    no_baseline: t("缺少可比较的基线", "No baseline to compare"),
    drift: t("工作区或 Git 版本有变化", "Workspace or Git revision changed"),
    paused: t("工作流已暂停", "Workflow paused"),
    owner_only: t("本步由项目负责人确认", "Owner review only"),
    active: t("原会话仍持有任务", "A session still holds the task"),
    review: t("候选版本正在等待用户验收", "Awaiting owner review"),
    grant_required: t("尚未授权执行", "No grant yet"),
    check_grantee: t(
      "已授权，请核对指定会话",
      "Grant exists. Check the session.",
    ),
    other_session: t(
      "授权属于另一个会话",
      "A different session holds the grant",
    ),
    grant_only: t(
      "授权匹配，接手条件未满足",
      "Grant matches. Other checks failed.",
    ),
    claim_failed: t(
      "当前无法认领，需重新检查",
      "Claim checks failed. Recheck.",
    ),
    grant_match: t(
      "所选会话符合认领条件",
      "Selected session meets claim conditions",
    ),
    pending: t("有 " + count + " 条进行中记录", "In progress · " + count),
    gaps: t(
      "有 " + count + " 条记录需要补核",
      "Open receipt issues · " + count,
    ),
    no_history: t("暂无历史摘要", "No prior summaries"),
    no_gaps: t("未发现记账缺口", "No outstanding gaps") + " · r" + r.last,
  };
}
function next(d) {
  const code = d.next;
  switch (code) {
    case "unbound":
    case "root_invalid":
    case "entry_mismatch":
    case "entry_missing":
    case "no_git":
    case "no_head":
      return [
        t(
          "先核对项目目录、本机入口与 Git 状态。",
          "Verify the folder, local entry and Git status.",
        ),
        "go:doctor",
        t("接入健康", "Client health"),
      ];
    case "paused":
    case "owner_only":
      return [
        t(
          "请项目负责人在工作流中处理当前步骤。",
          "Ask the owner to review this stage.",
        ),
        "go:workflow",
        t("查看工作流", "Workflow"),
      ];
    case "active":
      return [
        t(
          "原会话停止修改并提交检查点后，再安排接手。",
          "Wait for the holder to stop editing and hand off.",
        ),
        "wrapup:" + d.task,
        t("原工具交接", "Hand off"),
      ];
    case "closed":
    case "select_task":
      return [
        t(
          "先了解项目，选择一条待接手任务。",
          "Choose a task to check its handoff.",
        ),
        "#hoTask",
        t("选择任务", "Choose task"),
      ];
    case "select_session":
    case "wrong_client":
    case "check_grantee":
      if (d.task && $("#rdSession")?.disabled)
        return [
          t(
            "此工具尚无登记会话。先用只读提示词了解项目，开发前再登记。",
            "No session for this client. Read the project first and register before development.",
          ),
          "#hoCopy",
          t("查看提示词", "See prompt"),
        ];
      return d.task
        ? [
            t(
              "请选择目标工具中登记的具体会话。尚未登记时可先复制只读提示词。",
              "Pick a session for this client or copy the read-only prompt first.",
            ),
            "#rdSession",
            t("核对会话", "Check session"),
          ]
        : [
            t(
              "当前检查项目级条件，选择任务后可核对授权和文件。",
              "Select a task to check its grant and files.",
            ),
            "#hoTask",
            t("选择任务", "Choose task"),
          ];
    case "other_session":
      return [
        t(
          "请切回已授权的会话，或由用户重新分配。",
          "Select the assigned session or ask the owner to reassign.",
        ),
        "task:" + d.task,
        t("查看授权", "View grant"),
      ];
    case "grant_required":
      return [
        t(
          "用户核对范围后，可在任务中授权目标会话。",
          "The owner can review the scope and grant the selected session.",
        ),
        "task:" + d.task,
        t("任务详情", "View task"),
      ];
    case "pending":
    case "gaps":
      return [
        t(
          "请核对执行记录，区分进行中和缺少总结的轮次。",
          "Check work in progress and missing summaries.",
        ),
        d.task ? "receipts:" + d.task : "go:receipts",
        t("执行回执", "Receipts"),
      ];
    case "check_files":
      return [
        t(
          "核对项目规则和 Skill，确认目标工具实际读取。",
          "Check the project rules and Skill in the target tool.",
        ),
        "go:doctor",
        t("接入健康", "Client health"),
      ];
    case "review":
      return [
        t(
          "请用户先验收或退回当前版本。",
          "Ask the owner to accept or return the candidate.",
        ),
        "task:" + d.task,
        t("任务详情", "View task"),
      ];
    case "check_brief":
      return [
        t(
          "让目标会话核对简报。获得明确授权并成功认领后才能修改。",
          "Verify the brief in the target session. Edit only after approval and a successful claim.",
        ),
        "#hoCopy",
        t("查看提示词", "See prompt"),
      ];
    case "occupied":
      return [
        t(
          "请先协调重叠的工作范围，等待原任务释放。",
          "Resolve the overlapping scope before claiming.",
        ),
        "go:team",
        t("团队与授权", "Team & access"),
      ];
    default:
      return [
        t(
          "请先核对任务、工作区变化和最近的检查点。",
          "Review the task, workspace changes and checkpoint.",
        ),
        "task:" + d.task,
        t("检查任务", "Inspect task"),
      ];
  }
}
export function render(container, d, method) {
  const msg = messages(d);
  const [advice, action, label] = next(d);
  const status = {
    ok: t("符合", "Pass"),
    warn: t("待核对", "Check"),
    stop: t("阻塞", "Blocked"),
    na: t("无需检查", "N/A"),
  };
  const title = {
    ready: t("可核对认领", "Verify in client"),
    review: t("需要核对", "Review needed"),
    blocked: t("暂缓接手", "Hold handoff"),
  };
  const glyph = {
    ok: "circle-check",
    warn: "circle-alert",
    stop: "triangle-alert",
    na: "circle",
  };
  const lines = rows()
    .map(([k, name]) => {
      const v = d.checks[k];
      return `<div class="rdRow rd-${v.status}" data-check="${k}" data-level="${v.status}"><div class="rdKey">${ic(glyph[v.status], 16)}<b>${name}</b></div><span>${esc(msg[v.code])}</span><small>${status[v.status]}</small></div>`;
    })
    .join("");
  const actionButton = action.startsWith("#")
    ? `<button type="button" class="quiet" id="rdFocus">${label}${ic("arrow-right", 14)}</button>`
    : btn(action, label, "arrow-right", "quiet");
  container.innerHTML = `<section class="rdBoard rd-${d.outcome}" data-outcome="${d.outcome}">
 <div class="rdHeading"><h2>${ic("shield-check", 19)}${t("接手体检", "Handoff checks")}</h2><strong>${title[d.outcome]}</strong></div>
 <div class="rdNext"><span>${esc(advice)}</span>${actionButton}</div>
 <div class="rdChecks">${lines}</div>
 <footer>${ic("eye", 15)}<span>${esc(d.client)} · ${method === "mcp" ? t("仅使用已配置的 MCP 权限。", "Use existing MCP permissions only.") : t("本机只读核对。", "Local, read-only check.")}${t("规则文件存在不代表已执行，体检不授予权限。", " File presence does not prove use. Checks never grant access.")}</span></footer>
 </section>`;
  const focus = container.querySelector("#rdFocus");
  if (focus)
    focus.onclick = () => {
      const target = $(action);
      if (action === "#hoCopy") $("#hoDetails").open = true;
      target?.scrollIntoView({ block: "center" });
      target?.focus();
    };
}
