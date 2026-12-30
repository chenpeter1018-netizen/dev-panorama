const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const esc = (s) =>
  String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
const t = (z, e) => (en ? e : z),
  loc = (a) => (Array.isArray(a) ? a[+en] : a),
  h = (a) => esc(loc(a)),
  uid = () => crypto.randomUUID();
function ic(name, size = 18) {
  if (!shapes[name]) throw Error("Icon: " + name);
  return (
    '<svg class="icon" width="' +
    size +
    '" height="' +
    size +
    '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    shapes[name]
      .map(
        ([tag, attrs]) =>
          "<" +
          tag +
          " " +
          Object.entries(attrs)
            .filter(([k]) => k !== "key")
            .map(([k, v]) => k + '="' + v + '"')
            .join(" ") +
          "/>",
      )
      .join("") +
    "</svg>"
  );
}
const btn = (act, label = "", icon = "", cls = "", tip = "") =>
  '<button type="button" data-a="' +
  act +
  '" class="' +
  cls +
  '" ' +
  (tip ? 'title="' + esc(tip) + '" aria-label="' + esc(tip) + '"' : "") +
  ">" +
  (icon ? ic(icon) : "") +
  label +
  "</button>";
const chev = () => ic("chevron-right", 15),
  tag = (s, c = "") => '<span class="tag ' + c + '">' + s + "</span>",
  mut = (s) => '<span class="mut">' + s + "</span>";
const empty = (s, more = "") =>
  '<div class="empty">' +
  ic("layers", 26) +
  "<p>" +
  s +
  "</p>" +
  more +
  "</div>";

const appCommand = (isolated = false) => desktopEdition
  ? ".\\panorama.cmd"
  : isolated ? "python -B -m panorama" : "python -m panorama";
let en = localStorage.getItem("dp.lang") === "en",
  sourceFocus = null,
  desktopEdition = false,
  appBuild = "",
  release = "D05",
  nonce,
  projects = [],
  state,
  page = "home",
  pid,
  epoch = 0,
  refreshing = 0,
  busy = false,
  timer,
  filter = "all",
  pending = false;
const dlg = $("dialog"),
  drafts = new Map(),
  productName = () => t("托特控制台", "Thoth Console"),
  logo = () =>
    '<div class="brand"><svg width="36" height="36" viewBox="0 0 36 36" fill="none"><path fill="#978aff" d="M1 26L14 4L20 14L16 21L14 17L8 26Z"/><path fill="#62dbfa" d="M10 29L24 5L36 29H28L24 20L18 29Z"/><path fill="#6175fd" d="M10 29L24 5L24 20L18 29Z"/></svg>' + productName() + '</div>';
const ops = {
  "plan.revise": ["保存方案修订","Saved plan revision"],
  "plan.confirm": ["确认立项方案","Confirmed project plan"],
  "project.restore": ["从备份恢复", "Restored copy"],
  "project.create": ["建立项目", "Created project"],
  "project.bind": ["绑定仓库", "Linked repository"],
  "session.register": ["登记会话", "Registered session"],
  "idea.capture": ["记录想法", "Captured idea"],
  "flow.save": ["确认工作流","Workflow confirmed"],
  "flow.bind": ["关联步骤任务","Step linked"],
  "flow.detach": ["解除步骤关联","Step unlinked"],
  "flow.pause": ["暂停工作流","Workflow paused"],
  "flow.resume": ["恢复工作流","Workflow resumed"],
  "task.queue": ["加入队列", "Queued task"],
  "queue.reorder": ["调整顺序", "Reordered queue"],
  "task.grant": ["授权认领", "Granted claim"],
  "task.revoke": ["撤回授权", "Revoked grant"],
  "task.recheck": ["人工复核", "Reviewed baseline"],
  "run.claim": ["认领任务", "Claimed task"],
  "run.interrupt": ["交接待接手", "Interrupted run"],
  "run.checkpoint": ["保存进度", "Saved checkpoint"],
  "run.submit": ["提交验收", "Submitted work"],
  "task.return": ["退回修改", "Requested changes"],
  "task.hold": ["暂停任务", "Paused task"],
  "task.accept": ["通过验收", "Accepted work"],
  "task.finish": ["手动完成", "Completed manually"],
  "work.begin": ["开始工作", "Work started"],
  "work.stop": ["收到对话结束信号", "Turn ended"],
  "work.exit": ["工具已退出", "Client exited"],
  "context.ack": ["回传上下文", "Returned context receipt"],
  "turn.auto": ["检查点代记", "From checkpoint"],
  "turn.started": ["对话已开始", "Turn started"],
  "turn.observed": ["收到结束信号", "End signal received"],
  "turn.incomplete": ["对话未正常结束", "Turn incomplete"],
  "turn.resolve": ["人工补记", "Owner follow-up"],
  "capability.select": ["调整项目能力","Capabilities changed"],
  "capability.add": ["登记能力","Capability registered"],
  "capability.retire": ["移除自定义能力","Custom entry retired"],
  "capability.install": ["登记安装情况","Installation reported"],
  "capability.review": ["复核能力调用","Usage reviewed"],
  "turn.record": ["对话摘要", "Turn summary"],
  "turn.backfill": ["历史补录", "Historical note"],
  "resource.add": ["添加资源", "Added resource"],
};
const errors = {
  PLAN_CONFLICT: ["方案已在其他窗口更新。请核对最新版本后再编辑。","Another window changed the plan. Review the latest version."],
  PLAN_TARGET: ["项目身份与当前方案不符。","Project identity does not match the plan."],
  DUPLICATE_JOB: ["该需求和验收条件已在方案中。","This requirement and criterion are already in the plan."],
  NO_PLAN_CHANGE: ["没有变化，请调整方案或选择未排队任务。","Make a change or select a deferred task."],
  CLAUDE_FAILED: ["Claude API 调用失败，请检查网络、模型名和账户权限。","Claude API failed. Check the connection, model and access."],
  CLAUDE_CONFIG: ["请确认 Claude 模型 ID 并在启动全景台前设置 ANTHROPIC_API_KEY。","Check your Claude model ID and set ANTHROPIC_API_KEY before launching Panorama."],
  ADVISOR_MODEL: ["无法从本机模型取得回复，请检查端口、模型名和服务，或用本地规则继续。","Local model unavailable. Check port, model and service, or continue with rules."],
  ADVISOR_REPLY: ["请使用提示词中指定的 JSON 格式。未采用本次建议。","Use the JSON format in the prompt. Nothing was applied."],
  ADVISOR_STALE: ["输入已变，请重新查看将发送的内容。","Inputs changed. Review the prompt again."],
  FLOW_BUSY:["请检查任务状态。仅可关联或解除尚未授权的排队任务。","Check task state. Only ungranted queued tasks can be linked or unlinked."],
  FLOW_LOCKED:["步骤已锁定或工作流发生变化，请刷新后核对。","This step is locked or the workflow changed. Refresh and review."],
  FLOW_ACTIVE:["当前项目还有未完成的工作流。","This project has an open workflow."],
  FLOW_OWNER:["这是项目负责人手动确认的步骤。","The project owner must complete this step manually."],
  FLOW_PAUSED:["工作流已暂停，请先恢复。","Resume the paused workflow first."],
  FLOW_ROLE:["请重新选择有效的岗位和目标工具。","Choose a valid role and target tool."],
  FLOW_SIZE:["工作流需包含 1 到 12 个步骤。","Keep 1 to 12 steps."],
  FLOW_REQUIRED:["请填写流程名称和每一步的全部要求。","Fill in the name and all stage requirements."],
  FLOW_UNCHANGED:["工作流没有变化。","No workflow changes."],
  PLAN_STALE: ["方案有变化，请重新预览。","Preview changed. Please review again."],
  FOLDER_REQUIRED: ["请先选择项目文件夹。若已过期，请重新选择。","Choose a project folder first. Select it again if expired."],
  CANCELLED: ["已取消选择，未创建项目。","Selection cancelled. No project created."],
  CUSTOM_OPTIONS: ["最多填写 12 项不同的能力，每项不超过 64 字。", "List up to 12 distinct features, each up to 64 characters."],
  PRIVATE_PLAN: ["请去掉网址、文件路径和私密信息。","Remove URLs, local paths and private details."],
  INVALID_FIELD: ["请检查必填内容和长度。","Check required fields and length limits."],
  CHECK_BUSY: ["交接自检正在进行，请稍后再试。", "Another handoff check is running."],
  INVALID_MODULE: [
    "此模块已变化，请刷新后重新选择。",
    "The module changed. Refresh and choose again.",
  ],
  HANDOFF_STALE: [
    "项目刚刚更新，请重新读取接手资料。",
    "The project changed. Refresh the handoff.",
  ],
  PROJECT_MEMORY_ONLY: [
    "固定任务不能启用项目记忆。",
    "Project memory is unavailable for pinned tasks.",
  ],
  VERSION_NAME: [
    "请使用 D11、v1.0.0 或 1.0.0-preview.1 这样的版本号。",
    "Use D11, v1.0.0 or 1.0.0-preview.1.",
  ],
  VERSION_EXISTS: [
    "此版本号已使用，请换一个版本号。",
    "This version already exists. Choose another.",
  ],
  VERSION_ORDER: ["请选择更早的版本作为基线。", "Choose an earlier baseline."],
  VERSION_SCOPE: [
    "扫描范围不同，无法直接比较。",
    "The scan scopes differ and cannot be compared.",
  ],
  VERSION_STALE: [
    "项目或版本已变化。请刷新并复核后再保存。",
    "The project changed. Refresh and review before saving.",
  ],
  CHECK_FAILED: [
    "本机自检失败。请检查 Python、安装目录和数据目录。",
    "Local check failed. Verify Python, the installation folder and the data home.",
  ],
  SESSION_REQUIRED: [
    "未找到会话，请填写登记时 -s 后的代号。",
    "Use the local profile name after -s when registering.",
  ],
  BINDING_REQUIRED: [
    "写入需要指定任务和已登记的会话。",
    "Choose a task and a registered profile to enable writes.",
  ],
  RULES_CONFLICT: [
    "已有规则或本机入口冲突，已停止。请先核对原文件。",
    "Existing rules or local entry conflict. Check the original files.",
  ],
  PICKER_UNAVAILABLE: [
    "无法打开本机选择器。请使用开工提示词中的启用命令。",
    "Local picker unavailable. Use the enable command in the start prompt.",
  ],
  UNSAFE_PATH: [
    "该目录无法安全启用，请选择独立项目根目录。",
    "Choose a dedicated project root with regular files.",
  ],
  ROOT_TAKEN: [
    "目录已关联其他项目。",
    "Folder already linked to another project.",
  ],
  ALREADY_BOUND: [
    "当前项目已关联其他目录。",
    "Project already linked to another folder.",
  ],
  REMINDER_CLOSED: [
    "这条记录已处理，请刷新核对。",
    "This reminder was resolved. Refresh to check.",
  ],
  REVIEW_EXPIRED: [
    "文件在复核后再次变化。请重新核对后提交。",
    "Files changed after the review. Compare again before submitting.",
  ],
  NO_SCOPE: ["尚未指定工作范围。", "No scope has been granted yet."],
  STALE: [
    "项目有更新。请保留输入，刷新后核对最新内容。",
    "Project changed. Keep your draft and review the latest state.",
  ],
  ID_TAKEN: ["项目标识已存在，请换一个。", "Project ID is already in use."],
  INVALID_ID: [
    "项目标识用小写英文字母、数字、短横线或下划线。",
    "Use a lowercase project ID with digits, - or _.",
  ],
  WORKTREE_CHANGED: [
    "工作区已变化，请核对文件。待接手任务需撤回原授权并人工复核。",
    "Files changed. Check the workspace, revoke any grant and review the handoff.",
  ],
  GIT_UNAVAILABLE: [
    "无法读取 Git，请检查仓库与 Git 安装。",
    "Check your Git installation and repository.",
  ],
  HEAD_REQUIRED: [
    "请先在 Git 仓库完成首次提交。",
    "Create a first Git commit before granting a scope.",
  ],
  INVALID_SCOPE: [
    "请使用准确大小写的项目相对路径，不能包含上级目录、密钥文件或通配符。",
    "Use an exact project-relative path, without traversal, secrets or wildcards.",
  ],
  UNSAFE_PATH: [
    "存在链接、特殊文件或无法核查的路径，请缩小范围。",
    "Links or special files found. Narrow the scope.",
  ],
  IGNORED_SCOPE: [
    "此路径已被 Git 忽略，请换一个范围。",
    "This path is ignored by Git.",
  ],
  SCOPE_TOO_LARGE: [
    "范围过大，请缩小到 3000 个文件、128 MiB 以内。",
    "Narrow the scope to 3000 files and 128 MiB.",
  ],
  SECRET_DETECTED: [
    "内容疑似含凭据。请移除密钥，仅保留名称或位置。",
    "Potential secret detected. Keep only the name or location.",
  ],
  IDEA_WITH_LINKS: [
    "已识别参考链接。请再写一句你想做什么，例如「参考这些项目，做一个本地语音助手」。",
    "Reference links detected. Add a short description of what you want to build.",
  ],
  REFERENCE_ONLY: [
    "只填普通网址、项目内相对路径或大写变量名。不支持带参数或凭据的网址。",
    "Use a plain URL, relative path or uppercase variable name. Remove credentials and query parameters.",
  ],
  FORBIDDEN: [
    "连接已过期或请求被拒绝，请刷新。",
    "Connection expired or request denied. Refresh.",
  ],
  OFFLINE: [
    "未收到本机服务响应。请保留当前页面，检查托盘或启动窗口，恢复连接后点页面顶部的刷新按钮。",
    "No response from the local service. Keep this tab open. Check the tray or terminal, then use Refresh in the page header.",
  ],
  UNAVAILABLE: ["本机服务无法访问文件或数据库。请检查文件夹权限、磁盘空间和数据目录。","Check folder permissions, disk space and access to the local database."],
  NOT_FOUND: ["当前项目或记录不存在。", "Project or record not found."],
};
const msg = (e) =>
  loc(
    errors[e.message] || [
      "操作未完成 · " + e.message,
      "Action failed · " + e.message,
    ],
  );
const nav = () => [
  ["home", "layout-dashboard", t("项目全景", "Overview")],
  ...(release === "D28" ? [["progress","messages-square",t("对话项目","Project chat")],["metrics","chart-column",t("项目大数据","Project analytics")]] : []),
  ...(["D16","D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? [["advisor","bot",t("AI 项目策划师","AI planner")]] : []),
  ...(["D14","D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? [["plan","compass",t("立项与方案","Project plan")]] : []),
  ...(["D20","D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)?[["workflow","workflow",t("开发工作流","Workflow")]]:[]),
  ["tasks", "list-checks", t("任务与想法", "Tasks & ideas")],
  ...(["D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
    ? [["docs", "book-open", t("架构文档", "Architecture")]]
    : []),
  ...(["D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
    ? [["versions", "git-branch", t("版本演进", "Versions")]]
    : []),
  ...(["D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
    ? [["handoff", "git-compare-arrows", t("AI 接手中心", "AI handoff")]]
    : []),
  ...(["D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? [["receipts", "activity", t("执行回执", "Receipts")]] : []),
  ...(["D18","D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? [["capabilities","boxes",t("AI 能力中心","AI capabilities")]] : []),
  ["team", "bot", t("AI 团队与交接", "Team & handoffs")],
  ...(["D08", "D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
    ? [["map", "map", t("源码地图", "Source map")]]
    : []),
  ...(["D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
    ? [
        ...(release === "D28" ? [["modules","book-open",t("模块资料库","Module library")]] : []),
        ["library", "folder-open", t("项目知识库", "Library")],
        ["graph", "orbit", t("知识图谱", "Knowledge graph")],
      ]
    : []),
  ["log", "history", t("开发记录", "Activity")],
  ...(["D07", "D08", "D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
    ? [["connect", "cable", t("工具接入", "Integrations")]]
    : []),
  ...(["D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
    ? [["doctor", "activity", t("接入健康", "Client health")]]
    : []),
  ["resources", "key-round", t("资源导航", "Resources")],
  ...(release === "D28" ? [["costs","chart-pie",t("开发成本","Development costs")]] : []),
  ...(["D26","D27", "D28"].includes(release)?[["data","hard-drive",t("数据与升级","Data & upgrades")]]:[]),
  ["projects", "folder-kanban", t("项目空间", "Projects")],
];
const actions = (...args) =>
  '<div class="group wrap">' + args.join("") + "</div>";
const heading = (name, desc, right = "") =>
  `<div class="row heading"><div><h1>${name}</h1><p>${desc}</p></div>${right}</div>`;
const card = (icon, title, body, more = "", cls = "") =>
  `<section class="card ${cls}"><div class="row cap"><h2>${ic(icon)}${title}</h2>${more}</div>${body}</section>`;
const title = (v) => "<h3>" + esc(v) + "</h3>";
const stamp = (d) =>
  new Date(d).toLocaleString(en ? "en-GB" : "zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
const actor = (id) =>
  id === "@web"
    ? t("用户 · Web", "Owner · Web")
    : id === "@local"
      ? t("本机 · CLI", "Local · CLI")
      : ((s) => (s ? s.platform + " · " + s.agent : id))(
          state.sessions.find((x) => x.id === id),
        );
const owner = (q) =>
  q.grant_to || state.runs.find((r) => r.id === q.run)?.session;
const getTask = (id) => state.tasks.find((q) => q.id === id);
const getPoint = (q) => state.checkpoints.find((c) => c.id === q.checkpoint);
const queued = () => state.tasks.filter((q) => q.status === "queued");
const active = () =>
  state.tasks.filter((q) =>
    ["running", "review", "interrupted"].includes(q.status),
  );
const ideas = () => state.ideas.filter((i) => !i.task);
const badge = (q) => {
  const names = {
    queued: t("排队中", "Queued"),
    running: t("进行中", "Running"),
    interrupted: t("待接手", "On hold"),
    review: t("待验收", "Review"),
    accepted: t("已完成", "Done"),
  };
  return tag(
    q.grant_to ? t("已授权 · 待认领", "Granted") : names[q.status],
    q.grant_to
      ? "blue"
      : {
          running: "blue",
          review: "amber",
          interrupted: "amber",
          accepted: "teal",
        }[q.status],
  );
};
function notify(text) {
  $("#notice").textContent = text;
  $("#notice").classList.add("show");
  clearTimeout(timer);
  timer = setTimeout(() => $("#notice").classList.remove("show"), 3400);
}
function popup(name, html, wide = false) {
  dlg.className = wide ? "wide" : "";
  dlg.innerHTML = `<div class="row cap"><h2>${name}</h2>${btn("close", "", "x", "quiet", t("关闭", "Close"))}</div><div class="stack">${html}<div class="alert" role="alert"></div></div>`;
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
}
function fail(e) {
  if (dlg.open && e.detail?.changes && $("#inspection")) {
    $("#inspection").innerHTML = diffView(e.detail);
  }
  const el = dlg.open ? $("dialog .alert[role=alert]") : $(".start .alert");
  if (el) {
    el.textContent = msg(e);
    el.scrollIntoView({ block: "nearest" });
  } else notify(msg(e));
}
async function api(path, body) {
  let resp;
  try {
    resp = await fetch(
      "/api/" + path,
      body
        ? {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "X-Panorama": nonce,
            },
            body: JSON.stringify(body),
          }
        : { cache: "no-store" },
    );
  } catch {
    throw Error("OFFLINE");
  }
  const value = await resp.json();
  if (!resp.ok)
    throw Object.assign(Error(value.error || "OFFLINE"), {
      detail: value.detail,
    });
  return value;
}
async function refresh(light = false) {
  if (
    busy ||
    (light &&
      (refreshing || dlg.open ||
        (page === "receipts" && location.hash.endsWith("/report")) ||
        location.hash.split("/").slice(0, 2).join("/") !==
          "#" + pid + "/" + page))
  )
    return;
  const seq = ++epoch;
  // A user action may replace a poll. A poll must never invalidate a pending reload.
  refreshing = seq;
  try {
    let id = pid,
      nextPage = page;
    if (!light || !id) {
      const list = await api("projects");
      if (seq !== epoch) return;
      nonce = list.nonce;
      desktopEdition = !!list.desktop;
      appBuild = list.build || "";
      release = ["D06", "D07", "D08", "D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(
        list.version,
      )
        ? list.version
        : "D05";
      projects = list.projects;
      let [key, view] = location.hash.slice(1).split("/");
      if(["D25", "D26", "D27", "D28"].includes(release) && location.hash === "#/tour"){
        page="tour";
        pid=null; state=null; sourceFocus=null; pending=false;
        render();return;
      }
      if(["D22","D23", "D24", "D25", "D26", "D27", "D28"].includes(release) && view==="relay"){
        page="relay";
        pid=null;state=null;sourceFocus=null;
        const isReport=["D23","D24", "D25", "D26", "D27", "D28"].includes(release) && /^#\/relay\/(sample|gap|report)$/.test(location.hash);
        if(location.hash!=="#/relay"&&!isReport)history.replaceState(null,"","#/relay");
        render();return
      }
      id = [key, localStorage.getItem("dp.project"), projects[0]?.id].find(
        (k) => projects.some((p) => p.id === k),
      );
      nextPage = nav().some((n) => n[0] === view) ? view : "home";
      if(["plan","advisor","capabilities","workflow","progress","costs","modules","metrics"].includes(nextPage) && key && key!==id) nextPage="home";
      if(nextPage==="plan" && !key && location.hash.split("/")[2]==="edit") nextPage="home";
      if (!id) {
        page = ["plan","advisor","data"].includes(nextPage) ? nextPage : "home";
        state = null;
        pid = null;
        render();
        return;
      }
    }
    const next = await api(
      "state?project=" + id + (light && state ? "&since=" + state.rev : ""),
    );
    if (seq !== epoch || busy) return;
    if (!next.unchanged) {
      if (
        light &&
        (dlg.open ||
          page === "modules" || page === "costs" || page === "progress" || page === "data" || page === "connect" || page === "workflow" || page === "capabilities" || page === "advisor" || (page === "plan" && (!state.plan || location.hash.split("/")[2])) ||
          ["map", "library", "graph", "docs", "versions", "handoff"].includes(
            page,
          ) ||
          $("#quick") === document.activeElement)
      ) {
        pending = true;
        return;
      }
      state = next;
      const [projectKey, , requestedTask, teamTask] = location.hash.slice(1).split("/");
      const isTaskReport = ["D24", "D25", "D26", "D27", "D28"].includes(release) && nextPage==="receipts" && teamTask==="report";
      if(isTaskReport && (projectKey!==id || !getTask(requestedTask) || location.hash.split("/").length!==4)){
        nextPage="home";
        notify(t("找不到对应项目或任务。","Project or task not found."));
      }
      if(nextPage==="handoff"&&(projectKey!==id || (requestedTask && !getTask(requestedTask)) || teamTask!==undefined)){
        nextPage="home";
        notify(t("项目或任务不匹配，未打开交接资料。","Mismatched project or task. Handoff was not opened."));
      }
      sourceFocus =
        ["map", "handoff", "receipts"].includes(nextPage) &&
        projectKey === id &&
        getTask(requestedTask)
          ? { pid: id, task: requestedTask }
          : null;
      pid = id;
      page = nextPage;
      if (!light) {
        localStorage.setItem("dp.project", id);
        history.replaceState(
          null,
          "",
          "#" + id + "/" + page + (sourceFocus ? "/" + sourceFocus.task + (isTaskReport ? "/report" : "") :
            page==="workflow" && projectKey===id && getTask(requestedTask)?"/"+requestedTask:
            page==="capabilities" && ["D19","D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) && requestedTask==="team" ? "/team"+(projectKey===id && getTask(teamTask)?"/"+teamTask:""):
            page==="capabilities" && ["roles","skills","plugins"].includes(requestedTask)?"/"+requestedTask:page==="advisor" && ["demo","compare"].includes(requestedTask)?"/"+requestedTask:page==="plan" && ["new","demo","edit","changes"].includes(requestedTask) ? "/"+requestedTask : ""),
        );
      }
      pending = false;
      render();
    }
    if ($("#conn")) $("#conn").innerHTML = connection();
  } catch (e) {
    if (seq !== epoch) return;
    if ($("#conn")) $("#conn").innerHTML = `<span class="bad">${msg(e)}</span>`;
    if (!light) {
      if (!state)
        $("main").innerHTML = empty(
          msg(e),
          btn("reload", t("重试", "Retry"), "refresh-cw", "soft"),
        );
      else fail(e);
    }
  } finally {
    if (refreshing === seq) refreshing = 0;
  }
}
async function send(op, data, after) {
  if (busy) return;
  busy = true;
  epoch++;
  const project = pid,
    expected_rev = state?.rev;
  let result;
  try {
    const slot = op === "new" ? "projects" : "command";
    const command = { op, data, expected_rev, request: uid() };
    const payload = op === "new" ? data : { project, command };
    try {
      result = await api(slot, payload);
    } catch (e) {
      if (e.message === "OFFLINE" && op !== "new")
        result = await api(slot, payload);
      else throw e;
    }
    if (after) after();
    dlg.close();
    notify(t("已保存到本机", "Saved locally"));
    if (result.project) location.hash = result.project + "/home";
  } catch (e) {
    fail(e);
    if (e.message === "STALE") pending = true;
  } finally {
    busy = false;
    if (!dlg.open) await refresh();
  }
}
function go(view, id = pid) {
  dlg.close();
  document.body.classList.remove("menu");
  if (location.hash === "#" + id + "/" + view) refresh();
  else location.hash = id + "/" + view;
}
window.addEventListener("hashchange", () => {
  dlg.close();
  filter = "all";
  refresh();
  window.scrollTo(0, 0);
});
dlg.addEventListener("close", () => {
  if (pending && !busy) refresh();
});
function connection() {
  if (page==="tour") return `<i></i> ${release} · ${t("示例项目","Sample project")}`;
  if (page==="relay") return `<i></i> ${release} · ${t("隔离案例","Isolated case")}`;
  return `<i></i> ${t("本机服务", "Local server")} · ${esc(appBuild || release)} <span class="navState"> / r${state?.rev || 0}</span>`;
}
const language = () =>
  btn(
    "lang",
    en ? "中文" : "EN",
    "languages",
    "quiet",
    t("切换为英文", "Switch to Chinese"),
  );
function githubLink() {
  const label = t("托特控制台 GitHub 仓库（新标签页打开）", "Thoth Console GitHub repository (opens in a new tab)");
  return `<a class="quiet dpGitHub" href="https://github.com/chenpeter1018-netizen/dev-panorama" target="_blank" rel="noopener noreferrer" aria-label="${label}" title="${label}">${ic("github")}<span>GitHub</span></a>`;
}
function modelSettings() {
  try {
    const {port, model, claude} = JSON.parse(localStorage.getItem("dp.model"));
    if (claude===true && typeof model==="string" && /^claude-[a-zA-Z0-9._-]{1,93}$/.test(model)) return {claude:true,model};
    if (Number.isInteger(port) && port >= 1024 && port <= 65535 && typeof model === "string" &&
        /^[A-Za-z0-9][a-zA-Z0-9._:/-]{0,99}$/.test(model)) return {port, model};
  } catch {}
  return {port:11434,model:""};
}
function modelLabel() {
  return modelSettings().model || t("外部工具 · 复制", "External · copy");
}
function themeButton() {
  const light = document.documentElement.dataset.theme === "light";
  return btn("theme", "", light ? "moon" : "sun", "quiet compact",
    light ? t("切换深色主题","Dark theme") : t("切换浅色主题","Light theme"));
}
function applyTheme(choice) {
  document.documentElement.dataset.theme = choice;
  localStorage.setItem("dp.theme",choice);
  const toggle = $('header [data-a=theme]');
  if (toggle) toggle.outerHTML = themeButton();
}
document.documentElement.dataset.theme = localStorage.getItem("dp.theme") === "light" ? "light" : "dark";
function render() {
  document.documentElement.lang = en ? "en" : "zh-CN";
  const p = state?.project,
    links = nav(),
    current = links.find((x) => x[0] === page);
  document.title =
    (p && !["Dev Panorama","Thoth Console","托特控制台"].includes(p.name) ? p.name + " · " : "") +
    productName() + " · " +
    (appBuild || release);
  const system = new Set(["projects","data"]);
  const sideLink = ([id,icon,label]) => btn("go:"+id, label + (id==="tasks" ? "<small>"+queued().length+"</small>" : ""), icon, page===id ? "sel" : "");
  $("aside").innerHTML =
    logo() +
    (p
      ? `<button class="switch" data-a="go:projects"><span class="projectIcon">${ic("layers")}</span><span class="grow"><b>${esc(p.name)}</b><small>${esc(pid)}</small></span>${ic("chevrons-up-down", 16)}</button>
<nav class="dpProjectNav" aria-label="${t("当前项目","Current project")}"><div class="dpNavTitle">${t("当前项目","CURRENT PROJECT")}</div>${links.filter(([id])=>!system.has(id)).map(sideLink).join("")}</nav>`
      : "") +
    `<nav class="foot dpSystemNav" aria-label="${t("全景台系统","Panorama system")}"><div class="dpNavTitle">${t("全景台系统","PANORAMA SYSTEM")}</div>${p ? links.filter(([id])=>system.has(id)).map(sideLink).join("") : release === "D28" ? btn("dataHome", t("数据与升级","Data & upgrades"),"hard-drive") : ""}${btn("new", t("新建项目", "New project"), "folder-plus")}${["D25", "D26", "D27", "D28"].includes(release) && p ? btn("tour",t("体验示例项目","Try sample project"),"layers","navCase"):""}${relayButton("navCase")}${exampleButton("navCase")}${btn("help", t("使用指南", "Quick guide"), "circle-question-mark")}${release === "D28" ? btn("models",t("设置","Settings"),"settings") : ""}<small id="conn">${connection()}</small></nav>`;
  $("header").innerHTML =
    `<div class="group">${btn("menu", "", "panel-left", "quiet compact", t("菜单", "Menu"))}${p ? '<span class="crumb">' + esc(p.name) + "</span>" + chev() + current[2] : productName()}</div>
    <div class="group">
      ${release === "D28" ? btn("models",`<span>${t("模型与工具","Models & tools")}</span><small id="dpModelLabel">${esc(modelLabel())}</small>`,"bot","dpModels soft",t("模型与工具","Models & tools")) : ""}
      ${release === "D28" ? themeButton() : ""}
      ${btn("reload", "", "refresh-cw", "quiet", t("刷新", "Refresh"))}
      ${language()}${githubLink()}
      ${p ? btn("capture", t("记想法", "Idea"), "plus", "primary") : ""}
    </div>`;
  $("main").innerHTML = page === "tour" ? '<div id="sampleTour"></div>' :
    ["plan","advisor","relay","data"].includes(page) ? knowledgeShell() :
    !p && ["D25", "D26", "D27", "D28"].includes(release) ? welcome() : !p
    ? `<div class="start"><div class="hero"><div>${tag(productName() + " · " + release, "teal")}</div><h1>${t("建立第一个项目", "Start your first project")}</h1><p class="subtitle">${t("先写下想做的事。项目记忆保存在你的电脑里，随时可以连接 Git 仓库。", "Start with your goal. Keep project memory on this computer and link Git when ready.")}</p></div><div class="card stack">${["D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? btn("guide:start", t("从 AI 工具开工", "Start in an AI tool"), "square-terminal", "soft") : ""}${relayButton()}${exampleButton()}${newForm()}<div class="alert"></div></div></div>`
    : {
        home,
        tasks,
        log: activity,
        progress: knowledgeShell,
        costs: knowledgeShell,
        metrics: knowledgeShell,
        modules: knowledgeShell,
        workflow: knowledgeShell,
        capabilities: knowledgeShell,
        receipts: knowledgeShell,
        handoff: knowledgeShell,
        versions: knowledgeShell,
        docs: knowledgeShell,
        doctor: knowledgeShell,
        library: knowledgeShell,
        graph: knowledgeShell,
        map: () =>
          `<div id="sourceMap">${mut(t("正在检查源码索引…", "Checking the source index…"))}</div>`,
        team,
        projects: spaces,
        resources,
        connect,
      }[page]();
  if (["D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) && !$("#projectStyle")) {
    const link = document.createElement("link");
    link.id = "projectStyle";
    link.rel = "stylesheet";
    link.href = "/project.css";
    document.head.append(link);
  }
  if (page==="tour") {
    PanoramaTour.mount($("#sampleTour"),en,projects.length>0);
    return;
  }
  PanoramaTour.clear();
  if (p && page === "connect") initConnect();
  if (p && page === "map") loadSourceMap();
  if (
    ["plan","advisor","relay","data"].includes(page) || p &&
    ["metrics", "modules", "costs", "progress", "library", "graph", "docs", "doctor", "versions", "handoff", "receipts","capabilities","workflow"].includes(page)
  )
    loadKnowledge();
}
let relatedTarget;
function followRelation(view, key) {
  relatedTarget = { project: pid, view, key };
  go(view);
}
function takeRelation(view) {
  const key =
    relatedTarget?.project === pid && relatedTarget.view === view
      ? relatedTarget.key
      : null;
  relatedTarget = null;
  return key;
}
function knowledgeShell() {
  return '<div id="knowledgeHost"></div>';
}
async function loadKnowledge() {
  const host = $("#knowledgeHost"),
    view = page,
    project = pid;
  try {
    const mod =
      view === "metrics" ? await import("./metrics.js") : ["modules","costs"].includes(view) ? await import("./records.js") : view === "progress" ? await import("./progress.js") : view === "data" ? await import("./data.js") : view === "relay" ? await import("./relay.js") : view === "workflow" ? await import("./workflow.js") : view === "capabilities" ? await import("./capabilities.js") : view === "advisor" ? await import("./advisor.js") : view === "plan" ? await import("./planning.js") : view === "receipts"
        ? await import("./receipts.js")
        : view === "handoff"
        ? await import("./handoff.js")
        : view === "versions"
          ? await import("./versions.js")
          : ["docs", "doctor"].includes(view)
            ? await import("./project.js")
            : view === "graph"
              ? await import("./relations.js")
              : await import("./library.js");
    if (host?.isConnected) await mod.mount(host, project, takeRelation(view));
  } catch (e) {
    if (host?.isConnected) host.textContent = msg(e);
  }
}
async function openGuide(mode, task) {
  const p = pid;
  try {
    const { show } = await import("./guide.js");
    if (pid === p) show(mode, task);
  } catch (e) {
    fail(e);
  }
}
function guideButtons() {
  return ["D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
    ? actions(
        btn(
          "guide:start",
          t("首次开发", "Start with AI"),
          "square-terminal",
          "glass",
        ),
        btn(
          ["D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? "go:handoff" : "guide:switch",
          t("换工具继续", "Switch AI tools"),
          "git-compare-arrows",
          "glass",
        ),
        btn(
          "guide:rules",
          t("自动记账", "Auto logging"),
          "notebook-pen",
          "glass",
        ),
      )
    : btn("go:team", t("交接中心", "Handoffs"), "git-compare-arrows", "glass");
}
async function loadSourceMap() {
  const host = $("#sourceMap");
  if (!$("#mapStyle")) {
    const link = document.createElement("link");
    link.id = "mapStyle";
    link.rel = "stylesheet";
    link.href = "/source.css";
    document.head.append(link);
  }
  try {
    const { mount } = await import("./source.js");
    if (host?.isConnected)
      mount(
        host,
        pid,
        sourceFocus?.pid === pid ? sourceFocus.task : null,
        takeRelation("map"),
      );
  } catch (e) {
    if (host?.isConnected) host.textContent = msg(e);
  }
}

function composer() {
  return `<form id="compose" class="group composer">${ic("lightbulb", 20)}<input autocomplete="off" id="quick" name="title" maxlength="500" required value="${esc(drafts.get(pid))}" aria-label="${t("想法或任务", "Idea or task")}" placeholder="${t("记下灵感，或直接加入任务队列…", "Capture an idea or queue a task…")}"><button class="quiet" type="submit" value="idea.capture">${t("存为想法", "Save idea")}</button><button class="soft" type="submit" value="task.queue">${ic("list-ordered", 16)}${t("加入队列", "Queue task")}</button></form>`;
}
function timeline(events, short = false) {
  return events
    .map(
      (e) =>
        `<div class="group event"><div class="evicon">${ic(e.op === "turn.record" ? "message-square-text" : e.op === "idea.capture" ? "lightbulb" : e.op.startsWith("run") ? "git-commit-horizontal" : e.op === "session.register" ? "bot" : "activity", 16)}</div><div class="grow"><b>${h(ops[e.op] || e.op)} ${e.task ? btn("task:" + e.task, e.task, "", "link") : ""}</b><span class="preview">${esc(e.note)}</span><p>${esc(actor(e.actor))} ${!short && e.actor.startsWith("S-") ? " · " + esc(e.actor) : ""}${!short && e.run ? " · " + esc(e.run) : ""}</p></div><small class="stamp">${stamp(e.created)}${short ? "" : " · r" + e.rev}</small></div>`,
    )
    .join("");
}
function queueRows(list, controls = false) {
  return (
    list
      .map(
        (q, i) =>
          `<div class="lineitem group"><span class="order">${String(i + 1).padStart(2, "0")}</span><button class="text grow" data-a="task:${q.id}">${esc(q.title)}<small>${q.id}${owner(q) ? " · " + esc(actor(owner(q))) : ""}</small></button>${badge(q)}${controls ? '<div class="group">' + (i ? btn("up:" + q.id, "", "arrow-up", "quiet", t("上移", "Move up")) : "") + (i < list.length - 1 ? btn("down:" + q.id, "", "arrow-down", "quiet", t("下移", "Move down")) : "") + "</div>" : btn("task:" + q.id, "", "chevron-right", "quiet", t("查看任务", "View task"))}</div>`,
      )
      .join("") || empty(t("当前没有任务", "No tasks here"))
  );
}
const ideaRows = (list) =>
  list
    .map(
      (i) =>
        `<div class="lineitem group">${ic("lightbulb", 17)}<div class="grow">${esc(i.title)}</div>${["D16","D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)?btn("consult:"+i.id,t("策划","Plan"),"bot","link"):""}${btn("queue:" + i.id, t("排队", "Queue"), "arrow-right", "link")}</div>`,
    )
    .join("") ||
  empty(
    t("灵感随时记，确认后再排队。", "Save ideas here before scheduling them."),
  );
const more = (view) =>
  btn("go:" + view, t("查看全部", "View all") + chev(), "", "link");
const stats = () =>
  `<div class="stategrid">${[
    [t("待执行", "Queued"), queued().length, "tasks"],
    [t("待整理想法", "Ideas"), ideas().length, "tasks"],
    [
      t("已完成", "Done"),
      state.tasks.filter((q) => q.status === "accepted").length,
      "tasks",
    ],
  ]
    .map(([a, n, to]) => `<button data-a="go:${to}"><b>${n}</b>${a}</button>`)
    .join("")}</div>`;
function flowHint(){
  if(!["D20","D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release))return "";
  const f=state.workflow,step=f?.steps[f.index];
  const text=step?`${f.index+1}/${f.steps.length} · ${step.title}${f.pause?t(" · 暂停"," · Paused"):""}`:f?t("工作流已完成","Workflow complete"):t("编排工作流","Plan workflow");
  return btn("go:workflow",esc(text),"workflow","quiet");
}
function home() {
  const p = state.project,
    q =
      active().find((x) => x.status !== "running") ||
      active()[0] ||
      queued()[0],
    point = q && getPoint(q);
  const recent = state.events.find((e) =>
    ["turn.record", "turn.auto", "turn.resolve"].includes(e.op),
  );
  const plan =
    q?.status === "queued" && !q.grant_to
      ? state.events.find((e) => e.op === "turn.record" && e.task === q.id)
      : null;
  const focus = q
    ? `<div class="group wrap status">${badge(q)}<small>${q.id} ${owner(q) ? " · " + esc(actor(owner(q))) : ""}</small></div>${title(q.title)}<p class="lead">${esc(point?.next || point?.note || plan?.note || { queued: q.grant_to ? t("等待指定会话认领。", "Waiting for the assigned session.") : t("排队只代表计划。选定会话和目录后，工具才能认领。", "Scheduling only. Choose a session and scope before a claim."), running: t("已认领，等待首次进度记录。", "Claimed. Awaiting a checkpoint."), interrupted: t("上一会话没有留下检查点，请人工复核。", "No checkpoint. Review the files first.") }[q.status])}</p>${btn("task:" + q.id, t("查看任务", "Open task"), "arrow-up-right", "soft")}`
    : empty(
        t("还没有待办，先写下一个小目标。", "Add a small goal to get started."),
        btn("addtask", t("添加任务", "Add a task"), "plus", "soft"),
      );
  return `<section class="hero"><div class="group wrap">${tag(p.root ? t("Git 已绑定", "Git linked") : t("本地项目", "Local project"), "teal")}<span class="branch">${ic("git-branch", 14)} ${esc(p.id)}</span></div><h1>${esc(p.name)}</h1><p class="subtitle">${esc(p.vision || t("从一个想法到一次交付，每一步都能回看。", "Trace each step from idea to delivery."))}</p><div class="meter"><span>${t("执行中", "Running")} <b>${active().filter((q) => q.status === "running").length}</b></span><span>${t("待接手", "On hold")} <b>${active().filter((q) => q.status === "interrupted").length}</b></span><span>${t("待验收", "Review")} <b>${active().filter((q) => q.status === "review").length}</b></span></div>${guideButtons()}</section>
${["D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? `<div class="projectJump">${flowHint()}${["D14","D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? btn("go:plan",state.plan?t("立项方案","Project plan"):t("补录方案","Add project plan"),"compass","quiet"):""}${["D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? btn("go:receipts", t("执行回执", "Receipts"), "activity", "quiet") : ""}${["D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? btn("go:versions", t("版本演进", "Versions"), "git-branch", "quiet") : ""}${btn("go:docs", t("架构文档与 README", "Architecture & README"), "book-open", "quiet")}${btn("go:doctor", t("接入与运行健康", "Client health"), "activity", "quiet")}</div>` : ""}${composer()}${gaps(true)}<div class="columns"><div class="stack">${card("compass", t("当前关注", "Focus"), focus, btn("go:team", t("AI 团队", "AI team") + chev(), "", "link"), "now")}
${card("list-ordered", t("任务队列", "Queue") + " · " + queued().length, queueRows(queued().slice(0, 4)), more("tasks"))}
${card("lightbulb", t("想法收件箱", "Ideas"), ideaRows(ideas().slice(0, 3)), more("tasks"))}</div>
<div class="stack">${card("chart-column", t("项目进度", "Progress"), stats(), release === "D28" ? btn("go:progress",t("问进度","Ask AI"),"bot","link") : "")}
${recent ? card("messages-square", h(ops[recent.op]), `<div class="inline-note"><span class="lead">${esc(recent.note)}</span><small class="headnote">${esc(actor(recent.actor))} · ${stamp(recent.created)}</small></div>`) : ""}
${card("history", t("最近动态", "Recent activity"), timeline(state.events.filter((e) => e !== recent).slice(0, 3), true), more("log"))}</div></div>`;
}
function tasks() {
  let done = state.tasks.filter((q) => q.status === "accepted");
  return (
    heading(
      t("任务与想法", "Tasks & ideas"),
      t(
        "排队不会启动 Agent。用箭头调整顺序，点击任务查看授权和进度。",
        "Queuing never starts an agent. Move tasks with arrows or open one for details.",
      ),
      btn("addtask", t("添加任务", "Add task"), "plus", "primary"),
    ) +
    composer() +
    `<div class="columns"><div class="stack">${active().length ? card("activity", t("执行与交接", "Active & handoff"), queueRows(active())) : ""}${card("list-ordered", t("队列", "Queue") + " · " + queued().length, queueRows(queued(), true))}${done.length ? card("circle-check", t("已完成", "Completed") + " · " + done.length, queueRows(done)) : ""}</div>${card("lightbulb", t("想法收件箱", "Ideas") + " · " + ideas().length, ideaRows(ideas()))}</div>`
  );
}
function team() {
  const people = state.sessions
    .map(
      (s) =>
        `<div class="lineitem"><div class="group">${ic("bot")}<b class="grow">${esc(s.platform)} · ${esc(s.agent)}</b>${tag(s.archived?t("历史会话","Archived"):t("自报", "Self-reported"))}</div><div class="headnote">${mut(t("手动摘要 · 保存进度时自动补记", "Manual notes · progress summaries on save"))}</div><p>${esc(s.model || t("未填写模型", "No model"))} · ${stamp(s.registered)}</p><small>${esc(s.id)}${s.ref ? " · " + esc(s.ref) : ""}</small></div>`,
    )
    .join("");
  const granted = state.tasks.filter((q) => q.grant_to);
  return (
    heading(
      t("AI 团队与交接", "Team & handoffs"),
      t(
        "按平台和会话区分工作记录。会话登记只说明来源，不能证明工具在线。",
        "Separate sessions by platform. Registration does not imply a live connection.",
      ),
      actions(
        ["D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
          ? btn(
              "go:handoff",
              t("AI 接手中心", "AI handoff"),
              "git-compare-arrows",
              "soft",
            )
          : "",
        ["D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? btn("go:receipts",t("执行回执","Receipts"),"activity","soft") : "",
        exampleButton(),
        btn("help", t("CLI 指南", "CLI guide"), "square-terminal", "quiet"),
        ["D07", "D08", "D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
          ? btn("go:connect", t("工具接入", "Integrations"), "cable", "primary")
          : "",
      ),
    ) +
    gaps() +
    `<div class="columns"><div class="stack">${card("git-compare-arrows", t("交接与验收", "Handoffs & review"), queueRows(active().filter((q) => !q.grant_to)), more("tasks"))}${card("shield-check", t("已授权待认领", "Granted claims"), granted.length ? queueRows(granted) : empty(t("没有待认领授权。", "No pending grants.")))}${card("git-branch", t("工作区", "Workspace"), state.project.root ? `<code>${esc(state.project.root)}</code><p>${t("在授权目录内检查 Git 版本、暂存区和未忽略的文件。不会修改源码或停止外部程序。", "Checks HEAD, index and non-ignored files in scope. Does not edit source or stop external tools.")}</p>` : binding())}</div>${card("users-round", t("已登记会话", "Sessions") + " · " + state.sessions.length, people || empty(t("还没有会话。先通过 CLI 登记。", "Register a session with the CLI.")))}</div>`
  );
}
function activity() {
  return (
    heading(
      t("开发记录", "Activity"),
      t(
        "按写入顺序记录操作和主动提交的摘要。对话原文不会自动采集。",
        "Actions and submitted summaries, in order. No automatic transcript capture.",
      ),
    ) +
    card(
      "history",
      t("项目时间线", "Project timeline") + " · " + state.rev,
      timeline(state.events),
      tag("SQLite · " + pid, "teal"),
      "dialoglog",
    )
  );
}
function spaces() {
  return (
    heading(
      t("项目空间", "Projects"),
      t(
        "每个项目使用独立的本地数据库。",
        "Each project has a separate local database.",
      ),
      actions(["D14","D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)?btn("planNew",t("从一句话立项","Plan a project"),"compass","soft"):"",
        btn("new", t("新建项目", "Create project"), "folder-plus", "primary")),
    ) +
    `<div class="projectGrid">${projects.map((p) => `<section class="card stack tile"><span class="projectIcon">${ic("layers")}</span><h2>${esc(p.name)}</h2><small>${esc(p.id)} · ${p.root ? "Git" : t("未绑定仓库", "No repository")}</small><p>${esc(p.vision)}</p>${btn("switch:" + p.id, p.id === pid ? t("当前项目", "Current project") : t("进入项目", "Open project"), "arrow-right", "outline")}</section>`).join("")}</div>`
  );
}
const envs = () => ({
  all: t("全部", "All"),
  local: t("本地", "Local"),
  test: t("测试", "Test"),
  prod: t("生产", "Production"),
  shared: t("通用", "Shared"),
});
const kinds = () => ({
  link: t("网址", "URL"),
  variable: t("环境变量名", "Variable name"),
  path: t("相对路径", "Relative path"),
});
function resources() {
  const list = state.resources.filter(
    (v) => filter === "all" || v.env === filter,
  );
  return (
    heading(
      t("资源导航", "Resources"),
      t(
        "保存控制台、参考项目和配置位置。请勿填写密码、密钥值或签名链接。",
        "Store references only. Never enter passwords, secret values or signed URLs.",
      ),
      btn("resource", t("添加资源", "Add resource"), "plus", "primary"),
    ) +
    `<div class="tabs">${Object.entries(envs())
      .map(([key, v]) =>
        btn("filter:" + key, v, "", key === filter ? "sel" : ""),
      )
      .join("")}</div>` +
    card(
      "library",
      t("资源目录", "Directory") + " · " + list.length,
      list
        .map(
          (r) =>
            `<div class="lineitem group">${ic({ link: "link", path: "file", variable: "key-round" }[r.kind])}<div class="grow">${esc(r.name)}<small>${kinds()[r.kind]} · ${r.kind === "link" ? `<a href="${esc(r.location)}" rel="noopener noreferrer" target="_blank">${esc(r.location)} ${ic("external-link", 13)}</a>` : esc(r.location)}</small></div>${tag(envs()[r.env], "blue")}</div>`,
        )
        .join("") ||
        empty(t("还没有此环境的资源。", "No references for this environment.")),
    )
  );
}

const input = (label, name, placeholder = "", max = 160, optional = false) =>
  `<label>${label}<input name="${name}" maxlength="${max}" placeholder="${esc(placeholder)}" autocomplete="off" ${optional ? "" : "required"}></label>`;
const textarea = (label, name, placeholder = "") =>
  `<label>${label}<textarea name="${name}" rows="3" maxlength="800" required placeholder="${esc(placeholder)}"></textarea></label>`;
const select = (label, name, options) =>
  `<label>${label}<select required name="${name}">${Object.entries(options)
    .map(([id, label]) => `<option value="${id}">${esc(label)}</option>`)
    .join("")}</select></label>`;
const form = (op, body, ok, task = "") =>
  `<form class="stack" data-op="${op}" data-task="${task}">${body}<footer class="group"><button type="submit" ${op === "new" && release === "D28" ? "disabled" : ""} class="primary">${ok}</button></footer></form>`;
function enableButton(current = false) {
  return ["D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
    ? `<div class="guideState stack tight">${btn("enable:" + (current ? "here" : "folder"), current ? t("为当前项目启用", "Enable for this project") : t("选择文件夹并启用", "Enable a project folder"), "folder-plus", "soft")}<small>${t("选择根目录后自动建档，追加项目规则，安装项目 Skill，并在 Windows 创建快捷方式。", "Selecting a root adds project rules and Skills, keeps existing instructions and creates a Windows desktop launcher.")}${["D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? t(" 同时生成架构文档与 README，自动更新受管段，保留已有手写文件。", " Also generates architecture and README files, keeps managed sections current and preserves existing documents.") : ""}</small></div>`
    : "";
}
async function enableProject(current) {
  if (busy) return;
  busy = true;
  epoch++;
  try {
    const result = await api("enable", {
      project: current ? pid : null,
      ...(["D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
        ? { language: en ? "en" : "zh" }
        : {}),
    });
    dlg.close();
    filter = "all";
    pending = false;
    history.pushState(null, "", "#" + result.project + "/home");
    window.scrollTo(0, 0);
    busy = false;
    await refresh();
    if (pid !== result.project) return;
    const shortcut =
      {
        created: t("已创建", "Created"),
        present: t("已存在", "Present"),
        "windows-only": t("仅 Windows", "Windows only"),
        "name-conflict": t("同名快捷方式已保留", "Existing shortcut kept"),
      }[result.desktop] ||
      t("创建失败，可使用 open 命令", "Failed. Use open instead.");
    popup(
      t("全景台已启用", "Panorama enabled"),
      `<div class="guideState"><b>${esc(state.project.name)}</b><p>${t("桌面快捷方式", "Desktop launcher")} · ${shortcut}</p><small>${t("更新文件", "Files updated")} · ${result.files.length} · ${result.git ? t("已连接 Git", "Git linked") : t("未连接 Git，可先规划", "Plan now, link Git later")}</small></div>${["D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? btn("go:docs", result.documents?.warning ? t("文档未更新，查看原因", "Documents pending. Inspect") : t("查看架构文档与 README", "View architecture & README"), "book-open", "soft") : ""}${result.review.length ? mut(t("请复核原规则或已保留的 Skill", "Review existing rules or Skills") + " · " + esc(result.review.join(", "))) : ""}${mut(t("在该目录打开新的 AI 会话，先确认工具读到了项目规则。当前页面会显示登记、执行和漏记提醒。", "Start a fresh AI session in this folder. Verify the rules were loaded. Registration, work and missing summaries appear here."))}${btn("guide:start", t("生成开工提示词", "Create start prompt"), "square-terminal", "primary")}`,
    );
  } catch (e) {
    if (e.message !== "CANCELLED") fail(e);
  } finally {
    busy = false;
  }
}
function welcome() {
  return `<div class="start dpStart">
    <section class="dpIntro">
      <div class="dpPill">${ic("layers",15)} ${productName()} · ${release}</div>
      <h1>${t("从一个想法，到团队接手","From first idea to AI handoff")}</h1>
      <p>${t("用光屿预约试一遍。从灵感排队到跨工具接手，全程使用示例数据。","Try Luma Booking. Queue an idea and hand it off between tools with sample data.")}</p>
      <div class="dpActions">${btn("tour", t("体验示例项目","Try sample project"), "arrow-right", "primary")}<small>${t("无需模型或 Git","No AI or Git required")}</small></div>
    </section>
    ${desktopEdition?`<section class="dpDesktop">
      <div><b>${ic("hard-drive",17)} Windows · ${t("桌面版已启动","Desktop running")}</b>
      <p>${t("关网页后服务仍在运行。右键托盘图标可创建快捷方式、检查启动环境或退出。","The app keeps running when the browser closes. Right-click the tray icon for a shortcut, diagnostics or quit.")}</p></div>
      ${btn("dataHome",t("检查更新与迁移","Updates & migration"),"folder-open","soft")}
    </section>`:""}
    <h2>${t("建立自己的项目","Start your own project")}</h2>
    <div class="dpChoices">
      <section class="card">${ic("compass",23)}<h3>${t("我有一个想法","I have an idea")}</h3>
      <p>${t("先预览目标、准备条件和任务，确认之后再建档。","Preview goals, requirements and tasks before creating a project.")}</p>
      <div class="dpActions">${btn("planNew",t("从一句话开始立项","Plan from one idea"),"","primary")}${btn("consult",t("与 AI 策划师讨论","AI planner"),"bot","quiet")}</div></section>
      <section class="card">${ic("folder-plus",23)}<h3>${t("我有项目文件夹","I have a project folder")}</h3>
      <p>${t("选择可信根目录后会写入项目规则、Skill 和文档，并在 Windows 添加桌面快捷方式。","Choose a trusted folder to add rules, Skills, docs and a Windows desktop shortcut.")}</p>
      <div class="dpActions">${btn("enable:folder",t("选择文件夹并启用","Enable a project folder"),"","soft")}${btn("guide:start",t("从 AI 工具开工","Start in an AI tool"),"square-terminal","quiet")}</div></section>
    </div>
    <div class="dpExtras">${!desktopEdition&&["D26","D27", "D28"].includes(release)?btn("dataHome",t("从旧版或备份恢复","Import from an older version or backup"),"hard-drive","soft"):""}${relayButton("quiet")}${exampleButton("quiet")}</div>
    <section class="card"><h3>${t("快速建档","Quick setup")}</h3>${quickProjectForm()}<div class="alert"></div></section>
  </div>`;
}
function newForm() {
  return (
    (["D14","D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? `<div class="stack tight">${["D16","D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)?btn("consult",t("与 AI 策划师讨论","Discuss with AI planner"),"bot","soft"):""}${btn("planNew",t("从一句话开始立项","Plan from one idea"),"compass","primary")}
      <small>${t("先预览方案，再选择要排队的任务。也可以使用下方的快速建档。","Review a plan and choose tasks, or use quick setup below.")}</small></div>` : "") +
    quickProjectForm() + (release === "D28" ? `<details class="dpExisting"><summary>${t("已有项目？按目录直接接入","Already have a project? Connect its folder")}</summary>${enableButton()}</details>` : enableButton())
  );
}
function projectFolder(selection) {
  return `<div class="dpFolder stack tight">
    <b>${t("项目文件夹 · 必选", "Project folder · required")}</b>
    <output>${esc(selection?.label || t("尚未选择", "No folder selected"))}</output>
    <button type="button" class="soft" data-pick-folder>${ic("folder-plus")}${selection ? t("更换文件夹", "Change folder") : t("选择项目文件夹", "Choose project folder")}</button>
    <small>${t("确认创建后在此目录写入规则、Skill、README 与架构文档，并在 Windows 创建快捷方式。仅选择可信目录。", "Creating adds rules, Skills, README and architecture documents here, plus a Windows shortcut. Choose a trusted folder.")}</small>
  </div>`;
}
async function pickProjectFolder(button) {
  button.disabled = true;
  try {
    const selection = await api("select-folder", {});
    if (!button.isConnected) return;
    const box = button.closest(".dpFolder");
    box.querySelector("output").textContent = selection.label;
    button.textContent = t("更换文件夹", "Change folder");
    return selection;
  } finally {
    button.disabled = false;
  }
}
function quickProjectForm() {
  return (
    form(
      "new",
      input(
        t("项目名称", "Project name"),
        "name",
        t("例如 我的预约网站", "My booking site"),
        80,
      ) +
        input(
          t(
            "项目标识 · 小写英文、数字或短横线",
            "Project ID · lowercase letters, digits or -",
          ),
          "id",
          "my-project",
          48,
        ) +
        input(
          t("一句话理念（选填）", "One-line vision (optional)"),
          "vision",
          t("帮谁解决什么问题？", "Who is it for and why?"),
          300,
          true,
        ) +
        (release === "D28" ? projectFolder() : ""),
      release === "D28" ? t("创建项目并启用", "Create & enable") : t("创建项目", "Create project"),
    )
  );
}
function binding() {
  if (["D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release))
    return (
      enableButton(true) +
      mut(
        t(
          "也可在全景台安装目录中运行，替换项目根目录。",
          "Or run in the app folder with your project root.",
        ),
      ) +
      `<pre>${appCommand(true)} -p ${pid} enable --root "&lt;${t("项目根目录", "project root")}&gt;"</pre>`
    );
  return `<p>${t("在全景台安装目录中运行，替换最后的仓库路径。绑定仅执行一次。", "Run from the app folder. Replace the final path with your Git root. Binding is one-time.")}</p><pre>${appCommand()} -p ${pid} bind --root "&lt;Git ${t("项目目录", "root")}&gt;"</pre>`;
}
function help() {
  popup(
    t("使用指南", "Quick guide"),
    `<p>${t("① 从首页记录想法或直接排队。个人待办可以填写结果后手动完成。", "① Save an idea or queue a task. Finish personal to-dos manually with a result.")}</p>${
      pid
        ? `<div><strong>${t("② 连接本地 Git 仓库", "② Connect a Git repository")}</strong>${state.project.root ? "<p>" + esc(state.project.root) + "</p>" : binding()}</div>
<div><strong>${t("③ 为每个工具会话登记独立身份", "③ Register each tool session")}</strong><p>${t("在全景台安装目录运行。将示例平台、角色与会话代号换成真实值。", "Run from the app directory. Replace the platform, role and unique profile.")}</p><pre>${appCommand()} -p ${pid} -s work01 register --platform Codex --agent developer</pre></div><div><strong>${t("④ 授权与检查", "④ Grant and check")}</strong><p>${t("在队列打开任务，选择会话并授权一个具体目录。让对应工具先读任务，再检查能否认领。", "Open the task and grant a specific scope. Read its context and run preflight first.")}</p><pre>${appCommand()} -p ${pid} context T-001
${appCommand()} -p ${pid} -s work01 preflight T-001</pre></div>`
        : ""
    }
<p>${t("登记后，使用 CLI 或 MCP 认领、记录进展和交接。工具接入与单轮事件记录见 D07.md。", "After registration, use the CLI or MCP to claim, report and hand off work. See D07.md for setup and one-turn observation.")}</p>`,
    true,
  );
}
function taskView(id) {
  const q = getTask(id);
  if (!q) return;
  const point = getPoint(q),
    blocks = [],
    actions = [];
  const criterion = state.planCriteria?.[q.id] || state.plan?.tasks.find(x=>x.task===q.id)?.accept;
  if (criterion) blocks.push(`<div class="inline-note"><b>${t("立项验收条件","Acceptance criteria")}</b><p>${esc(criterion)}</p>${btn("go:plan",t("查看立项方案","View plan"),"compass","link")}</div>`);
  const button = (op, name, cls = "outline") =>
    actions.push(btn(op + ":" + id, name, "", cls));
  if (["D24", "D25", "D26", "D27", "D28"].includes(release)) button("taskReport",t("协作报告","Task report"),"soft");
  const stage=q.workflow_step;
  if(stage){
    blocks.push(`<div class="inline-note"><b>${t("工作流步骤","Workflow step")} ${stage.number} · ${esc(stage.title)}</b><p>${esc(loc(stage.role_name))} · ${esc(stage.client)}${stage.paused?t(" · 已暂停"," · Paused"):""}</p>${[["输入","Input","inputs"],["交付物","Deliverable","deliverable"],["检查标准","Checks","checks"],["接手条件","Handoff","handoff"]].map(([z,e,k])=>`<p>${t(z,e)} · ${esc(stage[k])}</p>`).join("")}${btn("go:workflow",t("查看工作流","View workflow"),"workflow","link")}</div>`)
  }
  if (q.grant_to) {
    blocks.push(
      `<p>${t("等待认领", "Waiting for")} · ${esc(actor(q.grant_to))} · ${q.grant_to}</p>`,
    );
    button("task.revoke", t("撤回授权", "Revoke grant"));
  }
  if (!stage?.paused && q.status === "queued" && !q.grant_to)
    button("task.finish", t("手动完成", "Finish manually"));
  if (!stage?.paused && stage?.role_id!=="@owner" && ["queued", "interrupted"].includes(q.status) && !q.grant_to) {
    if (!state.project.root) blocks.push(binding());
    else if (!state.sessions.some(s=>!s.archived))
      blocks.push(
        btn(
          "help",
          t("先登记工具会话", "Register a tool session"),
          "square-terminal",
          "soft",
        ),
      );
    else if (q.status === "queued" || point)
      button(
        "task.grant",
        q.status === "queued"
          ? t("指定会话并授权", "Grant a session")
          : t("授权接手", "Grant handoff"),
        "primary",
      );
    if (q.status === "interrupted")
      button("task.recheck", t("人工复核工作区", "Review workspace"));
  }
  if (q.status === "running")
    button("task.hold", t("暂停并保留范围", "Pause and reserve"));
  if (!stage?.paused && q.status === "review") {
    button("task.return", t("退回修改", "Return"));
    button("task.accept", t("验收此版本", "Accept candidate"), "primary");
  }
  if (["D08", "D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release))
    button("mapTask", t("定位源码", "Locate code"), "soft");
  if(["D19","D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)) button("taskTeam", t("推荐团队", "Suggest team"), "soft");
  if (["D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)) {
    if (["D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)) button("receipts", t("执行回执", "Receipts"), "soft");
    button("taskGraph", t("查看关联", "View connections"), "soft");
    if (q.status === "running")
      button("wrapup", t("原工具交接", "Hand off"), "soft");
    button("transfer", t("换工具继续", "Switch AI tools"), "soft");
  }
  const r = state.runs.find((x) => x.id === q.run);
  const details = `<div>${title(q.title)}<div class="group wrap headnote">${badge(q)}${q.scope ? "<code>" + esc(q.scope) + "</code>" : ""}</div></div>${r ? `<div class="inline-note">${esc(actor(r.session))}<small>${r.session} · ${r.id}</small></div>` : ""}
${point ? `<div class="stack tight"><strong>${t("最后检查点", "Latest checkpoint")} · ${point.id}</strong><p>${esc(point.note)}</p><p>${t("上报检查", "Reported checks")} · ${esc(point.checks)}</p><p>${t("下一步", "Next")} · ${esc(point.next || "—")}</p><small>${esc(actor(point.actor))} · Git ${point.snapshot.head.slice(0, 9)} · ${point.snapshot.files} ${t("个文件", "files")} · ${point.snapshot.digest.slice(0, 12)}</small></div>` : ""}
${blocks.join("")}${inspectionBox(q)}<div class="group wrap">${actions.join("")}</div><div><small>${t("复制给下个工具，在全景台目录读取上下文", "Share this context command with the next tool")}</small><pre>${appCommand()} -p ${pid} context ${q.id}</pre>${btn("copy:" + q.id, t("复制命令", "Copy command"), "copy", "link")}</div>${promptPanel(q)}${historyPanel(q)}<section class="dialoglog">${timeline(state.events.filter((e) => e.task === id))}</section>`;
  popup(id, details, true);
}
function decision(op, id) {
  const q = getTask(id);
  const hints = {
    "task.accept": t(
      "验收当前检查点，不会触发发布。",
      "Accept this checkpoint. Nothing will be published.",
    ),
    "task.revoke": t(
      "撤回当前会话的认领资格。",
      "Revoke this session’s claim grant.",
    ),
    "task.hold": t(
      "暂停会让当前会话失去上报资格，仍保留目录占用。请自行确认外部工具已停下。",
      "Pause reporting and reserve the scope. Check that external tools have stopped.",
    ),
    "task.finish": t(
      "作为用户记下完成结果。此操作不代表 Agent 执行或测试通过。",
      "Record your result as owner. No agent or test is implied.",
    ),
    "task.recheck": t(
      "仅在确认外部写入停止，并已核对变更后提交。将以当前文件重新建立交接基线，保留历史。",
      "Confirm writes have stopped and review the changes first. This records a new baseline without erasing history.",
    ),
    "task.grant": t(
      "仅允许指定会话认领该任务。请核对范围，工具不会自动启动。",
      "Grant one session a task claim. Review the scope. No tool starts automatically.",
    ),
    "task.return": t(
      "当前候选退回到待接手状态。",
      "Return this candidate for a new handoff.",
    ),
  };
  let fields = title(q.title) + `<p>${hints[op]}</p>`;
  if (op === "task.grant") {
    fields += select(
      t("工具会话（平台自报）", "Session (self-reported)"),
      "session",
      Object.fromEntries([
        ["", t("请选择会话", "Select a session")],
        ...state.sessions.filter(s=>!s.archived).map((s) => [s.id, actor(s.id) + " · " + s.id]),
      ]),
    );
    fields +=
      q.status === "queued"
        ? input(
            t(
              "单个目录或文件 · 项目相对路径",
              "One project-relative directory or file",
            ),
            "scope",
            "src",
            240,
          )
        : "<code>" + esc(q.scope) + "</code>";
  } else if (!["task.accept", "task.revoke"].includes(op)) {
    fields += textarea(
      op === "task.finish" ? t("完成结果", "Result") : t("说明", "Note"),
      "note",
    );
    if (op === "task.recheck")
      fields +=
        input(t("实际检查结果", "Checks"), "checks") +
        input(t("下一步", "Next step"), "next");
  }
  if (q.checkpoint) fields += mut(q.checkpoint + " · " + esc(q.scope));
  const review =
    release !== "D05" &&
    (op === "task.recheck" ||
      op === "task.accept" ||
      (op === "task.grant" && q.status === "interrupted"));
  if (review) fields += inspectionBox(q);
  popup(
    h(ops[op]),
    form(op, fields, t("确认", "Confirm"), id) +
      btn("task:" + id, t("返回任务", "Back to task"), "arrow-left", "quiet"),
  );
  if (review) inspectTask(id);
}
document.addEventListener("input", (e) => {
  if (e.target.id === "quick") drafts.set(pid, e.target.value);
});
document.addEventListener("submit", (e) => {
  e.preventDefault();
  const f = e.target,
    data = Object.fromEntries(new FormData(f));
  if (f.id === "compose") {
    const op = e.submitter?.value || "idea.capture";
    send(op, data, () => drafts.delete(pid));
    return;
  }
  const { op, task } = f.dataset;
  if (op === "new" && release === "D28") {
    if (!f.dataset.folder) return fail(Error("FOLDER_REQUIRED"));
    data.folder = f.dataset.folder;
    data.lang = en ? "en" : "zh";
    delete f.dataset.folder;
    f.querySelector('[type="submit"]').disabled = true;
    f.querySelector('.dpFolder output').textContent = t("正在创建…","Creating…");
    send(op, data).finally(() => {
      if (f.isConnected) f.querySelector('.dpFolder output').textContent = t("请重新选择", "Choose a folder again");
    });
    return;
  }
  if (op === "turn.resolve") {
    data.anchor = Number(f.dataset.anchor);
    if (f.dataset.run) data.run = f.dataset.run;
  }
  if (task) {
    const q = getTask(task);
    data.task = q.id;
    if (op === "task.grant" && q.status === "interrupted") {
      data.previous = q.run;
      data.scope = q.scope;
      data.checkpoint = q.checkpoint;
    }
    if (op === "task.accept") data.checkpoint = q.checkpoint;
    if (op === "task.recheck" && release !== "D05")
      data.reviewed = f.dataset.reviewed || "";
    if (f.querySelector("button[type=submit]").disabled) return;
  }
  send(op, data, () => {
    if (op === "resource.add") filter = "all";
  });
});
document.addEventListener("click", async (e) => {
  const picker = e.target.closest('form[data-op="new"] [data-pick-folder]');
  if (picker && !busy) {
    const form = picker.form;
    const submit = form.querySelector('[type="submit"]');
    submit.disabled = true;
    try {
      const folder = await pickProjectFolder(picker);
      if (folder) {
        form.dataset.folder = folder.token;
        const alert = form.parentElement.querySelector(".alert");
        if (alert) alert.textContent = "";
      }
    } catch(e) { if (form.isConnected) fail(e); }
    finally { submit.disabled = !form.dataset.folder; }
    return;
  }
  const b = e.target.closest("[data-a]");
  if (!b || busy) return;
  const [a, id] = b.dataset.a.split(":");
  if (a === "theme") return applyTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light");
  if (a === "models") return (await import("./models.js")).settings();
  if (a === "menu") document.body.classList.toggle("menu");
  if (a !== "menu") document.body.classList.remove("menu");
  if (a === "dataHome") go("data","");
  if (a === "tour") go("tour","");
  if (a === "exitTour") go("home","");
  if (a === "relay") go("relay","");
  if (a === "go") go(id);
  if (a === "switch") go("home", id);
  if (a === "reload") {
    if (page==="tour") PanoramaTour.clear();
    await refresh();
  }
  if (a === "close") dlg.close();
  if (a === "lang") {
    en = !en;
    localStorage.setItem("dp.lang", en ? "en" : "zh");
    render();
  }
  if (a === "enable") await enableProject(id === "here");
  if (a === "planNew") { window.dispatchEvent(new Event("panorama:new-plan")); go("plan/new",pid || ""); }
  if (a === "consult") {dlg.close(); if(pid) followRelation("advisor",id||"new"); else go("advisor","")}
  if (a === "planDemo") go("plan/demo",pid || "");
  if (a === "new") popup(t("新建项目", "New project"), newForm());
  if (a === "help") help();
  if (a === "example") showExample();
  if (a === "inspect") inspectTask(id);
  if (a === "capture" || a === "addtask") {
    let idea = a === "capture";
    popup(
      idea ? t("记录想法", "Capture idea") : t("添加任务", "Add task"),
      form(
        idea ? "idea.capture" : "task.queue",
        input(idea ? t("想法", "Idea") : t("任务", "Task"), "title", "", 500) +
          mut(
            t(
              "保存到当前项目，不会自动执行。",
              "Save to this project. No automatic execution.",
            ),
          ),
        t("保存", "Save"),
      ),
    );
    $("dialog input").focus();
  }
  if (a === "resolve") resolveGap(id);
  if (a === "clientRules") {
    const { show } = await import("./guide.js");
    show("rules", null, id === "claude" ? "Claude Code" : "Codex");
  }
  if (a === "guide") openGuide(id);
  if (a === "transfer")
    ["D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? go("handoff/" + id) : openGuide("switch", id);
  if (a === "taskReport" && ["D24", "D25", "D26", "D27", "D28"].includes(release) && getTask(id)) go("receipts/"+id+"/report");
  if (a === "receipts") go("receipts/" + id);
  if (a === "taskGraph") followRelation("graph", "task:" + id);
  if (a === "wrapup") openGuide("finish", id);
  if (a === "taskTeam" && getTask(id)) go("capabilities/team/"+id);
  if (a === "mapTask") {
    go("map/" + id);
  }
  if (a === "task") taskView(id);
  if (a.startsWith("task.")) decision(a, id);
  if (a === "copy" || a === "briefcopy") {
    try {
      await navigator.clipboard.writeText(
        a === "briefcopy"
          ? $("#handoff-prompt").textContent
          : appCommand() + " -p " + pid + " context " + id,
      );
      b.textContent = t("已复制", "Copied");
    } catch {
      b.textContent = t("请选中上方命令复制", "Select and copy the command");
    }
  }
  if (a === "queue") await send("task.queue", { idea: id });
  if (a === "up" || a === "down") {
    const order = queued().map((q) => q.id),
      i = order.indexOf(id),
      j = i + (a === "up" ? -1 : 1);
    if (j < 0 || j >= order.length) return;
    [order[i], order[j]] = [order[j], order[i]];
    await send("queue.reorder", { order });
  }
  if (a === "filter") {
    filter = id;
    render();
  }
  if (a === "resource") {
    const env = envs();
    delete env.all;
    popup(
      t("添加资源", "Add resource"),
      form(
        "resource.add",
        input(t("名称", "Name"), "name") +
          select(t("引用类型", "Reference type"), "kind", kinds()) +
          select(t("环境", "Environment"), "env", env) +
          input(
            t("引用位置", "Location"),
            "location",
            "https://example.org   /   .env.local   /   API_KEY",
            512,
          ) +
          mut(
            t(
              "只填位置。不要粘贴凭据，不会读取文件或访问网址。",
              "References only. Do not paste credentials. Nothing is fetched.",
            ),
          ),
        t("保存", "Save"),
      ),
    );
  }
});
refresh().then(() => {
  if (
    release !== "D05" &&
    page !== "tour" && page !== "relay" && new URLSearchParams(location.search).get("example") === "1"
  )
    showExample();
});
setInterval(() => {
  if (!document.hidden && state) refresh(true);
}, 3500);

function historyPanel(task) {
  const runs = state.runs.filter((r) => r.task === task.id);
  if (!runs.length) return "";
  return `<details class="handoffs"><summary>${t("执行与交接历史", "Run & handoff history")} · ${runs.length}</summary>
    ${runs
      .map((r) => {
        const points = state.checkpoints.filter((c) => c.run === r.id);
        return `<div class="lineitem"><div class="group wrap">${ic("git-commit-horizontal", 16)} <b>${esc(actor(r.session))}</b>
        ${tag(r.ended ? t("已结束", "Ended") : t("进行中", "Running"), r.ended ? "" : "blue")}</div>
        <small>${stamp(r.started)} · ${r.id}${r.previous ? " ← " + r.previous : ""}</small>
        ${
          points
            .map(
              (
                c,
              ) => `<div class="inline-note headnote"><small>${c.id} · ${stamp(c.created)} · ${esc(actor(c.actor))}</small>
         <p>${esc(c.note)}</p><p>${t("上报检查", "Reported checks")} · ${esc(c.checks)}</p>
         ${c.next ? `<p>${t("下一步", "Next")} · ${esc(c.next)}</p>` : ""}<small>Git ${c.snapshot.head.slice(0, 9)} · ${c.snapshot.files} ${t("个文件", "files")} · ${c.snapshot.digest.slice(0, 12)}</small></div>`,
            )
            .join("") ||
          mut(t("此段执行没有检查点", "No checkpoint for this run"))
        }</div>`;
      })
      .join("")}</details>`;
}
function inspectionBox(q) {
  if (release === "D05" || !q.scope) return "";
  return `<div class="compareBox"><div class="row wrap"><b>${t("工作区核对", "Workspace check")}</b>
    ${btn("inspect:" + q.id, t("核对当前文件", "Compare files"), "git-compare-arrows", "link")}</div>
    <div id="inspection" data-task="${q.id}" role="status">${mut(t("按需读取指定范围内的文件，不修改源码。", "Reads files in the recorded scope on demand. No edits."))}</div></div>`;
}
function diffView(report) {
  const label =
    report.matches === null
      ? t("尚无对比基线", "No baseline yet")
      : report.matches
        ? t("与记录一致", "Matches baseline")
        : t("工作区已变化", "Workspace changed");
  const kinds = {
    added: t("新增", "Added"),
    deleted: t("删除", "Deleted"),
    modified: t("修改", "Modified"),
    index: t("仅暂存区", "Index only"),
  };
  const more = report.total - report.changes.length;
  return `<div class="stack tight headnote"><div class="group wrap">${tag(label, report.matches ? "teal" : "amber")}
      <small>Git ${esc(report.current.head.slice(0, 9))} · ${report.current.files} ${t("个文件", "files")}</small></div>
    ${report.head_changed ? mut(t("Git 提交已变化。", "Git HEAD has changed.")) : ""}
    ${report.matches === false && !report.has_manifest ? mut(t("旧记录只有总摘要，无法还原差异文件名。", "This older snapshot has no per-file history.")) : ""}
    ${report.changes.map((x) => `<div class="group wrap">${tag(kinds[x.kind], x.kind === "deleted" ? "red" : "blue")}<code class="grow">${esc(x.path)}</code>${x.index && x.kind !== "index" ? mut(t("暂存区变化", "Index changed")) : ""}</div>`).join("")}
    ${more ? mut(t("另有 " + more + " 处变化。", more + " more changes.")) : ""}
    ${report.matches === false ? mut(t("请先核实改动。待验收时退回修改，已授权时撤回授权，待接手时可人工复核。", "Inspect changes first. Return a candidate or revoke its grant before reviewing the handoff.")) : ""}
    </div>`;
}
async function inspectTask(id) {
  const output = $("#inspection");
  if (!output || output.dataset.task !== id) return;
  const form = output.closest("form"),
    button = form?.querySelector("[type=submit]");
  if (button) button.disabled = true;
  if (form) delete form.dataset.reviewed;
  const seq = (output.dataset.check = uid());
  output.textContent = t("正在核对…", "Checking…");
  try {
    const result = await api("inspect", { project: pid, task: id });
    if (!output.isConnected || output.dataset.check !== seq) return;
    if (result.rev !== state.rev) {
      pending = true;
      throw Error("STALE");
    }
    output.innerHTML = diffView(result);
    if (form) {
      const recheck = form.dataset.op === "task.recheck";
      button.disabled = !recheck && !result.matches;
      if (recheck) form.dataset.reviewed = result.reviewed;
      $("dialog .alert[role=alert]").textContent = "";
    }
  } catch (e) {
    if (output.dataset.check === seq) output.textContent = msg(e);
  }
}
function relayButton(cls="soft"){
  return ["D22","D23", "D24", "D25", "D26", "D27", "D28"].includes(release)?btn("relay",t("AI 接力验证","AI relay lab"),"git-branch",cls):"";
}
function exampleButton(cls = "outline") {
  return release !== "D05"
    ? btn("example", t("查看交接实测", "Handoff example"), "route", cls)
    : "";
}
async function showExample() {
  popup(
    t("跨工具交接实测", "Cross-tool handoff"),
    '<div id="example">' + t("正在读取…", "Loading…") + "</div>",
    true,
  );
  const target = $("#example");
  try {
    const evidence = await api("example");
    if (!target.isConnected) return;
    const titles = [
      t("完成中文入口", "Prepared Chinese entry"),
      t("接手英文入口", "Updated English entry"),
      t("独立复核", "Independent review"),
    ];
    const details = [
      t(
        "保留中文入口的未提交修改和用户草稿，把英文入口的要求与随机标记写入第一个检查点。",
        "Left an uncommitted Chinese entry and a user draft. Recorded a unique marker and the English requirements in a checkpoint.",
      ),
      t(
        "从检查点读到目标，只改动 src/en.json。英文标签保持 Book，路由与中文页一致。提交检查结果，再交回 Codex。",
        "Read the checkpoint and changed only src/en.json. Kept the label Book, aligned the route and handed back to Codex.",
      ),
      t(
        "新的 Codex CLI 会话核对两种语言的路由与随机标记，提交候选版本。测试程序另行对比原始文件，确认草稿和中文入口内容未变。",
        "A new Codex CLI session checked both routes and the unique marker, then submitted for review. The test harness separately verified the original draft and Chinese file byte for byte.",
      ),
    ];
    const points = evidence.stages;
    target.innerHTML = `<div class="stack"><div class="caseIntro">
      <div class="group wrap">${tag(t("隔离案例", "Isolated example"), "blue")}${tag(t("待用户验收", "Awaiting review"), "amber")}</div>
      <h3>${t("两个工具，接力完成双语预约入口", "One booking flow, two coding tools")}</h3>
      <p>${t("三次会话 · 两次交接 · 只读回放", "3 sessions · 2 handoffs · read-only replay")}</p>
    </div><div class="caseSteps">${points.map((r, i) => `<button type="button" aria-pressed="false" data-case="${i}"><small>0${i + 1} · ${esc(r.platform)}</small><b>${titles[i]}</b></button>`).join("")}</div>
      <div class="casePoint" aria-live="polite"></div>
      <div class="stack tight"><b>${t("额外验证", "Additional checks")}</b>
      <span>${ic("shield-check", 17)} ${t("授权后改动草稿，预检指出 src/draft.txt 并拒绝接手。", "A draft change after the grant blocked takeover and identified src/draft.txt.")}</span>
      <span>${ic("shield-check", 17)} ${t("旧认领重试没有新增记录，旧会话补报被拒绝。", "Replaying the claim added no event. A late checkpoint was rejected.")}</span></div>
      <small>${t("案例使用测试授权与主动 CLI 记账。点击回放不会启动模型或更改你的项目。", "Fixture grants and explicit CLI reporting. Replay never starts a model or changes your project.")}<br>Codex CLI ${esc(evidence.versions.codex)} · DeepSeek Harness ${esc(evidence.versions.dsh)}</small></div>`;
    function selectStage(i) {
      const r = points[i];
      for (const b of target.querySelectorAll("[data-case]"))
        b.setAttribute("aria-pressed", String(+b.dataset.case === i));
      target.querySelector(".casePoint").innerHTML =
        `<div class="row wrap"><strong>${esc(r.platform)} · ${esc(r.role)}</strong><small>${stamp(r.utc)}</small></div>
        <p>${details[i]}</p><div class="group wrap"><code>${esc(r.point)}</code><code>${esc(evidence.marker)}</code></div>
        <small>${t("执行", "Run")} · ${esc(r.run)}${r.previous ? " ← " + esc(r.previous) : ""}</small>
        <small>${t("工作区摘要", "Workspace digest")} · ${esc(r.fingerprint)}</small>`;
    }
    for (const b of target.querySelectorAll("[data-case]"))
      b.onclick = () => selectStage(+b.dataset.case);
    selectStage(0);
  } catch (e) {
    if (target.isConnected) target.textContent = msg(e);
  }
}

function promptPanel(q) {
  if (release === "D05") return "";
  if (["D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)) return "";
  const command = `${appCommand(true)} -p ${pid} context ${q.id}`;
  const text = t(
    `请在托特控制台安装目录阅读 skills/dev-panorama/SKILL.md，确认数据目录与全景台一致。先只读运行 ${command}。请用中文告诉我上次由哪个工具做到哪一步、哪些检查有证据、现在谁能接手。仅在已有工作授权且本会话符合认领条件时，按 Skill 的 brief 和 run.claim 流程继续。没有授权请停在只读检查，保留用户修改。每次获准执行后主动记账，结束时留下检查结果和下一步。`,
    `Read skills/dev-panorama/SKILL.md in the Thoth Console installation folder and verify that the data home matches the dashboard. First run ${command} read-only. Summarize the previous tool, progress, evidence and who can take over. Only continue with the Skill's brief and run.claim flow when work is authorized and this session is eligible. Otherwise stop at read-only review. Preserve user edits. Log each authorized turn and leave checks and next steps.`,
  );
  return `<details class="handoffs promptHelp"><summary>${t("给下个 AI 工具的接手提示词", "Handoff prompt for the next tool")}</summary><pre id="handoff-prompt">${esc(text)}</pre>${btn("briefcopy:" + q.id, t("复制提示词", "Copy prompt"), "copy", "soft")}</details>`;
}

function gaps(compact = false) {
  const items = state.reminders || [];
  if (!items.length) return "";
  const labels = {
    work_pending: t(
      "开发已开始，等待本轮摘要",
      "Work started, awaiting summary",
    ),
    waiting: t("尚未收到结束信号", "Waiting for an end signal"),
    incomplete: t("结束信号异常或缺失", "Missing or invalid end signal"),
    no_summary: t("缺少本轮摘要", "Missing turn summary"),
  };
  const list = (compact ? items.slice(0, 1) : items)
    .map(
      (g) => `<div class="lineitem row wrap"><div class="grow">
    <b>${g.task ? btn("task:" + g.task, g.task, "", "link") : t("项目会话", "Project session")} · ${labels[g.reason]}</b>
    <small>${esc(actor(g.session))} · ${g.run ? esc(g.run) + " · " : ""}${stamp(g.created)} · r${g.anchor}</small></div>
    ${btn("resolve:" + g.anchor, t("补记", "Add note"), "notebook-pen", "soft")}</div>`,
    )
    .join("");
  return card(
    "circle-alert",
    t("待核对记录", "Check turn history") + " · " + items.length,
    list,
    compact ? more("team") : "",
    "gapBox",
  );
}
function resolveGap(id) {
  const g = state.reminders.find((x) => x.anchor === Number(id));
  if (!g) return refresh();
  popup(
    t("人工补记", "Owner follow-up"),
    form(
      "turn.resolve",
      `<div><b>${g.task || t("项目会话", "Project session")} · ${esc(actor(g.session))}</b><small>${g.run ? esc(g.run) + " · " : ""}r${g.anchor}</small></div>` +
        textarea(
          t("已核实的进度和遗留问题", "Verified progress and open questions"),
          "note",
        ) +
        mut(
          t(
            "此记录由你署名，保留原始事件，不会改变任务状态或执行权限。",
            "This adds a separate owner note. Original events, task status and permissions stay intact.",
          ),
        ),
      t("保存并关闭提醒", "Save & close reminder"),
      g.task || "",
    ),
  );
  Object.assign(dlg.querySelector("form").dataset, {
    anchor: id,
    run: g.run || "",
  });
}
function connect() {
  const opts = state.tasks
    .map((q) => `<option value="${q.id}">${q.id} · ${esc(q.title)}</option>`)
    .join("");
  const fields = `<form id="configForm" class="stack">
      <label>${t("任务范围", "Task scope")}<select name="scope"><option value="">${t("整个项目 · 可查看队列", "Project · includes queue")}</option>${opts}</select></label>
      <label>${t("允许的操作", "Access")}<select name="access">
      <option value="read">${t("只读 · 查看与核对", "Read only · view and compare")}</option>
      <option value="write">${t("任务协作 · 允许写入进度", "Collaborate · allow progress updates")}</option></select></label>
      ${["D08", "D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? `<label class="sourceConsent"><input type="checkbox" name="includeMap">${t("允许只读查询源码索引", "Allow read-only source lookup")}</label>` : ""}
      ${["D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? `<label class="sourceConsent" id="memoryConsent"><input type="checkbox" name="includeMemory">${t("允许只读项目记忆（含摘要、版本与验证记录）", "Allow project memory (summaries, milestones, checks)")}</label>` : ""}
      <div id="profileBox" hidden>${input(t("本机会话代号（登记时的 -s）", "Local profile (registered with -s)"), "profile", "work01", 64, true)}
      <p>${t("每个工具单独登记。只允许指定任务，仍需在任务页授权并由会话认领。", "Use a separate profile for each tool. Writing requires a single task, an owner grant and a claim.")}</p></div>
      <button class="primary" type="submit">${ic("cable")}${t("生成接入配置", "Generate configuration")}</button>
      ${btn("selfCheck", t("本机自检", "Test locally"), "activity", "soft")}
      <small id="localCheck" role="status"></small>
      <div role="alert" id="configError"></div>
    </form>`;
  const output = `<div class="stack tight">
    <div class="configTabs">${[
      ["codex", "Codex"],
      ...(["D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
        ? [["claude", "Claude Code"]]
        : []),
      ["dsh", "DeepSeek Harness"],
      ["json", t("通用 JSON", "Generic JSON")],
    ]
      .map(
        ([key, label]) =>
          `<button type="button" data-host="${key}" aria-pressed="${key === "codex"}">${label}</button>`,
      )
      .join("")}</div>
    <div class="configCode"><div class="row wrap"><small id="fileType"></small>${btn("copyConfig", t("复制配置", "Copy"), "copy", "quiet")}</div><pre id="snippet" tabindex="0"></pre></div>
    <div id="scopeHint" aria-live="polite"></div>
    <div class="setupText" id="howto"></div>
    <details class="testPrompt"><summary>${t("接入后，发给 AI 的验证提示词", "Read-only test prompt for your AI")}</summary><pre id="verifyPrompt"></pre>${btn("testPrompt", t("复制提示词", "Copy prompt"), "copy", "link")}</details></div>`;
  const steps = [
    [
      "shield-check",
      t("先只读试用", "Start read-only"),
      t(
        "接入后让 AI 调用 panorama_queue，查看排队任务。限定单个任务时改用 panorama_task。",
        "Ask the tool to call panorama_queue. For a single pinned task, use panorama_task instead.",
      ),
    ],
    [
      "git-branch",
      t("再授权协作", "Grant a task"),
      t(
        "登记会话，指定任务和目录。认领后才可保存进度、交接或提交验收。",
        "Register a session and grant a task and scope. After a claim, save progress, hand off or submit.",
      ),
    ],
    [
      "history",
      t("检查收尾记录", "Check turn history"),
      t(
        "保存进度时自动补记摘要。可另接单轮事件流，异常结束会在全景页提醒。",
        "Progress notes fill missing summaries. Optional single-turn event input flags incomplete turns on Overview.",
      ),
    ],
  ];
  return (
    heading(
      t("工具接入", "Integrations"),
      t(
        "让不同 AI 工具读取同一份项目记录。配置仅在本机生成。",
        "Give your AI tools a shared project history. Configuration is generated locally.",
      ),
      actions(
        ["D09", "D10", "D11", "D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
          ? btn(
              ["D12", "D13", "D14", "D15", "D16", "D17", "D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? "go:handoff" : "guide:switch",
              t("换工具继续", "Switch AI tools"),
              "git-compare-arrows",
              "primary",
            )
          : "",
        btn("go:team", t("AI 团队与交接", "Team & handoffs"), "bot", "soft"),
      ),
    ) +
    `<div class="connectGrid">${card("settings", t("接入范围", "Access settings"), fields, tag(esc(pid), "blue"))}
    ${card("square-terminal", t("客户端配置", "Client configuration"), output, tag("MCP · stdio", "teal"))}</div>
    <div class="steps">${steps.map(([icon, name, detail], i) => `<div class="card"><h2>${ic(icon)}${name}<small>0${i + 1}</small></h2><p>${detail}</p></div>`).join("")}</div>
    <details class="handoffs"><summary>${t("如何登记会话和接收结束信号？", "How do I register a session and track turn boundaries?")}</summary>
    <p>${t("在安装目录使用默认数据目录。每次登记更换代号，平台按实际工具填写。", "Run in the installation directory with the default data home. Pick a fresh profile and the actual tool name.")}</p>
    <pre>${appCommand(true)} -p ${esc(pid)} -s work01 register --platform Codex --agent developer</pre>
    <p>${t("仅对已认领的任务，将一次无界面对话的 JSONL 输出通过管道传入下方命令。替换任务、执行编号和轮次代号。DeepSeek Harness 使用 --source dsh。", "For a claimed task, pipe a single headless JSONL turn into the command below. Replace the task, run and unique turn ID. Use --source dsh for DeepSeek Harness.")}</p>
    <pre>${appCommand(true)} -p ${esc(pid)} -s work01 observe --source codex --task T-001 --run R-EXAMPLE --turn turn01</pre>
    <p>${t("只保存起止事件，不保存对话原文。MCP 本身不会监听其他窗口。详见 D07.md。", "Only boundary events are stored. MCP does not monitor other windows. See D07.md.")}</p></details>`
  );
}
function initConnect() {
  const f = $("#configForm"),
    field = f.elements,
    code = $("#snippet"),
    copy = $('[data-a="copyConfig"]'),
    check = $('[data-a="selfCheck"]'),
    checkText = $("#localCheck"),
    err = $("#configError"),
    hint = $("#scopeHint");
  let host = "codex",
    config = null,
    request = 0;
  const guides = {
    codex: [
      "config.toml",
      t(
        "将此段合并到 Codex 的 config.toml，避免重复定义 panorama。新会话中用 /mcp 查看。",
        "Merge into Codex config.toml without duplicating panorama. Check /mcp in a new session.",
      ),
    ],
    claude: [
      ".mcp.json",
      t(
        "合并到本机项目的 .mcp.json，保留其他服务并避免提交本机路径。按 Claude Code 提示确认后用 /mcp 检查。",
        "Merge into the project .mcp.json and keep existing services. Keep local paths private. Approve if prompted and check /mcp in Claude Code.",
      ),
    ],
    dsh: [
      "panorama.yaml",
      t(
        "另存为 panorama.yaml，在该目录用 dsh --patch panorama.yaml 加载。",
        "Save as panorama.yaml. From that directory run dsh --patch panorama.yaml.",
      ),
    ],
    json: [
      "mcpServers",
      t(
        "适用于接受 mcpServers 格式的 stdio 客户端。合并 panorama 项，保留已有服务器。",
        "For stdio clients accepting mcpServers. Merge the panorama entry and keep existing servers.",
      ),
    ],
  };
  function show() {
    for (const b of $$("[data-host]"))
      b.setAttribute("aria-pressed", String(host === b.dataset.host));
    $("#fileType").textContent = guides[host][0];
    $("#howto").textContent = guides[host][1];
    copy.disabled = !config;
    $(".testPrompt").hidden = !config;
    const tool = config?.task
      ? "panorama_task"
      : config?.handoff
        ? "panorama_handoff"
        : "panorama_queue";
    $("#verifyPrompt").textContent = config
      ? t(
          `请只调用 panorama 的 ${tool} 工具一次，不传参数。请告诉我返回的项目标识、版本序号和任务概况。只读取，不认领、不写入。如果工具不可用，请直接说明。`,
          `Only call panorama's ${tool} once with no arguments. Report the returned project ID, revision and task overview. Do not claim or write anything. If unavailable, say so.`,
        )
      : "";
    code.textContent = config
      ? config[host]
      : t("请按当前范围生成配置。", "Generate configuration for this scope.");
    hint.innerHTML = config
      ? tag(
          config.write
            ? t("允许协作", "Collaboration")
            : t("只读", "Read only"),
          config.write ? "amber" : "teal",
        ) +
        " " +
        esc(
          [
            config.project,
            config.task,
            config.session,
            config.handoff ? t("项目记忆", "Memory") : null,
            config.map ? t("源码索引", "Source map") : null,
          ]
            .filter(Boolean)
            .join(" / "),
        ) +
        " · " +
        t("含本机路径，请勿公开", "Includes local paths. Keep private.")
      : "";
  }
  function clear() {
    request++;
    check.disabled = false;
    checkText.textContent = t(
      "只验证本机服务，不调用模型。",
      "Local service only. No model call.",
    );
    config = null;
    err.textContent = "";
    if (field.includeMemory) {
      $("#memoryConsent").hidden = !!field.scope.value;
      if (field.scope.value) field.includeMemory.checked = false;
    }
    $("#profileBox").hidden =
      field.access.value !== "write" &&
      !(field.scope.value && field.includeMap?.checked);
    show();
  }
  async function generate(verify = false) {
    clear();
    const serial = request,
      write = field.access.value === "write",
      task = field.scope.value,
      profile = field.profile.value.trim();
    const withMap = !!field.includeMap?.checked;
    if (withMap && task && !profile) {
      err.textContent = t(
        "限定任务时需填写已授权的会话代号。",
        "A pinned lookup needs the assigned profile.",
      );
      return;
    }
    if (write && (!task || !profile)) {
      err.textContent = loc(errors.BINDING_REQUIRED);
      return;
    }
    try {
      if (verify) {
        check.disabled = true;
        checkText.textContent = t(
          "正在检查工具和项目读取权限…",
          "Checking tools and read access…",
        );
      }
      const result = await api("connect", {
        project: pid,
        write,
        check: verify,
        ...(task ? { task } : {}),
        ...(write || (withMap && task) ? { profile } : {}),
        ...(withMap ? { map: true } : {}),
        ...(field.includeMemory?.checked ? { handoff: true } : {}),
      });
      if (serial === request && f.isConnected) {
        config = result;
        if (result.check) {
          const read = result.check;
          checkText.innerHTML = `<b>${ic("circle-check", 15)}${t("本机通过", "Local check passed")} · r${read.rev}</b>${t("尚未验证客户端连接。", "Client connection unverified.")}<details><summary>${t("可用工具", "Available tools")} · ${read.tools.length}</summary>${read.tools.map(esc).join("<br>")}</details>`;
        }
        show();
      }
    } catch (e) {
      if (serial === request && f.isConnected) {
        checkText.textContent = "";
        err.textContent = msg(e);
      }
    } finally {
      if (serial === request) check.disabled = false;
    }
  }
  check.onclick = () => generate(true);
  f.addEventListener("input", clear);
  f.addEventListener("submit", (e) => {
    e.preventDefault();
    e.stopPropagation();
    generate();
  });
  for (const b of $$("[data-host]"))
    b.onclick = () => {
      host = b.dataset.host;
      show();
    };
  async function copyBlock(block) {
    if (!config) return;
    try {
      await navigator.clipboard.writeText(block.textContent);
      notify(t("已复制", "Copied"));
    } catch {
      const select = window.getSelection();
      select.selectAllChildren(block);
      notify(t("已选中，请手动复制。", "Selected. Copy manually."));
    }
  }
  copy.onclick = () => copyBlock(code);
  $('[data-a="testPrompt"]').onclick = () => copyBlock($("#verifyPrompt"));
  generate();
}
