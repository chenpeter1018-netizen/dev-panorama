// Preferences are per project. They never install software, start workers or grant work.
const drafts = new Map();
const kinds = () => ({
  role: t("岗位库", "Roles"),
  skill: t("技能库", "Skills"),
  plugin: t("插件中心", "Plugins"),
});
const phases = () => ({
  plan: t("策划", "Planning"),
  design: t("设计", "Design"),
  build: t("开发", "Build"),
  review: t("审查", "Review"),
  ship: t("发布", "Release"),
  custom: t("自定义", "Custom"),
});
const stageIcons = {
  plan: "compass",
  design: "palette",
  build: "file-code",
  review: "shield-check",
  ship: "rocket",
  custom: "puzzle",
};
const icons = {
  product: "notebook-pen",
  architect: "network",
  designer: "palette",
  frontend: "panels-top-left",
  backend: "server",
  database: "database",
  integrator: "cable",
  security: "shield-check",
  qa: "test-tube-diagonal",
  ops: "rocket",
  superpowers: "sparkles",
  bmad: "workflow",
  ecc: "layers",
  essentials: "wrench",
  wshobson: "boxes",
  voltagent: "users-round",
  "dev-panorama": "orbit",
  brainstorming: "lightbulb",
  "writing-plans": "list-ordered",
};
const reasons = () => ({
  core: t(
    "适合核对范围、交接或验证交付。",
    "Useful for scope, handoff or delivery checks.",
  ),
  unplanned: t(
    "当前尚无确认方案，先澄清需求。",
    "No approved plan yet. Start with requirements.",
  ),
  screen: t(
    "方案包含用户界面，需要设计、实现与交互验证。",
    "The plan involves screens and user interactions.",
  ),
  tool: t(
    "命令行或 Skill 需要核对工具的输入输出。",
    "The CLI or Skill needs interface checks.",
  ),
  protected: t(
    "涉及账号、文件、支付或模型服务，需要检查数据边界。",
    "Accounts, files, payments or model access require boundary checks.",
  ),
  service: t(
    "方案包含服务或数据能力，需核对模块与接口。",
    "Services or data features require interface design.",
  ),
  storage: t(
    "涉及数据存放，需要设计数据结构和恢复方式。",
    "Storage needs a schema and recovery plan.",
  ),
  public: t(
    "计划公开发布，需要检查上线和回退步骤。",
    "A public release needs readiness and rollback checks.",
  ),
});
const button = (id, label, icon = "", cls = "soft", disabled = false) =>
  `<button type="button" data-cp="${esc(id)}" class="${cls}" ${disabled ? "disabled" : ""}>${icon ? ic(icon, 16) : ""}${esc(label)}</button>`;
const chip = (label, tone = "") =>
  `<span class="cpChip ${tone}">${esc(label)}</span>`;
const symbol = (v) =>
  `<span class="cpIcon ${v.phase}">${ic(Object.hasOwn(icons, v.id) ? icons[v.id] : stageIcons[v.phase], 21)}</span>`;
const installed = (v) =>
  v.paths?.length || Object.values(v.installs).some((r) => r.installed);
const options = (entries, active) =>
  Object.entries(entries)
    .map(
      ([k, v]) =>
        `<option value="${esc(k)}" ${active === k ? "selected" : ""}>${esc(v)}</option>`,
    )
    .join("");
const reviewState = (v) => v.uses[0]?.review?.passed;
const source = (v) =>
  v.repo
    ? `<a href="https://github.com/${esc(v.repo)}" target="_blank" rel="noopener noreferrer">${esc(v.repo)} ${ic("external-link", 14)}</a>`
    : "";
function facts(v) {
  const latest = v.uses[0],
    review = reviewState(v);
  return [
    [t("推荐", "Recommended"), v.reason ? t("已推荐", "Yes") : "—", !!v.reason],
    [
      t("安装", "Installation"),
      v.kind === "role"
        ? t("不适用", "N/A")
        : v.paths?.length
          ? t("发现文件", "File found")
          : installed(v)
            ? t("已登记", "Reported")
            : t("未确认", "Unknown"),
      installed(v),
    ],
    [
      t("项目", "Project"),
      v.enabled ? t("已启用", "Enabled") : t("未启用", "Off"),
      v.enabled,
    ],
    [t("调用", "Use"), latest ? t("已报告", "Reported") : "—", !!latest],
    [
      t("最近复核", "Latest review"),
      review === true
        ? t("已验证", "Verified")
        : review === false
          ? t("未通过", "Failed")
          : latest
            ? t("待复核", "Pending")
            : "—",
      review,
    ],
  ]
    .map(
      ([k, val, active]) =>
        `<div><small>${k}</small><b class="${active ? "cpYes" : ""}">${val}</b></div>`,
    )
    .join("");
}
function uses(v) {
  if (!v.reports)
    return `<p>${t("暂无调用回执。启用后，执行者需在收尾时报告实际使用的编号和检查结果。", "No use reports. Workers report enabled IDs and checks at the end of a turn.")}</p>`;
  return `<h3>${t("执行者报告", "Worker reports")} · ${v.reports}</h3><p>${t("显示最近 8 条。来源为已登记会话的自报，复核仅针对这一条记录。", "Last eight self-reports by registered sessions. Review each record separately.")}</p>${v.uses
    .map(
      (
        r,
      ) => `<div class="cpLog"><div class="cpRow"><b>${esc(r.platform)} · ${esc(r.agent)}</b><small>r${r.rev} · ${stamp(r.created)}</small></div>
 <small>${t("报告时配置", "Config at report")} r${r.selection_rev} · ${esc([r.task || t("项目级", "Project"), r.run].filter(Boolean).join(" / "))}</small>
 <p>${esc(r.note)}</p><p>${t("检查", "Checks")} · ${esc(r.checks)}</p>
 ${r.review ? `<p>${chip(r.review.passed ? t("用户已验证", "Owner verified") : t("未通过", "Failed"), r.review.passed ? "yes" : "warn")} r${r.review.rev} · ${esc(r.review.note)}</p>` : ""}
 ${button("review:" + v.id + ":" + r.rev, t("复核此回执", "Review report"), "list-checks", "quiet")}</div>`,
    )
    .join("")}`;
}

export async function mount(host, project) {
  const route = location.hash;
  const alive = () =>
    host.isConnected &&
    pid === project &&
    page === "capabilities" &&
    route === location.hash;
  if (!document.getElementById("cpStyle")) {
    const style = document.createElement("link");
    style.id = "cpStyle";
    style.href = "/capabilities.css";
    style.rel = "stylesheet";
    document.head.append(style);
  }
  const data = await api("capabilities", { project });
  if (!alive()) return;
  const items = data.items,
    byId = new Map(items.map((v) => [v.id, v]));
  const [, , section, taskId] = route.split("/");
  const teamEnabled = ["D19","D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release);
  const smart = teamEnabled && (!section || section === "team");
  const task = taskId || null;
  let assistant, recommendation;
  if (teamEnabled) {
    if (!document.getElementById("tmStyle")) {
      const link = document.createElement("link");
      link.id = "tmStyle";
      link.rel = "stylesheet";
      link.href = "/recommend.css";
      document.head.append(link);
    }
  }
  if (smart) {
    assistant = await import("./recommend.js");
    if (!alive()) return;
    const client = assistant.clientFor(project, task, data.aliases);
    recommendation = await api("team", {
      project,
      task,
      client,
      refresh: false,
    });
    if (!alive()) return;
    if (recommendation.rev !== data.rev || state.rev !== data.rev)
      throw Error("STALE");
  }
  const proposed = () =>
    smart
      ? recommendation.suggested
      : items.filter((i) => i.reason).map((i) => i.id);
  const kind =
    { skills: "skill", plugins: "plugin" }[route.split("/")[2]] || "role";
  const origin = new Set(data.selected);
  const pendingDraft = drafts.get(project);
  let chosen = new Set(pendingDraft?.ids || origin),
    filter = "all",
    query = "",
    waiting = false;
  const changed = () =>
    chosen.size !== origin.size || [...chosen].some((k) => !origin.has(k));
  const outdated = () =>
    pendingDraft && pendingDraft.rev !== data.rev && drafts.has(project);
  const selected = () => items.filter((v) => chosen.has(v.id));
  const conflicting = () => selected().filter((v) => v.workflow).length > 1;
  const find = (s) => host.querySelector(s);
  const setDraft = () => {
    if (changed()) drafts.set(project, { ids: [...chosen], rev: data.rev });
    else drafts.delete(project);
  };
  function title(v) {
    return `<div class="cpIdent">${symbol(v)}<div><b>${esc(loc(v.name))}</b><small>${esc(v.id)} · ${phases()[v.phase]}</small></div></div>`;
  }
  function card(v) {
    const active = chosen.has(v.id);
    const labels = [
      v.reason ? chip(t("推荐", "Suggested"), "accent") : "",
      v.enabled ? chip(t("已启用", "Enabled"), "yes") : "",
      v.workflow ? chip(t("主流程", "Workflow")) : "",
      v.paths?.length
        ? chip(t("发现文件", "File found"))
        : installed(v)
          ? chip(t("安装已登记", "Install reported"))
          : "",
      v.reports ? chip(t("报告 ", "Used ×") + v.reports) : "",
      reviewState(v) === true
        ? chip(t("已验证", "Verified"), "yes")
        : reviewState(v) === false
          ? chip(t("未通过", "Failed"), "warn")
          : "",
    ].join("");
    return `<article class="cpCard ${active ? "cpChosen" : ""}" data-entry="${v.id}">
  <div class="cpRow">${title(v)}<button class="cpSwitch" role="switch" aria-label="${esc(loc(v.name))}" aria-checked="${active}" data-cp="toggle:${v.id}" ${outdated() ? "disabled" : ""}></button></div>
  <p>${esc(loc(v.details))}</p>
  ${v.repo ? `<small class="cpVia">${esc(v.kind === "skill" ? v.repo.split("/").slice(0, 2).join("/") : v.clients || v.repo)}</small>` : ""}
  <div class="cpRow cpBottom"><div class="cpLabels">${labels}</div>${button("detail:" + v.id, t("详情", "Details"), "chevron-right", "cpDetails")}</div></article>`;
  }
  function results() {
    const needle = query.trim().toLowerCase();
    const shown = items.filter(
      (v) =>
        v.kind === kind &&
        (!needle ||
          [v.id, v.repo, v.clients, ...v.name, ...v.details]
            .join(" ")
            .toLowerCase()
            .includes(needle)) &&
        (filter === "all" ||
          (filter === "recommended" && v.reason) ||
          (filter === "selected" && chosen.has(v.id)) ||
          (filter === "enabled" && v.enabled) ||
          (filter === "used" && v.reports) ||
          (filter === "installed" && installed(v))),
    );
    shown.sort((a, b) => Number(!!b.reason) - Number(!!a.reason));
    return (
      shown.map(card).join("") ||
      `<div class="cpEmpty">${ic("search", 20)} ${t("暂无匹配项，试试其他关键词或筛选条件。", "No results. Try another search or filter.")}</div>`
    );
  }
  function sidebar() {
    const has = (k) => chosen.has(k);
    const missing = [...chosen].some((k) => !byId.has(k));
    const groups = Object.entries(kinds())
      .map(([k, name]) => {
        const entries = selected().filter((v) => v.kind === k);
        return entries.length
          ? `<div class="cpBucket"><small>${name} · ${entries.length}</small><div class="cpList">${entries.map((v) => button("toggle:" + v.id, loc(v.name), "x", "cpToken", outdated())).join("")}</div></div>`
          : "";
      })
      .join("");
    const warnings = [];
    if (conflicting())
      warnings.push(
        t(
          "只能启用一套主流程。请在已选项中移除重叠流程。",
          "Choose a single primary workflow before saving.",
        ),
      );
    if (has("wshobson") && has("voltagent"))
      warnings.push(
        t(
          "两个岗位合集可能包含重复职责，请只按需选用。",
          "These two collections may cover the same roles.",
        ),
      );
    if (has("wshobson") && has("essentials"))
      warnings.push(
        t(
          "developer-essentials 已收录在 wshobson/agents，避免重复安装。",
          "developer-essentials is part of wshobson/agents. Avoid duplicate installs.",
        ),
      );
    if (selected().some((v) => v.kind === "skill" && has(v.provider)))
      warnings.push(
        t(
          "部分技能与已选插件同源。只在需要时加载具体技能。",
          "Some skills share a selected provider. Load individual skills on demand.",
        ),
      );
    if (chosen.size > 30)
      warnings.push(
        t("最多保存 30 项，请精简配置。", "Keep at most 30 entries."),
      );
    else if (chosen.size > 12)
      warnings.push(
        t(
          "单次收尾最多报告 12 项实际使用的能力。建议精简配置。",
          "A single turn can report up to 12 uses. Keep the selection focused.",
        ),
      );
    if (outdated() || missing)
      warnings.unshift(
        t(
          "项目已变化。请放弃旧选择，核对最新配置。",
          "Project changed. Discard old selections and review the latest configuration.",
        ),
      );
    return `<section class="cpSide">
  <div class="cpRow"><h2>${ic("sliders-horizontal", 18)}${t("本项目配置", "Project selection")}</h2>${chip(changed() ? t("待保存", "Unsaved") : t("已同步", "Synced"), changed() ? "warn" : "yes")}</div>
  <div class="cpMeter"><strong>${chosen.size}</strong> / ${items.length} ${t("项已选", "selected")}<div class="cpDots">${items.map((v, i) => `<i class="${i < chosen.size ? "lit" : ""}"></i>`).join("")}</div></div>
  ${groups || `<p>${t("尚未选择。可先加入推荐项，再按需要精简。", "Start with recommendations, then keep only what you need.")}</p>`}
  ${warnings.map((w) => `<div class="cpWarning">${ic("triangle-alert", 15)}<span>${w}</span></div>`).join("")}
  ${button("suggest", smart ? t("将建议加入草稿", "Add suggestions to draft") : t("加入推荐项", "Add recommendations"), "sparkles", "soft", !!outdated() || proposed().every(has))}
  <div class="cpFoot">${button("discard", t("还原", "Reset"), "", "quiet", !changed() && !outdated())}${button("apply", t("保存配置", "Save selection"), "check", "primary", !changed() || conflicting() || outdated() || missing || chosen.size > 30)}</div>
  <small>${t("保存仅影响本项目的协作建议。不会安装软件、启动 Agent 或授予权限。", "Saves project preferences only. No installation, agent launch or permission changes.")}</small>
  </section>`;
  }
  function render() {
    if (!alive()) return;
    const reason = data.plan
      ? t("根据已确认方案 v", "Based on plan v") +
        data.plan.version +
        " · " +
        data.plan.kind
      : t(
          "尚未确认项目方案，当前显示通用推荐。",
          "General suggestions until a plan is approved.",
        );
    host.innerHTML = `<div id="cp">
  ${smart ? heading(t("AI 团队推荐", "Team suggestions"), esc(state.project.name) + " · " + t("按任务和目标工具选择这次需要的岗位与技能。", "Choose roles and skills for the task and target tool."), actions(["D20","D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)?button("flow",state.workflow&&state.workflow.status!=="complete"?t("查看工作流","View workflow"):t("编排工作流","Plan workflow"),"workflow"):"",button("teamPrompt", t("预览分工提示词", "Preview team prompt"), "copy", "primary"))) : heading(t("AI 能力中心", "AI capabilities"), esc(state.project.name) + " · " + reason, actions(button("new", t("登记能力", "Register"), "plus", "soft"), button("copy", t("项目配置提示词", "Project prompt"), "copy", "primary", !origin.size)))}
  <div class="cpLayout"><div class="cpMain">
  <div class="cpTabs ${teamEnabled ? "tmTabs" : ""}">${teamEnabled ? `<button type="button" data-cp="tab:team" aria-pressed="${smart}">${ic("sparkles")}<b>${t("智能推荐", "Suggest")}</b></button>` : ""}${Object.entries(
    kinds(),
  )
    .map(
      ([k, label], i) =>
        `<button type="button" data-cp="tab:${k}" aria-pressed="${!smart && kind === k}">${ic(["users-round", "layers", "puzzle"][i])}<b>${label}</b><small>${items.filter((v) => v.kind === k).length}</small></button>`,
    )
    .join("")}</div>
  <div class="cpJump">${button("jump", (conflicting() ? t("主流程冲突", "Workflow conflict") : changed() ? t("待保存", "Unsaved") : t("本项目配置", "Selection")) + " · " + chosen.size, "sliders-horizontal", "soft")}</div>
  ${
    smart
      ? assistant.panel(recommendation, {
          byId,
          button,
          chip,
          options,
          symbol,
          chosen,
          clients: data.clients,
          checked: data.checked,
        })
      : `<div class="cpSearch"><label>${ic("search", 17)}<input type="search" id="cpQuery" maxlength="90" value="${esc(query)}" placeholder="${t("搜索名称、职责或来源", "Search name, purpose or source")}" aria-label="${t("搜索能力", "Search capabilities")}"></label>
  <select id="cpFilter" aria-label="${t("筛选", "Filter")}">${options({ all: t("全部", "All"), recommended: t("已推荐", "Recommended"), selected: t("已选择", "Selected"), enabled: t("项目已启用", "Enabled"), installed: t("有安装线索", "Install evidence"), used: t("有调用报告", "Usage reports") }, filter)}</select></div>
  <div class="cpCards">${results()}</div>`
  }</div>${sidebar()}</div>
  <dialog id="cpDialog"></dialog><div class="cpError" role="alert"></div></div>`;
  }

  function popup(label, body, footer = "") {
    const d = find("#cpDialog");
    d.innerHTML = `<div class="cpRow"><h2>${label}</h2>${button("close", t("关闭", "Close"), "x", "quiet")}</div>${body}<div class="cpAlert" role="alert"></div>${footer ? `<footer>${footer}</footer>` : ""}`;
    if (!d.open) d.showModal();
    d.scrollTop = 0;
  }
  function detail(v) {
    const paths = v.paths?.map((p) => `<code>${esc(p)}</code>`).join("") || "";
    const hint =
      v.kind === "skill"
        ? data.checked
          ? t(
              "仅检查本项目 .agents 和 .claude 中同名 Skill 的文件头，无法证明客户端已加载。",
              "Only matching project Skill headers under .agents and .claude were checked. Loading is unconfirmed.",
            )
          : t("未检查本地目录。", "Project folders were not checked.")
        : "";
    popup(
      title(v),
      `<p>${esc(loc(v.details))}</p>
      ${smart && recommendation.skill.id === v.id ? `<div id="tmEvidence">${chip(assistant.clientLabel(recommendation), "accent")} ${recommendation.skill.rev ? "r" + recommendation.skill.rev : ""}</div>` : ""}
      ${smart ? `<h3>${t("全项目记录 · 所有工具", "Project history · All clients")}</h3>` : ""}<div class="cpFacts">${facts(v)}</div>
   ${v.reason ? `<p>${chip(t("推荐依据", "Why suggested"), "accent")} ${reasons()[v.reason]}</p>` : ""}
   ${v.workflow ? `<p>${t("主流程只选一套，专项技能可单独搭配。", "Pick one primary workflow. Combine individual skills as needed.")}</p>` : ""}
   ${v.repo ? `<div class="cpLog">${source(v)}<p>${esc([v.clients, v.license].filter(Boolean).join(" · "))}</p><small>${t("查看上游说明，使用前核对版本、权限和许可。", "Review upstream versions, permissions and licensing before use.")}</small></div>` : ""}
   ${
     v.kind === "role"
       ? `<p>${t("岗位描述分工，不代表已有独立 Agent 在运行。", "Roles describe responsibilities. They do not create worker sessions.")}</p>`
       : `<h3>${t("安装线索", "Installation evidence")}</h3>${paths}<small>${hint}</small>
   ${Object.values(v.installs)
     .map(
       (i) =>
         `<p>${chip(i.installed ? t("已登记安装", "Reported installed") : t("已登记移除", "Reported removed"))} r${i.rev} · ${esc(i.note)}</p>`,
     )
     .join("")}
   <p>${button("install:" + v.id, t("登记安装情况", "Report installation"), "square-pen")}</p>`
   }
   ${uses(v)}`,
      v.custom
        ? button(
            "retire:" + v.id,
            t("移出目录", "Retire entry"),
            "archive",
            "quiet",
            v.enabled || chosen.has(v.id),
          )
        : "",
    );
  }
  const field = (name, label, input) =>
    `<label for="cp-${name}">${label}</label>${input.replace(">", ` id="cp-${name}">`)}`;
  const value = (name) => find("#cp-" + name).value.trim();
  const noteField = () =>
    field(
      "note",
      t(
        "依据（请勿填写密钥、私密路径或原始对话）",
        "Evidence (omit secrets, private paths and conversations)",
      ),
      '<textarea rows="3" maxlength="360"></textarea>',
    );
  function add() {
    popup(
      t("登记项目能力", "Register a project capability"),
      field(
        "kind",
        t("类型", "Type"),
        `<select>${options(kinds(), kind)}</select>`,
      ) +
        field("name", t("名称", "Name"), '<input maxlength="60">') +
        field(
          "id",
          t(
            "唯一编号 · 2–31 位小写英文字母、数字或连字符，以字母开头",
            "ID · 2–31 lowercase letters, digits or hyphens, starting with a letter",
          ),
          '<input maxlength="31" placeholder="api-review">',
        ) +
        field(
          "details",
          t("适用场景与职责", "Purpose and responsibilities"),
          '<textarea rows="3" maxlength="220"></textarea>',
        ) +
        field(
          "repo",
          t("GitHub 仓库（可选）", "GitHub repository (optional)"),
          '<input maxlength="142" placeholder="owner/repository">',
        ) +
        `<label id="cpWorkflow" ${kind === "plugin" ? "" : "hidden"}><input type="checkbox" id="cp-workflow"> ${t("作为主流程，与其他主流程互斥", "Primary workflow, exclusive with others")}</label><small>${t("只在当前项目登记说明，不读取仓库内容。", "Register metadata locally. Repository contents are never fetched.")}</small>`,
      button("save", t("登记", "Register"), "plus", "primary"),
    );
  }
  function prompt() {
    const hint = t(
      `项目 ${project} · 已保存配置 r${data.rev}。先按项目规则核实任务和权限，只选当前任务需要且可用的能力。`,
      `Project ${project} · saved preferences at r${data.rev}. Check task and permissions under project rules. Choose only available capabilities relevant to this task.`,
    );
    const lines = Object.entries(kinds())
      .map(([k, label]) => [
        label,
        ...items
          .filter((v) => v.kind === k && origin.has(v.id))
          .map((v) => v.id),
      ])
      .filter((a) => a.length > 1)
      .map((a) => a.join(" · "));
    const end = t(
      "上述编号只是建议，不代表已安装或授权。不要自动安装或启动工具。仅在获准工作、已确认上下文后，收尾用 finish --used 或 panorama_record 的 used 字段填写实际用过的编号（英文逗号分隔，最多 12 项）和 checks 检查结果。未使用则省略 used。",
      "IDs are preferences only. Do not infer installation or permission, or install or start tools automatically. After authorization and context acknowledgement, use finish --used or panorama_record used for up to 12 actual IDs, comma-separated, with checks. Omit used if none.",
    );
    popup(
      t("已保存的项目配置", "Saved project preferences"),
      `<p>${t("配合开工或接手提示词使用。仅含项目与能力编号、版本和操作说明。", "Append to a start or takeover prompt. Contains IDs, revision and instructions only.")}</p><textarea id="cpPrompt" rows="10" readonly>${esc([hint, ...lines, end].join("\n"))}</textarea>`,
      button("clipboard", t("复制提示词", "Copy prompt"), "copy", "primary"),
    );
  }
  async function write(op, input, tab) {
    if (waiting || !alive()) return;
    waiting = true;
    try {
      const result = await api("command", {
        project,
        command: {
          op: "capability." + op,
          data: input,
          expected_rev: data.rev,
          request: uid(),
        },
      });
      if (!alive()) return;
      if (op === "select") drafts.delete(project);
      else if (drafts.get(project)?.rev === data.rev)
        drafts.get(project).rev = result.rev;
      find("#cpDialog").close();
      notify(t("已保存到本项目", "Saved to this project"));
      if (tab && tab !== kind) go("capabilities/" + tab + "s", project);
      else await refresh();
    } finally {
      waiting = false;
    }
  }
  host.oninput = (e) => {
    if (e.target.id === "cpQuery") {
      query = e.target.value;
      find(".cpCards").innerHTML = results();
    }
  };
  async function updateTeam(client, scan) {
    if (!alive() || waiting) return;
    waiting = true;
    const area = find("#cp");
    area.inert = true;
    area.setAttribute("aria-busy", "true");
    try {
      const next = await api("team", { project, client, task, refresh: scan });
      if (!alive()) return;
      if (
        next.rev !== data.rev ||
        next.client !== client ||
        next.project !== project ||
        next.task !== task
      )
        throw Error("STALE");
      recommendation = next;
      assistant.remember(project, client);
      render();
    } catch (e) {
      if (!alive()) return;
      render();
      failure(e);
    } finally {
      waiting = false;
    }
  }
  function failure(e) {
    const alert = find("#cpDialog[open] .cpAlert") || find(".cpError");
    alert.innerHTML =
      esc(msg(e)) +
      (e.message === "STALE"
        ? button("discard", t("放弃草稿并刷新", "Discard draft & refresh"))
        : "");
    alert.scrollIntoView({ block: "nearest" });
  }
  async function checkRevision() {
    const response = await api(
      "state?project=" + project + "&since=" + data.rev,
    );
    if (!response.unchanged) throw Error("STALE");
    return alive();
  }
  host.onchange = (e) => {
    if (!alive() || waiting) return;
    if (smart && e.target.id === "tmTask") {
      go(
        "capabilities/team" + (e.target.value ? "/" + e.target.value : ""),
        project,
      );
      return;
    }
    if (smart && e.target.id === "tmClient") {
      updateTeam(e.target.value, false);
      return;
    }
    if (e.target.id === "cpFilter") {
      filter = e.target.value;
      find(".cpCards").innerHTML = results();
    }
    if (e.target.id === "cp-kind")
      find("#cpWorkflow").hidden = e.target.value !== "plugin";
  };
  host.onclick = async (event) => {
    const b = event.target.closest("[data-cp]");
    if (!b || waiting || !alive() || b.disabled) return;
    const [action, key, rev] = b.dataset.cp.split(":");
    const v = byId.get(key);
    try {
      if (smart && action === "scan") {
        await updateTeam(recommendation.client, true);
        return;
      }
      if(smart&&action==="flow"){
        if(!await checkRevision())return;
        assistant.remember(project,recommendation.client);
        go("workflow"+(task?"/"+task:""),project);
        return;
      }
      if (smart && action === "teamPrompt") {
        const current = recommendation;
        if (!(await checkRevision()) || current !== recommendation || waiting)
          return;
        popup(
          t("本次分工提示词", "Team prompt"),
          `<p>${t("复制前请核对。仅含编号、分工和操作说明，省略任务原文、私有路径和使用记录。", "Review first. Includes IDs, duties and instructions. Task text, private paths and reports are omitted.")}</p><textarea id="cpPrompt" rows="11" readonly>${esc(assistant.prompt(current, byId))}</textarea>`,
          button(
            "clipboard",
            t("复制分工提示词", "Copy team prompt"),
            "copy",
            "primary",
          ),
        );
        return;
      }
      if (action === "jump") {
        find(".cpSide").scrollIntoView({ block: "center" });
        return;
      }
      if (action === "tab") {
        go(
          key === "team" ? "capabilities/team" : "capabilities/" + key + "s",
          project,
        );
        return;
      }
      if (action === "toggle" || action === "suggest") {
        if (outdated()) return;
        if (action === "suggest") {
          const current = recommendation;
          if (
            smart &&
            (!(await checkRevision()) || current !== recommendation || waiting)
          )
            return;
          proposed().forEach((id) => chosen.add(id));
        } else if (chosen.has(key)) chosen.delete(key);
        else chosen.add(key);
        setDraft();
        render();
        if (action === "toggle" && b.classList.contains("cpSwitch"))
          find(`[data-cp="toggle:${key}"]`)?.focus({ preventScroll: true });
      } else if (action === "discard") {
        drafts.delete(project);
        await refresh();
      } else if (action === "apply")
        await write("select", { selected: [...chosen] });
      else if (action === "detail") detail(v);
      else if (action === "close") find("#cpDialog").close();
      else if (action === "new") add();
      else if (action === "save")
        await write(
          "add",
          {
            kind: value("kind"),
            name: value("name"),
            id: value("id"),
            details: value("details"),
            repo: value("repo"),
            workflow:
              value("kind") === "plugin" && find("#cp-workflow").checked,
          },
          value("kind"),
        );
      else if (action === "install")
        popup(
          title(v),
          `<p>${t("手动记录本机客户端的情况，不执行安装或卸载。", "Report client status manually. This will not install or remove anything.")}</p>` +
            field(
              "client",
              t("客户端", "Client"),
              `<select>${options(Object.fromEntries(data.clients.map((s) => [s, s])), recommendation?.client)}</select>`,
            ) +
            field(
              "status",
              t("实际状态", "Observed status"),
              `<select>${options({ yes: t("已安装", "Installed"), no: t("已移除", "Removed") })}</select>`,
            ) +
            noteField(),
          button(
            "installed:" + key,
            t("保存记录", "Save report"),
            "check",
            "primary",
          ),
        );
      else if (action === "installed")
        await write("install", {
          id: key,
          client: value("client"),
          installed: value("status") === "yes",
          note: value("note"),
        });
      else if (action === "review") {
        const r = v.uses.find((u) => u.rev === Number(rev));
        popup(
          title(v),
          `<p>r${r.rev} · ${esc(r.platform)} · ${esc(r.agent)}</p><p>${esc(r.note)}</p><p>${esc(r.checks)}</p><small>${t("仅复核这一次调用，不改变任务验收。", "Review this single report. Task acceptance stays unchanged.")}</small>` +
            noteField(),
          button("fail:" + key + ":" + rev, t("未通过", "Fail")) +
            button(
              "pass:" + key + ":" + rev,
              t("确认已验证", "Verify"),
              "check",
              "primary",
            ),
        );
      } else if (action === "pass" || action === "fail")
        await write("review", {
          id: key,
          receipt: Number(rev),
          passed: action === "pass",
          note: value("note"),
        });
      else if (action === "retire")
        popup(
          title(v),
          `<p>${t("从目录移除后，历史事件保留，编号不能再次登记。", "Retiring keeps past events. This ID cannot be reused.")}</p>`,
          button(
            "remove:" + key,
            t("确认移出", "Confirm retirement"),
            "archive",
            "primary",
          ),
        );
      else if (action === "remove") await write("retire", { id: key });
      else if (action === "copy") prompt();
      else if (action === "clipboard") {
        if (smart && !(await checkRevision())) return;
        const area = find("#cpPrompt");
        if (!area || !find("#cpDialog[open]")) return;
        area.select();
        try {
          await navigator.clipboard.writeText(area.value);
          notify(t("提示词已复制", "Prompt copied"));
        } catch {
          notify(t("请手动复制已选文本", "Copy the selected text manually"));
        }
      }
    } catch (e) {
      if (!alive()) return;
      const alert = find("#cpDialog[open] .cpAlert") || find(".cpError");
      const reasons = {
        CAP_CONFLICT: t("主流程有冲突", "Workflow conflict"),
        CAP_ID: t(
          "请核对编号格式，名称和编号均须唯一。",
          "Check ID format. Names and IDs must be unique.",
        ),
        CAP_REPO: t(
          "请只填写 owner/repository。",
          "Use owner/repository only.",
        ),
        INVALID_FIELD: t("请填写所有必填项。", "Complete all required fields."),
      };
      alert.innerHTML =
        esc(reasons[e.message] || msg(e)) +
        (e.message === "STALE"
          ? button("discard", t("放弃草稿并刷新", "Discard draft & refresh"))
          : "");
      alert.scrollIntoView({ block: "nearest" });
    }
  };
  render();
}
