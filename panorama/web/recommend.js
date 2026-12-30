// Local, per-project target preferences. Changing the client never edits project state.
const targets = new Map();
const topics = () => ({
  handoff: t("跨工具交接", "Tool handoff"),
  debug: t("故障排查", "Debugging"),
  release: t("发布上线", "Release"),
  test: t("验收测试", "Acceptance testing"),
  discovery: t("需求澄清", "Discovery"),
  architecture: t("架构规划", "Architecture"),
  database: t("数据库", "Database"),
  design: t("界面设计", "UI design"),
  frontend: t("前端开发", "Frontend"),
  backend: t("后端开发", "Backend"),
  integration: t("工具集成", "Integration"),
  security: t("权限与安全", "Access & security"),
  general: t("范围与验收", "Scope and acceptance"),
});
const reasons = () => ({
  hold: t("任务暂停待接手", "Awaiting handoff"),
  title: t("任务标题", "Task title"),
  criterion: t("原始验收条件", "Original criterion"),
  review: t("任务待验收", "Pending review"),
  plan: t("已确认方案", "Approved plan"),
  stack: t("技术栈", "Tech stack"),
  default: t("通用建议", "General guidance"),
});
const statuses = () => ({
  unknown: t("待确认", "Unconfirmed"),
  file: t("发现项目文件", "Project file found"),
  installed: t("已登记安装", "Reported installed"),
  reported: t("曾报告使用", "Use reported"),
  verified: t("曾验证使用", "Past use verified"),
  removed: t("已登记移除", "Reported removed"),
  failed: t("最近复核未通过", "Last review failed"),
});
const stackKinds = () => ({
  none: t("暂无技术栈记录", "No stack evidence"),
  cache: t("架构缓存", "Architecture cache"),
  current: t("本次识别", "Current scan"),
  version: t("版本快照", "Version snapshot"),
});

export function clientFor(project, task, aliases) {
  const q = state.tasks.find((v) => v.id === task);
  const session =
    q?.grant_to || state.runs.find((r) => r.id === q?.run)?.session;
  const platform = state.sessions.find((s) => s.id === session)?.platform;
  const key = platform?.trim().toLowerCase();
  const inferred = !key
    ? "Codex"
    : Object.hasOwn(aliases, key)
      ? aliases[key]
      : "Other";
  return targets.get(project) || inferred;
}
export function clientLabel(r) {
  return r.client + " · " + statuses()[r.skill.status];
}
export function remember(project, client) {
  targets.set(project, client);
}

function roleStack(id, stack) {
  const layers = stack.layers,
    lang = stack.languages;
  const matching = {
    frontend: [
      "Vue",
      "Svelte",
      "HTML",
      "CSS",
      "TypeScript",
      "JavaScript",
      "WXML",
    ],
    backend: ["Python", "Go", "PHP", "Java", "Rust", "Ruby", "C#"],
    database: ["SQL"],
  };
  const names = {
    frontend: layers.ui,
    backend: layers.server,
    database: [...(layers.database || []), ...(layers.data || [])],
  }[id];
  return [
    ...(names || []),
    ...lang.filter((k) => matching[id]?.includes(k)),
  ].slice(0, 3);
}

export function panel(
  r,
  { byId, button, chip, options, symbol, chosen, clients, checked },
) {
  const { task, client, stack, skill } = r;
  const selectedTask = state.tasks.find((q) => q.id === task);
  const choices = Object.fromEntries([
    ["", t("项目整体", "Whole project")],
    ...state.tasks.map((q) => [q.id, q.id + " · " + q.title]),
  ]);
  const evidence = [
    ...new Set([...Object.values(stack.layers).flat(), ...stack.languages]),
  ];
  const suggested = r.suggested.includes(skill.id);
  const mini = (v) =>
    v.enabled
      ? chip(t("已启用", "Enabled"), "yes")
      : chosen.has(v.id)
        ? chip(t("待保存", "Unsaved"), "accent")
        : "";
  const view = (k) =>
    button("detail:" + k, t("详情", "Details"), "chevron-right", "cpDetails");
  const rows = r.roles
    .map(({ id, duty }, i) => {
      const v = byId.get(id);
      const stackTags = roleStack(id, stack);
      return `<article class="tmRole" data-role="${id}">${symbol(v)}
   <div><div class="tmRoleName"><b>${esc(loc(v.name))}</b>${chip(i === 0 ? t("牵头", "Lead") : t("协作", "Support"), i === 0 ? "accent" : "")}${mini(v)}</div>
   <p>${esc(loc(duty))}</p>${stackTags.length ? `<small>${esc(stackTags.join(" · "))}</small>` : ""}</div>${view(id)}</article>`;
    })
    .join("");
  const v = byId.get(skill.id);
  const sources =
    stackKinds()[stack.source] + (stack.version ? " " + stack.version : "");
  const sourceNote =
    stack.source === "version" || stack.source === "cache"
      ? t("可能与当前源码不同", "May differ from current code")
      : stack.partial
        ? t("部分文件解析不完整", "Partial scan")
        : "";
  const help = {
    handoff: t(
      "先由集成岗位核对工具和权限，再由测试岗位复核上一次的结果。",
      "Check tool access first, then have QA reproduce the previous results.",
    ),
    database: t(
      "先评估数据变化，再用相同的输入核对结果和性能。",
      "Assess data changes, then compare results and performance with the same inputs.",
    ),
    discovery: t(
      "范围还需要澄清，先由产品岗位整理目标，暂缓安排实现。",
      "Clarify the scope before assigning implementation work.",
    ),
    release: t(
      "发布前需要准备回退方案，并独立核对核心功能。",
      "Prepare rollback steps and verify the core flow before release.",
    ),
    security: t(
      "先检查权限和数据边界，再核对服务端处理。",
      "Review access and data boundaries before checking server behavior.",
    ),
    frontend: r.roles.some((v) => v.id === "backend")
      ? t(
          "界面需要服务端配合，先核对两端约定的输入和结果。",
          "The interface depends on a backend. Agree on inputs and outcomes first.",
        )
      : t(
          "围绕界面改动安排实现和交互检查。",
          "Pair interface work with interaction checks.",
        ),
    integration: t(
      "先核对工具之间的输入输出，再检查失败时的处理方式。",
      "Check the tool interfaces and how failures are handled.",
    ),
    backend: t(
      "接口变更需要同时检查服务逻辑和调用方兼容性。",
      "Check service behavior and client compatibility together.",
    ),
    design: t(
      "先明确用户操作路径，再确认前端实现条件。",
      "Map the user journey, then check implementation constraints.",
    ),
  };
  const scope = selectedTask
    ? badge(selectedTask)
    : r.plan
      ? chip(t("方案 v", "Plan v") + r.plan.version + " · " + r.plan.kind)
      : "";
  const provider = byId.get(skill.provider);
  return `<div id="tm">
 <section class="tmScope">
  <div class="tmSelect">
   <label>${t("推荐范围", "Scope")}<select id="tmTask">${options(choices, task || "")}</select></label>
   <label>${t("目标工具", "Target tool")}<select id="tmClient">${options(Object.fromEntries(clients.map((c) => [c, c])), client)}</select></label>
  </div>
  <div class="cpRow tmStack"><div class="tmSignals">${ic("layers", 16)}<b>${esc(sources)}</b>${sourceNote ? `<small>${sourceNote}</small>` : ""}</div>
  ${checked ? button("scan", t("重新识别", "Rescan"), "refresh-cw", "quiet") : ""}</div>
  ${
    evidence.length
      ? `<div class="tmTags">${evidence
          .slice(0, 8)
          .map((x) => chip(x))
          .join(
            "",
          )}${evidence.length > 8 ? chip("+" + (evidence.length - 8)) : ""}</div>`
      : `<small>${t("可在绑定项目目录后识别技术栈。未将计划中的技术视为已实现。", "A linked project folder can be scanned. Planned technology is shown separately.")}</small>`
  }
 </section>
 <section class="tmSection">
  <div class="tmTop"><div class="tmKicker">${ic("sparkles", 16)}${reasons()[r.reason]} · ${topics()[r.topic]} ${scope}</div>
   <h2>${r.roles.length} ${t("个岗位", "roles")}<span> + </span>${suggested ? t("1 项技能", "1 skill") : t("1 个替代做法", "1 fallback")}</h2>
   <p>${help[r.topic] || t("同一个 Agent 可以承担多个岗位。按当前范围逐项核对交付结果。", "One agent can cover multiple roles. Check each output against the current scope.")}</p></div>
  ${rows}
  <div class="tmSkill" data-skill="${skill.id}">
   <div class="tmRoleName">${ic("puzzle", 17)}<b>${esc(loc(v.name))}</b>${mini(v)}${view(skill.id)}</div>
   <div class="tmSignals">${chip(esc(client) + " · " + statuses()[skill.status], suggested ? "yes" : "warn")}${skill.rev ? `<small>r${skill.rev}</small>` : ""}${!suggested ? `<small>${t("暂不加入配置", "Excluded from suggestions")}</small>` : ""}</div>
   ${provider && skill.provider_status !== "unknown" ? `<small>${esc(loc(provider.name))} · ${statuses()[skill.provider_status]} · ${t("合集记录不能确认单项技能可用。", "Bundle evidence does not confirm this skill.")}</small>` : ""}
   <p>${suggested ? t("请先在目标工具确认能加载。若不可用，", "Check availability in the client first. If unavailable, ") : t("无需安装即可先做这一步。", "Try this without installing anything. ")}${esc(loc(skill.fallback))}</p>
   ${button("install:" + skill.id, t("登记安装情况", "Report installation"), "square-pen", "quiet")}
  </div>
 </section>
 <small>${t("仅使用本机记录和规则。同一个 Agent 可承担多个岗位。加入草稿会保留已有选择。", "Based on local records and rules. One agent can cover several roles. Adding suggestions keeps existing choices.")}</small>
 </div>`;
}

export function prompt(r, byId) {
  const { project, rev, task, client, skill } = r;
  const label = task ? `${project} / ${task}` : project;
  const header = t(
    `我在 ${client} 查看项目 ${label} 的团队建议（r${rev}）。先只读核实项目规则、任务状态、当前持有人和权限，不安装、不认领、不修改、不发布。`,
    `Team suggestions for ${label} in ${client} at r${rev}. First review rules, task status, holder and scope read-only. Do not install, claim, edit or publish.`,
  );
  const roles = r.roles.map(
    ({ id, duty }) => `- ${loc(byId.get(id).name)} (${id}) · ${loc(duty)}`,
  );
  const method = r.suggested.includes(skill.id)
    ? t(
        `先确认 ${skill.id} 在目标工具中可用。若不可用，`,
        `Confirm ${skill.id} in the target client first. If unavailable, `,
      )
    : "";
  const enabled = r.suggested.filter((k) => r.enabled.includes(k));
  const footer = t(
    "上述分工可由同一个 Agent 承担。先报告缺口并等我明确授权。",
    "One agent may cover all roles. Report gaps and wait for explicit authorization.",
  );
  return [
    header,
    ...roles,
    method + loc(skill.fallback),
    footer,
    enabled.length
      ? t(
          `本组合中已启用的编号为 ${enabled.join(",")}。后续获准工作且确认上下文后，只报告实际使用的编号和检查结果。`,
          `Enabled IDs in this suggestion are ${enabled.join(",")}. After authorization and context acknowledgement, report actual uses and checks only.`,
        )
      : "",
  ]
    .filter(Boolean)
    .join("\n");
}
