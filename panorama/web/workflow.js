// D20. Planning stays local until confirmation. Task status always comes from the store.
import { clientFor } from "./recommend.js";
const drafts = new Map();
const fields = () => [
  ["inputs", t("所需输入", "Inputs"), "folder-open", 180],
  ["deliverable", t("交付物", "Deliverable"), "package", 180],
  ["checks", t("检查标准", "Checks"), "list-checks", 220],
  ["handoff", t("接手条件", "Handoff criteria"), "git-branch", 180],
];
const roleIcons = {
  product: "notebook-pen",
  architect: "network",
  designer: "palette",
  frontend: "panels-top-left",
  backend: "server",
  integrator: "cable",
  database: "database",
  qa: "test-tube-diagonal",
  security: "shield-check",
  ops: "rocket",
  "@owner": "user-round-check",
};
const iconFor = (k) =>
  Object.hasOwn(roleIcons, k) ? roleIcons[k] : "briefcase-business";
const num = (i) => String(i + 1).padStart(2, "0");
const act = (id, label, icon = "", cls = "soft", disabled = false) =>
  `<button type="button" class="${cls}" data-wf="${esc(id)}" ${disabled ? "disabled" : ""}>${icon ? ic(icon, 16) : ""}${esc(label)}</button>`;
const opts = (rows, selected) =>
  rows
    .map(
      ([k, v]) =>
        `<option value="${esc(k)}" ${k === selected ? "selected" : ""}>${esc(v)}</option>`,
    )
    .join("");
const clientLabel = (c) => (c === "Owner" ? t("用户确认", "Owner") : c);
const cleanStep = ({
  role_id,
  client,
  title,
  inputs,
  deliverable,
  checks,
  handoff,
}) => ({ role_id, client, title, inputs, deliverable, checks, handoff });
function blueprint(r) {
  const make = (role_id, title, inputs, deliverable, checks, handoff) => ({
    role_id,
    client: role_id === "@owner" ? "Owner" : r.client,
    title,
    inputs,
    deliverable,
    checks,
    handoff,
  });
  const lead = r.roles[0];
  const verify = make(
    "qa",
    t("测试审查", "Test & review"),
    t(
      "候选版本、验收条件和测试数据。",
      "Candidate build, acceptance criteria and test data.",
    ),
    t(
      "测试结果、复现步骤和未解决的问题。",
      "Test results, reproduction steps and unresolved issues.",
    ),
    t(
      "覆盖主流程和至少一个异常场景，列出未测项。",
      "Check the main flow and one failure. List untested cases.",
    ),
    t(
      "记录版本、操作步骤和已知风险，交给用户复核。",
      "Record the version, steps and known risks for the owner.",
    ),
  );
  const approve = make(
    "@owner",
    t("用户验收", "Owner review"),
    t(
      "候选版本、操作说明和检查记录。",
      "Candidate build, usage notes and test results.",
    ),
    t("用户的验收结论与遗留清单。", "Owner decision and open issues."),
    t(
      "按原始需求逐项试用，记录偏差并决定是否通过。",
      "Compare with original requirements. Record gaps and your decision.",
    ),
    t(
      "用户明确确认结果。未通过时记录差异，安排返工任务后重新核对。",
      "Proceed only after explicit owner approval. For gaps, schedule corrections and review again.",
    ),
  );
  const implement = r.roles.find((v) =>
    ["backend", "frontend", "integrator", "database"].includes(v.id),
  ) || { id: "integrator" };
  const build = make(
    implement.id,
    t("编码开发", "Implementation"),
    t(
      "已确认方案、交互说明与获准修改的范围。",
      "Approved design, interaction spec and authorized scope.",
    ),
    t(
      "可运行的改动、变更说明与测试用例。",
      "Working changes, a change summary and test cases.",
    ),
    t(
      "核对核心功能、异常处理与既有功能回归。",
      "Check core behavior, error handling and regressions.",
    ),
    t(
      "提交可复现步骤、检查结果和未解决的问题。",
      "Provide reproduction steps, observed results and remaining issues.",
    ),
  );
  if (r.task) {
    const handoff = r.topic === "handoff";
    const review = r.roles.slice(1).find((x) => x.id !== lead.id);
    const first = make(
      lead.id,
      handoff
        ? t("核对交接现场", "Inspect handoff")
        : t("核对任务范围", "Confirm scope"),
      t(
        "原任务、项目规则、当前持有人和最近检查点。",
        "Source task, project rules, holder and latest checkpoint.",
      ),
      t(
        "任务边界、未决事项和可验证的完成条件。",
        "Scope, open questions and testable completion criteria.",
      ),
      loc(lead.duty),
      t(
        "记录阻塞和下一步，等待用户核对授权。",
        "Record blockers and next steps. Wait for owner authorization.",
      ),
    );
    const second = make(
      handoff && review ? review.id : lead.id,
      handoff
        ? t("复核交接结果", "Verify handoff")
        : t("执行与验证", "Implement & verify"),
      t(
        "已核对的范围、检查点和经授权的工作目录。",
        "Reviewed scope, checkpoint and authorized workspace.",
      ),
      handoff
        ? t(
            "新工具的只读简报与前后进度对照。",
            "A read-only brief from the new tool and a comparison of progress.",
          )
        : ["backend", "frontend", "database", "integration"].includes(r.topic)
          ? build.deliverable
          : loc(lead.duty),
      review ? loc(review.duty) : loc(r.skill.fallback),
      build.handoff,
    );
    return {
      flow: null,
      name: r.task + " · " + t("任务工作流", "Task workflow"),
      source: r.task,
      steps: [first, second, approve],
    };
  }
  return {
    flow: null,
    name: t("从需求到发布准备", "From idea to release readiness"),
    source: null,
    steps: [
      make(
        "product",
        t("需求分析", "Requirements"),
        t(
          "用户想法、目标用户与项目约束。",
          "User ideas, target audience and constraints.",
        ),
        t(
          "首版范围、用户故事与验收清单。",
          "First release scope, user stories and acceptance checklist.",
        ),
        t(
          "每个核心需求都有可观察的结果，明确暂不做的内容。",
          "Define an observable outcome for each requirement and list exclusions.",
        ),
        t(
          "用户确认范围，未决问题有记录。",
          "The owner agrees on scope and open questions are recorded.",
        ),
      ),
      make(
        "architect",
        t("架构设计", "Architecture"),
        t(
          "确认的需求、技术栈与部署条件。",
          "Approved requirements, stack evidence and deployment constraints.",
        ),
        t(
          "架构文档、模块分工与数据流图。",
          "Architecture notes, module responsibilities and a data flow diagram.",
        ),
        t(
          "检查接口、存储、失败路径和数据边界。",
          "Review interfaces, storage, failure paths and data boundaries.",
        ),
        t(
          "明确模块接口与开发顺序，保留关键决策。",
          "Agree on interfaces, dependencies and key decisions.",
        ),
      ),
      make(
        "designer",
        t("界面设计", "Interface design"),
        t(
          "用户故事、主要操作路径和设备范围。",
          "User stories, main journeys and supported devices.",
        ),
        t("关键页面预览和交互说明。", "Screen previews and interaction notes."),
        t(
          "覆盖正常、加载、空白和失败状态，核对小屏展示。",
          "Check normal, loading, empty and error states on small screens.",
        ),
        t(
          "用户确认关键界面和交互方案。",
          "The owner confirms key screens and interactions.",
        ),
      ),
      build,
      verify,
      approve,
      make(
        "ops",
        t("发布准备", "Release readiness"),
        t(
          "已验收版本、发布目标和环境要求。",
          "Accepted version, release target and environment requirements.",
        ),
        t(
          "版本说明、发布清单与回退步骤。",
          "Release notes, launch checklist and rollback plan.",
        ),
        t(
          "核对制品、配置引用、备份与回退方案。",
          "Check artifacts, configuration references, backups and rollback.",
        ),
        t(
          "告知用户发布条件和风险，等待单独的发布授权。",
          "Present readiness and risks. Wait for separate release approval.",
        ),
      ),
    ],
  };
}

export async function mount(host, project) {
  const route = location.hash;
  const live = () =>
    host.isConnected &&
    pid === project &&
    route === location.hash &&
    page === "workflow";
  const find = (s) => host.querySelector(s);
  if (!document.getElementById("wfStyle")) {
    const style = document.createElement("link");
    style.rel = "stylesheet";
    style.href = "/workflow.css";
    style.id = "wfStyle";
    document.head.append(style);
  }
  const saved = state.workflow,
    revision = state.rev;
  const complete = saved?.status === "complete";
  const requested = route.split("/")[2] || null;
  const directory = await api("capabilities", { project });
  if (!live()) return;
  const roles = new Map(
    directory.items
      .filter((v) => v.kind === "role")
      .map((v) => [v.id, loc(v.name)]),
  );
  roles.set("@owner", t("项目负责人", "Project owner"));
  const client = clientFor(project, requested, directory.aliases);
  const prior = drafts.get(project);
  let draft = prior?.value || null;
  let editing = !!draft,
    waiting = false;
  let preview = null;
  let index =
    prior?.index ?? Math.min(saved?.index || 0, (saved?.steps.length || 1) - 1);
  const stale = () => !!draft && drafts.get(project)?.rev !== revision;
  const active = () => draft || saved || preview;
  const locked = () => (draft && !draft.flow ? 0 : saved?.locked || 0);
  const roleName = (s) =>
    s.role_name ? loc(s.role_name) : roles.get(s.role_id) || s.role_id;
  const roleLabel = (s) => roleName(s) + " · " + clientLabel(s.client);
  const remember = () =>
    drafts.set(project, {
      value: draft,
      index,
      rev: drafts.get(project)?.rev ?? revision,
    });
  const start = async () => {
    const out = await api("team", {
      project,
      task: requested,
      client,
      refresh: false,
    });
    if (!live()) return;
    if (out.rev !== revision) throw Error("STALE");
    preview = blueprint(out);
  };
  if (!saved && !draft) await start();
  if (!live()) return;
  const snapshot = () => ({
    flow: saved.id,
    name: saved.name,
    source: saved.source,
    steps: saved.steps.map(cleanStep),
  });
  const shadow = (i) => (draft && i >= locked() ? null : saved?.steps[i]);
  const currentIndex = () => (draft && !draft.flow ? 0 : saved?.index || 0);
  const currentTask = (i) => getTask(shadow(i)?.task);
  const stateName = (s, i) => {
    if (s?.manual) return t("手动完成", "Manual");
    if (s?.status === "accepted") return t("已验收", "Accepted");
    if (i === currentIndex() && saved?.pause) return t("已暂停", "Paused");
    if (s?.grant_to) return t("待认领", "Granted");
    if (s?.task)
      return {
        queued: t("排队中", "Queued"),
        running: t("执行中", "Running"),
        interrupted: t("待接手", "On hold"),
        review: t("待验收", "Review"),
      }[s.status];
    if (!saved || (draft && !draft.flow)) return t("待确认", "Draft");
    return i === currentIndex() ? t("待排队", "Ready") : t("未开始", "Pending");
  };
  function rail(f) {
    return `<section class="wfRail"><div class="wfRow"><h2>${t("流程步骤", "Stages")}</h2><small>${f.steps.length} / 12</small></div>
   <div class="wfSteps">${f.steps
     .map((s, i) => {
       const actual = shadow(i),
         done = actual?.status === "accepted";
       return `<button class="wfStep ${done ? "done" : ""}" type="button" data-wf="pick:${i}" aria-pressed="${index === i}"><span class="wfMark">${done ? ic("check", 17) : num(i)}</span><span class="wfStepText"><b>${esc(s.title || t("未命名", "Untitled"))}</b><small>${esc(roleName(s))}${actual?.task ? " · " + esc(actual.task) : ""}</small></span>${i === currentIndex() && saved && !(draft && !draft.flow) ? `<span class="wfNow">${t("当前", "Now")}</span>` : done ? ic("circle-check", 15) : ic("chevron-right", 15)}</button>`;
     })
     .join("")}</div>
   ${editing ? act("add", t("添加步骤", "Add stage"), "plus", "soft", f.steps.length >= 12 || stale()) : ""}</section>`;
  }
  function fieldsView(s) {
    return `<div class="wfGrid">${fields()
      .map(
        ([key, label, icon]) =>
          `<div class="wfField">${ic(icon, 17)}<b>${label}</b><p>${esc(s[key])}</p></div>`,
      )
      .join("")}</div>`;
  }
  function editor(s) {
    const human = s.role_id === "@owner";
    return `<div class="wfEdit">
    <label>${t("步骤名称", "Stage title")}<input data-wfk="title" maxlength="72" value="${esc(s.title)}"></label>
    <div class="wfGrid"><label>${t("负责岗位", "Responsible role")}<select data-wfk="role_id">${opts([...roles], s.role_id)}</select></label>
    <label>${t("建议工具", "Preferred tool")}<select data-wfk="client" ${human ? "disabled" : ""}>${opts(
      (human ? ["Owner"] : directory.clients).map((c) => [c, clientLabel(c)]),
      s.client,
    )}</select></label>
    ${fields()
      .map(
        ([key, label, , limit]) =>
          `<label>${label}<textarea rows="3" maxlength="${limit}" data-wfk="${key}">${esc(s[key])}</textarea></label>`,
      )
      .join("")}</div>
    <div class="wfButtons">${act("up", t("上移", "Move up"), "arrow-up", "quiet", index <= locked())}${act("down", t("下移", "Down"), "arrow-down", "quiet", index === draft.steps.length - 1)}${act("remove", t("移除步骤", "Remove stage"), "trash-2", "quiet", draft.steps.length === 1)}</div>
    <small>${t("只填写协作所需信息。不要填写网址、密钥或私有路径。", "Keep entries brief. Omit URLs, credentials and private paths.")}</small></div>`;
  }

  function controls(f, s) {
    if (editing)
      return `<div class="wfNotice">${t("已关联的步骤不可修改。未保存的调整仅在当前标签页临时保留。", "Linked stages are locked. Unsaved edits stay in this tab until reload.")}</div>`;
    if (!saved)
      return `<div class="wfNotice">${t("这是可调整的预览。确认后可逐步关联待办或加入队列。不会自动启动 Agent。", "Review and confirm before linking tasks or queuing one stage at a time. No agent starts automatically.")}</div>`;
    const q = currentTask(index),
      isCurrent = index === f.index;
    const taskButton = q
      ? btn(
          "task:" + q.id,
          esc(q.id) + " · " + t("查看任务", "View task"),
          "list-checks",
          "soft",
        )
      : "";
    const next = () =>
      act("pick:" + f.index, t("回到当前步骤", "Current stage"), "arrow-right");
    const stepNote = q
      ? `<div class="wfTask"><b>${esc(q.title)}</b>${getPoint(q) ? `<p>${t("最近检查", "Latest check")} · ${esc(getPoint(q).checks)}</p>` : ""}</div>`
      : "";
    let message = "",
      buttons = [];
    if (!isCurrent) {
      message = q
        ? s.manual
          ? t(
              "此步骤由用户手动完成，未据此认定 Agent 执行。",
              "Completed manually. No agent run is implied.",
            )
          : t("用户已验收该版本。", "The owner accepted this work.")
        : t(
            "当前步骤完成后才能继续排队。",
            "Finish the current stage before queueing the next.",
          );
      if (!complete) buttons.push(next());
    } else if (f.pause) {
      message = t("已暂停 · ", "Paused · ") + f.pause;
      buttons.push(
        act("resume", t("恢复流程", "Resume workflow"), "play", "primary"),
      );
    } else if (!q) {
      message = t(
        "只关联当前一步。如果已有对应待办，可以直接关联，避免重复排队。",
        "Link this stage only. Reuse an existing queued task to avoid duplicates.",
      );
      buttons.push(
        act(
          "bind",
          t("关联或加入队列", "Link or queue"),
          "list-todo",
          "primary",
        ),
      );
    } else if (q.grant_to) {
      message = t(
        "已授权会话，等待执行者认领。暂停前请先撤回授权。",
        "A session has a grant. Revoke it before pausing.",
      );
      buttons.push(
        btn(
          "task.revoke:" + q.id,
          t("撤回授权", "Revoke grant"),
          "undo-2",
          "quiet",
        ),
      );
    } else if (q.status === "queued") {
      message =
        s.role_id === "@owner"
          ? t(
              "请由项目负责人核对结果并手动完成。",
              "The owner checks the result and records completion.",
            )
          : t(
              "在任务详情中授权实际会话。排队不会启动工具。",
              "Grant an actual session from task details. Queuing does not start a tool.",
            );
      if (s.role_id !== "@owner")
        buttons.push(
          act("guide", t("开工提示词", "Start prompt"), "copy", "soft"),
        );
      buttons.push(act("detach", t("解除关联", "Unlink"), "link-2", "quiet"));
    } else if (q.status === "running") {
      message = t(
        "换工具前请让原会话停止修改并提交检查点。",
        "Stop edits and checkpoint in the original client before switching.",
      );
      buttons.push(
        btn(
          "wrapup:" + q.id,
          t("原工具交接", "Hand off"),
          "git-branch",
          "primary",
        ),
        btn("task.hold:" + q.id, t("暂停任务", "Hold task"), "pause", "soft"),
      );
    } else if (q.status === "interrupted") {
      message = t(
        "先核对检查点和工作目录，再授权新会话接手。",
        "Check the handoff and workspace before granting a new session.",
      );
      buttons.push(
        btn(
          "go:handoff/" + q.id,
          t("换工具接手", "Take over"),
          "git-branch",
          "primary",
        ),
      );
    } else if (q.status === "review") {
      message = t(
        "用户核对候选版本后可验收，或说明原因并退回修改。",
        "Review the candidate and either accept it or return it with a reason.",
      );
      buttons.push(
        btn(
          "task.accept:" + q.id,
          t("验收此版本", "Accept candidate"),
          "check",
          "primary",
        ),
        btn("task.return:" + q.id, t("退回修改", "Return"), "undo-2", "soft"),
      );
    }
    if (isCurrent && !f.pause && q?.status !== "running" && !q?.grant_to)
      buttons.push(act("pause", t("暂停流程", "Pause"), "pause", "quiet"));
    if (isCurrent && q?.status === "queued" && !f.pause && !q.grant_to)
      buttons.unshift(
        btn(
          "task.finish:" + q.id,
          t("手动完成", "Finish manually"),
          "check",
          "soft",
        ),
      );
    return `${stepNote}<div class="wfNotice">${esc(message)}</div><div class="wfButtons">${taskButton}${buttons.join("")}</div>`;
  }
  function render() {
    if (!live()) return;
    const f = active(),
      s = f.steps[index],
      actual = shadow(index);
    const fresh = !saved || (draft && !draft.flow),
      editable = editing && index >= locked() && !stale();
    const buttons = [];
    if (editing)
      buttons.push(act("cancel", t("放弃调整", "Discard"), "undo-2", "quiet"));
    if (!editing && complete)
      buttons.push(
        act("new", t("新一轮工作流", "New workflow"), "plus", "primary"),
      );
    else if (!editing && !saved?.pause)
      buttons.push(
        act("edit", t("调整步骤", "Edit stages"), "square-pen", "soft"),
      );
    if (editing || fresh)
      buttons.push(
        act(
          "save",
          editing
            ? t("保存调整", "Save changes")
            : t("确认流程", "Confirm workflow"),
          "check",
          "primary",
          stale(),
        ),
      );
    const assigned = currentTask(index),
      worker = assigned && state.runs.find((v) => v.id === assigned.run);
    const nowStep = f.steps[currentIndex()];
    host.innerHTML = `<div id="wf">
   ${heading(t("开发工作流", "Development workflow"), esc(state.project.name) + " · " + t("先确认分工，再逐步排队、交接与验收。", "Review responsibilities, then queue, hand off and accept one stage at a time."), actions(...buttons))}
   <div class="wfHero">
   <div class="wfRow"><div class="wfHeroText"><div class="wfKicker">${ic("workflow", 17)}${editing ? t("编辑中", "Editing") : fresh ? t("流程预览", "Preview") : f.pause ? t("已暂停", "Paused") : complete ? t("全部完成", "Complete") : t("当前步骤", "Current stage")}</div>
    ${editing ? `<input id="wfName" maxlength="80" aria-label="${t("流程名称", "Workflow name")}" value="${esc(f.name)}">` : `<h2>${esc(f.name)}</h2>`}
    <p>${fresh ? t("确认仅保存流程，后续步骤由你决定何时开始。", "Confirming saves the plan. You decide when to start each stage.") : nowStep ? `${num(currentIndex())} · ${esc(nowStep.title)} · ${esc(stateName(shadow(currentIndex()), currentIndex()))}` : t("所有步骤已完成，仍需单独确认发布。", "All stages completed. A release still needs separate approval.")}</p>
    </div><div class="wfProgress"><strong>${currentIndex()}</strong> / ${f.steps.length}<small>${t("已完成", "Completed")}</small></div></div>
    <div class="wfMeter">${f.steps.map((_, i) => `<span class="${i < currentIndex() ? "done" : i === currentIndex() ? "now" : ""}"></span>`).join("")}</div>
   </div>
   ${stale() ? `<div class="wfNotice">${t("项目版本已变化。请先保留需要的文字，放弃旧草稿后重新核对。", "Project changed. Preserve your notes and discard this draft before editing again.")}</div>` : ""}
   ${!saved && !editing ? `<div class="wfSource"><label>${t("参考范围", "Plan for")} <select id="wfSource">${opts([["", t("项目整体 · 完整流程", "Whole project · Full workflow")], ...state.tasks.map((v) => [v.id, v.id + " · " + v.title])], requested || "")}</select></label>${btn("go:capabilities/team" + (requested ? "/" + requested : ""), t("查看团队建议", "Team suggestions"), "users-round", "quiet")}</div>` : f.source ? `<small>${t("参考任务", "Source task")} · ${esc(f.source)} · ${t("仅作为编排参考，关联任务时另行确认。", "For planning only. Task linking is separate.")}</small>` : ""}
   <div class="wfLayout">${rail(f)}
    <section class="wfPanel"><div class="wfRow"><div class="wfKicker">${t("步骤", "Stage")} ${num(index)} / ${f.steps.length}</div><span class="wfStatus">${esc(stateName(actual, index))}</span></div>
    ${
      editable
        ? editor(s)
        : `<h2>${esc(s.title)}</h2>
    <div class="wfAssignment">${ic(iconFor(s.role_id), 18)}${esc(roleLabel(s))}${worker ? `<small>${t("实际执行", "Worker")} · ${esc(actor(worker.session))}</small>` : ""}</div>
    ${fieldsView(s)}`
    }
    ${controls(f, s)}</section></div>
    <div class="wfError" role="alert"></div><dialog id="wfDialog"></dialog>
   </div>`;
  }
  function popup(title, body, button) {
    const d = find("#wfDialog");
    d.innerHTML = `<div class="wfRow"><h2>${esc(title)}</h2>${act("close", t("关闭", "Close"), "x", "quiet")}</div>${body}<div class="wfError" role="alert"></div><footer>${button}</footer>`;
    d.showModal();
  }
  function failure(e) {
    const node = find("#wfDialog[open] .wfError") || find(".wfError");
    node.innerHTML =
      esc(msg(e)) +
      (e.message === "STALE" ? act("reload", t("刷新核对", "Refresh")) : "");
    node.scrollIntoView({ block: "nearest" });
  }
  async function commit(op, payload) {
    waiting = true;
    try {
      const command = {
        op: "flow." + op,
        request: uid(),
        expected_rev: revision,
        data: payload,
      };
      await api("command", { project, command });
      if (!live()) return;
      drafts.delete(project);
      find("#wfDialog").close();
      notify(
        op === "save"
          ? t("已保存，未自动排队", "Saved. No tasks queued.")
          : t("工作流已更新", "Workflow updated"),
      );
      await refresh();
    } finally {
      waiting = false;
    }
  }
  host.oninput = (e) => {
    if (!live() || !editing || stale()) return;
    if (e.target.id === "wfName") draft.name = e.target.value;
    const key = e.target.dataset.wfk;
    if (key && index >= locked()) {
      draft.steps[index][key] = e.target.value;
      if (key === "title")
        find('.wfStep[aria-pressed="true"] b').textContent = e.target.value;
    }
    remember();
  };
  host.onchange = (e) => {
    if (!live() || waiting) return;
    if (e.target.id === "wfSource") {
      go("workflow" + (e.target.value ? "/" + e.target.value : ""), project);
      return;
    }
    if (!editing || stale() || index < locked()) return;
    const key = e.target.dataset.wfk;
    if (key === "role_id" || key === "client") {
      const s = draft.steps[index];
      s[key] = e.target.value;
      if (s.role_id === "@owner") s.client = "Owner";
      else if (s.client === "Owner") s.client = client;
      remember();
      render();
    }
  };

  host.onclick = async (e) => {
    const b = e.target.closest("[data-wf]");
    if (!b || !live() || waiting || b.disabled) return;
    const [action, arg] = b.dataset.wf.split(":");
    try {
      if (action === "close") return find("#wfDialog").close();
      if (action === "reload") return await refresh();
      if (action === "pick") {
        index = Number(arg);
        if (editing) remember();
        render();
        if (matchMedia("(max-width: 780px)").matches)
          find(".wfPanel").scrollIntoView({ block: "nearest" });
        return;
      }
      if (action === "edit" || action === "new") {
        if (action === "new") {
          await start();
          if (!live()) return;
          index = 0;
        }
        draft =
          action === "edit" && saved ? snapshot() : structuredClone(preview);
        editing = true;
        remember();
        render();
        return;
      }
      if (action === "cancel") {
        drafts.delete(project);
        draft = null;
        editing = false;
        return await refresh();
      }
      if (stale()) return;
      if (action === "add" && draft && draft.steps.length < 12) {
        index = draft.steps.length;
        draft.steps.push({
          title: t("新步骤", "New stage"),
          client,
          role_id: "qa",
          inputs: "",
          deliverable: "",
          checks: "",
          handoff: "",
        });
        remember();
        render();
        find('[data-wfk="title"]').focus();
        return;
      }
      if (
        ["up", "down", "remove"].includes(action) &&
        draft &&
        index >= locked()
      ) {
        const items = draft.steps;
        if (action === "remove") {
          if (items.length < 2) return;
          items.splice(index, 1);
          index = Math.min(index, items.length - 1);
        } else {
          const dest = index + (action === "up" ? -1 : 1);
          if (dest < locked() || dest >= items.length) return;
          [items[index], items[dest]] = [items[dest], items[index]];
          index = dest;
        }
        remember();
        render();
        return;
      }
      if (action === "save") {
        const plan = active();
        if (!plan.name.trim()) {
          find("#wfName").focus();
          throw Error("FLOW_REQUIRED");
        }
        for (const [i, s] of plan.steps.entries()) {
          const missing = ["title", ...fields().map(([k]) => k)].find(
            (k) => !s[k].trim(),
          );
          if (missing) {
            index = i;
            remember();
            render();
            find('[data-wfk="' + missing + '"]').focus();
            throw Error("FLOW_REQUIRED");
          }
        }
        return popup(
          t("确认工作流", "Confirm workflow"),
          `<p>${esc(plan.name)}</p><ol>${plan.steps.map((s) => `<li>${esc(s.title)} · ${esc(roleLabel(s))}</li>`).join("")}</ol><p>${t("仅保存流程。不会创建任务、授予权限或启动工具。", "Saves the plan only. No tasks, grants or tool launches.")}</p>`,
          act(
            "confirmSave",
            t("保存流程", "Save workflow"),
            "check",
            "primary",
          ),
        );
      }
      if (action === "confirmSave") return await commit("save", active());
      const flow = saved.id,
        q = currentTask(index);
      if (action === "guide") return await openGuide("start", q.id);
      if (action === "bind") {
        const available = state.tasks.filter(
          (x) => x.status === "queued" && !x.grant_to && !x.workflow_step,
        );
        const s = saved.steps[index];
        return popup(
          t("安排当前步骤", "Schedule this stage"),
          `<p>${num(index)} · ${esc(s.title)} · ${esc(roleLabel(s))}</p>${fieldsView(s)}<label>${t("任务队列", "Task queue")}<select id="wfExisting">${opts([["", t("新建一条排队任务", "Create a queued task")], ...available.map((x) => [x.id, x.id + " · " + x.title])], "")}</select></label><p>${t("关联后锁定本步要求，已有任务的标题保持不变。需要单独授权实际执行会话。", "Linking locks this stage. Existing titles stay intact. Agent work needs a separate grant.")}</p>`,
          act("confirmBind", t("确认安排", "Confirm"), "check", "primary"),
        );
      }
      if (action === "confirmBind")
        return await commit("bind", {
          flow,
          index: saved.index,
          existing: find("#wfExisting").value || null,
        });
      if (action === "detach")
        return popup(
          t("解除关联", "Unlink task"),
          `<p>${esc(q.id)} · ${esc(q.title)}</p><p>${t("原任务保留在队列中。之后可重新选择当前步骤的任务。", "The task stays in the queue. You can link a different task later.")}</p>`,
          act("confirmDetach", t("确认解除", "Unlink"), "link-2", "primary"),
        );
      if (action === "confirmDetach")
        return await commit("detach", { flow, task: q.id });
      if (action === "pause")
        return popup(
          t("暂停流程", "Pause workflow"),
          `<label>${t("暂停原因及恢复条件", "Reason and conditions for resuming")}<textarea maxlength="240" id="wfNote" rows="3"></textarea></label>`,
          act("confirmPause", t("确认暂停", "Pause"), "pause", "primary"),
        );
      if (action === "confirmPause")
        return await commit("pause", { flow, note: find("#wfNote").value });
      if (action === "resume") return await commit("resume", { flow });
    } catch (err) {
      if (live()) failure(err);
    }
  };
  render();
}
