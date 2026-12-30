import { draw } from "./visuals.js";
// The draft exists only in this tab's memory. Hold the approved snapshot separately.
const presets = () => [
  [
    t("宠物预约小程序", "Pet bookings"),
    t(
      "我想开发一个宠物预约小程序，顾客选时段，门店收到通知。",
      "A pet booking mini program with time slots and notifications for the shop.",
    ),
  ],
  [
    t("双语作品网站", "Portfolio"),
    t(
      "做一个公开上线的双语摄影作品集网站，按类别展示作品。",
      "Build a photography portfolio for a public launch with bilingual categories.",
    ),
  ],
  [
    t("团队任务 SaaS", "Task SaaS"),
    t(
      "做一个团队任务管理 SaaS，让成员登录后查看项目和上传文件。",
      "Build a team task management SaaS with login and file uploads.",
    ),
  ],
  [
    t("文档整理 Skill", "Document Skill"),
    t(
      "做一个整理 Markdown 文件的 Skill，按主题生成索引。",
      "Build a Skill to organize Markdown files and make a topic index.",
    ),
  ],
];
const labels = () => ({
  kind: {
    web: t("网站 / 网页", "Website"),
    mini: t("小程序", "Mini program"),
    saas: "SaaS",
    app: t("移动 / 桌面应用", "Mobile / desktop app"),
    skill: t("Skill / 插件", "Skill / plugin"),
    cli: t("命令行工具", "CLI tool"),
  },
  launch: {
    prototype: t("先做原型", "Prototype"),
    team: t("内部试用", "Internal trial"),
    public: t("公开发布", "Public launch"),
  },
  market: {
    unsure: t("还没决定", "Undecided"),
    cn: t("中国大陆", "Mainland China"),
    global: t("海外 / 多地区", "International"),
  },
  options: {
    data: t("保存数据", "Storage"),
    accounts: t("用户登录", "Accounts"),
    files: t("文件上传", "Files"),
    payment: t("在线支付", "Payments"),
    notify: t("消息通知", "Notifications"),
    ai: t("模型调用", "AI access"),
  },
});
const localButton = (action, label, css = "soft", icon = "") =>
  `<button type="button" data-pl="${action}" class="${css}">${icon ? ic(icon, 16) : ""}${label}</button>`;
const detailKey = (key) => "custom" + key[0].toUpperCase() + key.slice(1);
const delivery = (s, key) =>
  [labels()[key][s[key]], s[detailKey(key)]].filter(Boolean).join(" · ");
const selectField = (s, key, label) => {
  const detail = detailKey(key);
  const hint = {kind:t("例如，Windows 语音助手","Windows voice assistant"), launch:t("例如，小范围离线试用","Offline pilot"), market:t("例如，新加坡","Singapore")}[key];
  return `<div class="plChoice"><label for="pl-${key}">${label}</label>
    <button type="button" class="link" data-detail="${detail}" aria-controls="${detail}" aria-expanded="${!!s[detail]}">${s[detail] ? t("移除自定义", "Remove detail") : t("＋ 自定义", "+ Custom")}</button>
    <select id="pl-${key}" name="${key}">${Object.entries(labels()[key])
    .map(
      ([id, v]) =>
        `<option value="${id}" ${id === s[key] ? "selected" : ""}>${v}</option>`,
    )
    .join("")}</select>
    <input autocomplete="off" aria-label="${t("自定义","Custom ")+label}" name="${detail}" id="${detail}" maxlength="64" value="${esc(s[detail])}" placeholder="${hint}" ${s[detail] ? "" : "hidden"}></div>`;
};
const field = (s, key, label, max) =>
  `<label>${label}<input autocomplete="off" name="${key}" maxlength="${max}" value="${esc(s[key])}" required ${key === "id" ? 'pattern="[a-z0-9][a-z0-9_\\-]{0,47}"' : ""}></label>`;
const pills = (s) =>
  ["kind", "launch", "market"]
    .map((k) => tag(esc(delivery(s, k)), k === "kind" ? "teal" : "blue"))
    .join("");
const number = (i) => String(i + 1).padStart(2, "0");

function wizardHeader(index) {
  const names = [
    t("描述想法", "Idea"),
    t("确认需求", "Requirements"),
    t("预览与建档", "Review & create"),
  ];
  return `<ol class="plSteps">${names.map((name, i) => `<li class="${i === index ? "on" : i < index ? "past" : ""}" ${i === index ? 'aria-current="step"' : ""}><span>${number(i)}</span>${name}</li>`).join("")}</ol>`;
}
// The URLs stay in this tab until the owner confirms project creation.
function separateLinks(value) {
  const refs=[];
  const links=/https?:\/\/[^\s，。；、！？）】》」”]+/ig;
  const idea=value.replace(links, raw=>{
    const url=raw.replace(/[.,;)]*$/,"");
    if (!/^https:\/\/(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,63}(?:\/[A-Za-z0-9._~/-]*)?$/.test(url) ||
        /\.(internal|local|localhost|lan|home|corp)(?:\/|$)/i.test(url) || /\/\.\.?(?:\/|$)/.test(url))
      throw Error("REFERENCE_ONLY");
    if (!refs.includes(url)) refs.push(url);
    return " "+t("参考资料","Reference ")+(refs.indexOf(url)+1)+" "+raw.slice(url.length);
  });
  if (refs.length>8) throw Error("REFERENCE_ONLY");
  if (refs.length && value.replace(links,"").trim().length<2) throw Error("IDEA_WITH_LINKS");
  return {refs,idea:idea.trim()};
}
function compose(d) {
  return `<div class="plStart">
    <section class="card plCanvas"><div class="plMark">${ic("lightbulb", 19)} ${t("项目构思", "Project idea")}</div>
    <h2>${t("你想做一个什么项目？", "What do you want to build?")}</h2>
    <p>${t("先写一句话。可以说说给谁用、想解决什么问题。", "Start with one sentence about who it helps and what they need.")}</p>
    <label class="plIdea"><textarea id="plIdea" aria-label="${t("项目想法", "Project idea")}" rows="5" maxlength="400" placeholder="${esc(presets()[0][1])}">${esc(d.idea)}</textarea><small id="plLimit">${d.idea.length} / 400</small></label>
    <div class="plPresets">${presets()
      .map(([name], i) => localButton("sample-" + i, name, "quiet"))
      .join("")}</div>
    <small>${t("可以粘贴公开的 HTTPS 参考链接（最多 8 个）。建档时保存到资源导航，不读取网页或发送链接给模型。请勿填写私密网址、参数、密钥或本机路径。", "Paste up to 8 public HTTPS links. Saved to Resources on creation, never fetched or sent to the model. Omit private links, query strings, secrets and file paths.")}</small>
    <div class="plBar">${localButton("suggest", t("用离线规则生成", "Use offline rules"), "soft", "compass")}
      ${release === "D28" ? localButton("assist", t("让 AI 帮我填", "Draft with AI"), "primary","bot") : ""}</div>
    </section>
    <section class="card plAside"><div class="plMark">${ic("layers", 16)} ${t("建档前可预览", "Before you create")}</div>
    ${[
      [
        t("项目理念与用户流程", "Vision & user flow"),
        t(
          "明确服务对象，列出首版要完成的操作。",
          "Describe the audience and key actions.",
        ),
      ],
      [
        t("建议架构与准备清单", "Architecture & prerequisites"),
        t(
          "根据发布方式和功能，列出需要核对的条件。",
          "See which choices depend on launch plans and features.",
        ),
      ],
      [
        t("里程碑与验收条件", "Milestones & acceptance"),
        t(
          "自己决定先做什么。任务只排队，不会启动 AI。",
          "Choose the first tasks. Queuing does not start an AI.",
        ),
      ],
    ]
      .map(
        ([name, body], i) =>
          `<div class="plInfo"><span>${number(i)}</span><div><b>${name}</b><p>${body}</p></div></div>`,
      )
      .join("")}
    ${btn("planDemo", t("查看宠物预约案例", "See the pet booking example") + chev(), "", "link")}</section></div>`;
}
function editor(s, d) {
  const existing = d.editing;
  const revise = !!d.before;
  const identity = existing
    ? `<div class="plIdentity">${ic("layers", 16)} <strong>${esc(s.name)}</strong> <code>${esc(s.id)}</code></div>`
    : `<div class="plPair">${field(s, "name", t("项目名称", "Project name"), 80)}${field(s, "id", t("项目标识 · 可修改", "Project ID · editable"), 48)}</div>`;
  const extra = existing
    ? `<section class="card stack plExtra">
 <h2>${ic("lightbulb")}${t("补充一条具体需求", "Add a requirement")} <small>${t("可选 · 填写后生成独立任务", "Optional · generates a separate task")}</small></h2>
 <div class="plPair"><label>${t("用户需要什么", "What needs to change")}<input name="requirement" maxlength="120" placeholder="${t("例如，允许顾客改约", "Allow customers to reschedule")}" value="${esc(d.extra.title || "")}"></label>
 <label>${t("如何判断完成", "Acceptance criterion")}<textarea rows="2" maxlength="500" name="criterion" placeholder="${t("改约失败时保留原预约。", "Keep the original booking if the change fails.")}">${esc(d.extra.accept || "")}</textarea></label></div></section>`
    : "";

  const help = !existing && release === "D28" ? `<section class="card plCoach stack">
    <div class="plBar"><b>${ic("bot")} ${esc(d.answer?.source || t("需求确认","Review your idea"))}</b>
      ${d.undo ? localButton("undo", t("撤销本次填写","Undo AI changes"),"link") : ""}</div>
    ${d.answer ? `<p>${esc(d.answer.reply)}</p>` : ""}
    <div class="plBar"><label>${esc(d.answer?.question || t("还有什么想补充的？","What would you like to change?"))}
     <input id="plFollow" maxlength="400" placeholder="${t("例如，希望没网也能用","For example, it should work offline")}" value="${esc(d.follow)}"></label>
    ${localButton("assist",t("让 AI 完善方案","Refine with AI"),"soft","bot")}</div>
    </section>` : "";
  return `${help}<form id="plEdit" class="stack"><div class="plGrid"><section class="card stack"><h2>${ic("compass")}${revise ? t("更新项目目标", "Update the goal") : t("先定义首版", "Define the first version")}</h2>
    ${identity}
    ${field(s, "audience", t("谁会用它", "Audience"), 120)}
    <label>${t("一句话理念", "One-line vision")}<textarea name="vision" rows="2" maxlength="300" required>${esc(s.vision)}</textarea></label>
    <label>${t("核心操作 · 每行一步，2 至 6 步", "Main flow · 2–6 steps, one per line")}<textarea name="flow" rows="5" maxlength="390" required>${esc(s.flow.join("\n"))}</textarea></label>
    </section><section class="card stack"><h2>${ic("layers")}${t("选择交付方式", "Delivery choices")}</h2>
    ${selectField(s, "kind", t("项目类型", "Project type"))}
    <div class="plPair">${selectField(s, "launch", t("近期目标", "Launch goal"))}${selectField(s, "market", t("面向地区", "Market"))}</div>
    <fieldset><legend>${revise ? t("当前需要哪些能力？", "Which features are in scope?") : t("首版需要哪些能力？", "What will the first version need?")}</legend><div class="plOptions">
    ${Object.entries(labels().options)
      .map(
        ([k, v]) =>
          `<label><input type="checkbox" name="options" value="${k}" ${s.options.includes(k) ? "checked" : ""}>${v}</label>`,
      )
      .join("")}</div></fieldset>
    <label>${t("自定义能力 · 每行一项", "Custom features · one per line")}<textarea rows="3" name="customOptions" placeholder="${t("例如，语音唤醒\n操作前请我确认\n随时说停", "Voice activation\nConfirm before acting\nStop on a voice command")}">${esc((s.customOptions || []).join("\n"))}</textarea>
    <small>${t("最多 12 项，每项 64 字。每行生成一项可选任务。上方的自定义说明会补充预设条件，不会触发部署。", "Up to 12 features of 64 characters. Each becomes an optional task. Details refine presets. Nothing deploys.")}</small></label></section></div>
    ${s.focus ? `<section class="card stack"><h2>${t("策划师建议的重点需求", "Priority requirement")}</h2><div class="plPair"><label>${t("需求", "Requirement")}<input name="focusTitle" value="${esc(s.focus.title)}" maxlength="120" required></label><label>${t("验收条件", "Acceptance")}<textarea name="focusAccept" maxlength="500" required>${esc(s.focus.accept)}</textarea></label></div>${localButton("dropFocus", t("移除此建议", "Remove suggestion"), "link")}</section>` : ""}
    ${extra}
    <div class="plBar">${revise ? localButton("exit", t("取消修订", "Cancel revision"), "quiet", "arrow-left") : localButton("idea", t("返回想法", "Back to idea"), "soft", "arrow-left")}${localButton("review", existing ? t("预览变更", "Review changes") : t("查看完整方案", "Review full plan"), "primary", "book-open")}</div>
  </form>`;
}
function pairs(arr) {
  return arr
    .map(
      ([k, v]) =>
        `<div class="plPairLine"><b>${esc(k)}</b><span>${esc(v)}</span></div>`,
    )
    .join("");
}
function jobList(plan, queue, stored, d) {
  return plan.phases
    .map((phase, i) => {
      const rows = plan.tasks
        .map((job, j) => {
          if (job.phase !== i) return "";
          const q = job.task && !d.example ? getTask(job.task) : null;
          const text = `<span><b>${esc(job.title)}</b><small>${esc(job.accept)}</small></span>`;
          if (d.example && job.task)
            return `<div class="plJob">${tag(job.task, "teal")}${text}</div>`;
          if (stored || job.task)
            return q
              ? `<button type="button" class="plJob" data-a="task:${q.id}"><code>${q.id}</code>${text}${badge(q)}</button>`
              : `<div class="plJob">${tag(t("未排队", "Unqueued"))}${text}</div>`;
          const clash = d.diff?.similar[j];
          const warning = clash
            ? `<small class="plWarning">${t("已存在同名任务 ", "Same title as ")}${esc(clash)}${t("，勾选会另建任务。", " · checking adds a separate task.")}</small>`
            : "";
          return `<label class="plJob"><input type="checkbox" name="queue" value="${j}" ${queue.includes(j) ? "checked" : ""}><span>${text}${warning}</span></label>`;
        })
        .join("");
      return `<div class="plPhase"><b>${number(i)} · ${esc(phase)}</b>${rows}</div>`;
    })
    .join("");
}
function review(plan, queue, stored, enabled, demo, d) {
  const s = plan.spec;
  const fileHint = t(
    "启用时，项目名称、理念和建议架构可进入项目文档。请检查从想法生成的内容，移除隐私信息。",
    "When enabled, project documents may include the name, vision and proposed stack. Check these suggestions for private details before saving.",
  );
  const next = enabled
    ? actions(
        btn("go:docs", t("查看架构文档", "Architecture"), "book-open", "soft"),
        btn(
          "guide:start",
          t("生成开工提示词", "Start with AI"),
          "square-terminal",
          "primary",
        ),
      )
    : actions(
        btn("go:tasks", t("查看任务", "Tasks"), "list-checks", "soft"),
        btn(
          "enable:here",
          t("选择目录并启用", "Enable in a folder"),
          "folder-plus",
          "primary",
        ),
      );
  return `<div class="stack">
    ${stored && !d.past && ["D18","D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)?`<div class="plBar">${btn("go:capabilities",t("按方案挑选 AI 团队与技能","Choose roles & skills for this plan"),"boxes","soft")}</div>`:""}
    ${d.diff ? comparison(d) : ""}
    ${stored && !d.past ? `<div class="plBar plSaved"><div><b>${enabled ? t("已在目录启用", "Enabled in folder") : t("本机已建档，下一步选择项目目录", "Saved locally. Choose the project folder next.")}</b><small>${enabled ? t("排队任务需另行授权。", "Queued tasks require a separate grant.") : t("选择可信目录后会合并 Agent 规则、安装 Skill、生成 README 和架构文档，并在 Windows 创建桌面快捷方式。", "Choose a trusted folder to add rules, Skills, README and architecture documents, plus a Windows desktop launcher.")}</small></div>${next}</div>` : ""}
    <section class="card plVision"><div class="plBar"><div class="group wrap">${pills(s)}</div><small>${demo || d.example ? t("示例 · 尚未创建", "Example · unsaved") : esc(s.id)}</small></div>
      <h2>${esc(s.name)}</h2><p>${esc(s.vision)}</p><small>${t("目标用户", "Audience")} · ${esc(s.audience)}</small>
      <div class="plPath">${s.flow.map((v, i) => `<div><span>${number(i)}</span>${esc(v)}</div>`).join("")}</div>
    </section>
    <details class="card plVisual"><summary>${t("查看界面预览与架构拓扑图", "Preview screens & architecture")}</summary><div class="artBox" id="planImages"></div></details>
    <div class="plGrid"><div class="stack">
    ${card("layout-dashboard", ["skill", "cli"].includes(s.kind) ? t("调用步骤与功能", "Invocation steps") : t("页面与功能", "Screens & features"), pairs(plan.surfaces))}
    ${card("layers", t("建议架构", "Proposed architecture"), pairs(plan.architecture) + `<small>${t("立项建议，实际实现以架构文档的扫描结果为准。", "Proposal only. See Architecture for observed evidence.")}</small>`)}
    ${card("list-checks", t("准备清单", "Prerequisites"), pairs(plan.checklist))}
    ${card("book-open", t("协作规则", "Working rules"), `<ul>${plan.rules.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`)}
    </div><div class="stack">
    ${card(
      "git-branch",
      t("里程碑与验收条件", "Milestones & acceptance"),
      (stored
        ? ""
        : `<small>${d.diff ? t("勾选要追加的任务。已关联任务按原状态保留。", "Only checked tasks will be added. Linked tasks keep their current status.") : t("勾选建档时加入队列的任务。未选项目保留在方案中。", "Select tasks to queue. Unchecked items remain in the plan.")}</small>`) +
        jobList(plan, queue, stored, d),
      stored
        ? btn("go:tasks", t("任务列表", "Tasks") + chev(), "", "link")
        : localButton("toggle", t("切换全选", "Toggle all"), "link"),
    )}
    </div></div>
    <div class="card plBottom">${
      d.example
        ? `<div class="plBar"><p>${t("演示不保存项目或任务。", "This example never saves a project or tasks.")}</p>${localButton("exit", t("返回", "Back"), "soft")}</div>`
        : stored
          ? `<details><summary>${t("最初的想法", "Original idea")}</summary><p>${esc(s.idea)}</p></details>`
          : `<p>${fileHint}</p>${!d.editing && release === "D28" ? projectFolder(d.folder) : ""}<div class="plBar">
    ${localButton("edit", t("调整方案", "Edit plan"), "soft", "arrow-left")}
    <div><b id="plCount"></b><small>${d.editing ? t("已启用自动同步时会更新受管文档。任务需单独授权。", "Managed documents update if enabled. No execution grants.") : t("排队不会授权或启动 AI。", "Queuing grants no access and starts no AI.")}</small></div>
    ${d.editing ? localButton("save", d.base ? t("确认修订", "Confirm revision") : t("保存到当前项目", "Save to this project"), "primary", "book-open") : localButton("create", t("确认创建并启用", "Create & enable"), "primary", "folder-plus")}</div>`
    }</div>
  </div>`;
}

function markdown(plan, queue) {
  const s = plan.spec;
  const md = (value) => value.replace(/[\\#<>\[\]|*_~`]/g, "\\$&");
  const pairs = (rows) =>
    rows.map(([k, v]) => "- " + md(k) + " · " + md(v)).join("\n");
  return (
    [
      "# " + md(s.name),
      md(s.vision),
      t("目标用户", "Audience") + " · " + md(s.audience),
      ["kind", "launch", "market"].map((k) => md(delivery(s, k))).join(" · "),
      "## " + t("主流程", "Flow"),
      s.flow.map(md).join(" → "),
      "## " + t("功能清单", "Features"),
      pairs(plan.surfaces),
      "## " + t("建议架构 · 待验证", "Proposed architecture · unverified"),
      pairs(plan.architecture),
      "## " + t("准备清单", "Prerequisites"),
      pairs(plan.checklist),
      "## " + t("协作规则", "Working rules"),
      plan.rules.map((v) => "- " + md(v)).join("\n"),
      ...plan.phases.flatMap((v, i) => [
        "## " + number(i) + " · " + md(v),
        plan.tasks
          .map((q, j) =>
            q.phase === i
              ? "- " +
                (q.task ||
                  (queue.includes(j)
                    ? t("拟排队", "Proposed")
                    : t("暂缓", "Deferred"))) +
                " · " +
                md(q.title) +
                "\n  - " +
                md(q.accept)
              : "",
          )
          .filter(Boolean)
          .join("\n"),
      ]),
    ].join("\n\n") + "\n"
  );
}
function download(plan, text, ext, mime) {
  const a = document.createElement("a");
  a.download = plan.spec.id + "-plan." + ext;
  a.href = URL.createObjectURL(new Blob([text], { type: mime }));
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
function visionSVG({ spec: s }) {
  // Size by glyphs so long CJK and Latin project visions both remain readable.
  const wrap = (v, max) => {
    let line = "",
      w = 0,
      lines = [];
    for (const c of v) {
      const n = c.charCodeAt(0) > 255 ? 1 : 0.65;
      if (w + n > max) {
        lines.push(line);
        line = "";
        w = 0;
      }
      w += n;
      line += c;
    }
    return [...lines, line];
  };
  const name = wrap(s.name, 19),
    words = wrap(s.vision, 29);
  const bottom = wrap(["kind", "launch", "market"].map((k) => delivery(s, k)).join("   /   "), 44);
  const base = Math.max(620, 280 + name.length * 60 + words.length * 47);
  const height = base + (bottom.length - 1) * 32;
  const rows = (lines, y, size, gap, color) =>
    lines
      .map(
        (v, i) =>
          `<text x="75" y="${y + i * gap}" font-size="${size}" fill="${color}">${esc(v)}</text>`,
      )
      .join("");
  return `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="${height}" viewBox="0 0 1200 ${height}" font-family="Segoe UI, Microsoft YaHei, sans-serif">
    <defs><linearGradient id="sky" x2="1" y2="1"><stop stop-color="#11152e"/><stop offset=".56" stop-color="#213760"/><stop offset="1" stop-color="#0c3742"/></linearGradient>
    <pattern id="grid" width="44" height="44" patternUnits="userSpaceOnUse"><path d="M44 0H0V44" stroke="#91cef9" stroke-opacity=".18" fill="none"/></pattern>
    <radialGradient id="star"><stop stop-color="#84fff2"/><stop offset="1" stop-color="#2cf6ff" stop-opacity="0"/></radialGradient></defs>
    <rect width="1200" height="100%" fill="url(#sky)"/><rect width="1200" height="100%" fill="url(#grid)"/>
    <g transform="translate(1015 95) rotate(-28)">${[0, 1, 2, 3].map((i) => `<ellipse rx="181" ry="56" transform="rotate(${i * 45})" fill="none" stroke="#99bcff" opacity=".42"/>`).join("")}
    <circle r="64" fill="url(#star)"/><circle r="11" fill="#ecffff"/></g>
    ${rows(["THOTH CONSOLE   /   " + t("项目理念", "PROJECT VISION")], 83, 21, 0, "#82ede2")}
    <g font-weight="700">${rows(name, 182, 49, 60, "#f8fbff")}</g>
    ${rows(words, 219 + 60 * name.length, 33, 47, "#d9ebff")}
    <path d="M75 ${base - 108}h1050" stroke="#76bbef" opacity=".5"/>
    ${rows(bottom, base - 53, 22, 32, "#83efea")}
  </svg>`;
}

function landing(p) {
  return `<section class="card plCanvas stack">
  <div class="plMark">${ic("compass")} ${esc(p.name)} · ${esc(p.id)}</div>
  <h2>${t("为当前项目补录方案", "Add a plan to this project")}</h2>
  <p>${esc(p.vision || t("补充项目目标和用户流程，让接手的 AI 了解下一步。", "Give the next AI session a goal and a flow to work from."))}</p>
  <div class="plHelp">${t("已有 ", "This project has ")}${state.tasks.length}${t(" 项任务。原记录、授权和验收条件都会保留。补录时默认不新增任务。", " tasks. Records, grants and acceptance criteria stay intact. No new tasks are selected by default.")}</div>
  <div class="plBar">${localButton("revise", t("补录当前项目", "Add plan here"), "primary", "book-open")}${btn("planNew", t("另建新项目", "Plan a separate project"), "folder-plus", "soft")}</div></section>
  <div class="plBar plExamples">${btn("planDemo", t("查看立项案例", "Kickoff example"), "compass", "link")}${localButton("changes", t("查看方案演进案例", "See how a plan evolves"), "link", "git-branch")}</div>`;
}
function comparison(d) {
  const { before, plan, diff } = d;
  const names = {
    accent: t("主题色", "Accent"),
    focus: t("重点需求", "Priority requirement"),
    kind: t("项目类型", "Project type"),
    audience: t("用户", "Audience"),
    vision: t("理念", "Vision"),
    flow: t("核心流程", "Flow"),
    launch: t("交付目标", "Launch"),
    market: t("地区", "Market"),
    options: t("功能范围", "Features"),
    customKind: t("具体形式", "Format"),
    customLaunch: t("交付说明", "Delivery goal"),
    customMarket: t("目标地区", "Target region"),
    customOptions: t("自定义能力", "Custom features"),
    extra: t("补充需求", "Requirement"),
  };
  const value = (key, p) => {
    if (!p) return key === "vision" ? state?.project?.vision : "";
    if (key === "extra") return "";
    const v = p.spec[key];
    if (key === "focus") return v ? v.title + " · " + v.accept : "";
    if (key === "customOptions") return (v || []).join(" · ");
    if (key === "options") return v.map((k) => labels().options[k]).join(" · ");
    if (key === "flow") return v.join(" → ");
    return labels()[key]?.[v] || v;
  };
  const line = (name, a, b) =>
    `<div class="plDiffRow"><b>${esc(name)}</b><span>${esc(a || "—")}</span><span>${esc(b || "—")}</span></div>`;
  let rows = diff.fields
    .filter((k) => names[k])
    .map((k) =>
      line(
        names[k],
        value(k, before),
        k === "extra"
          ? plan.tasks.filter((j) => j.custom).at(-1).title
          : value(k, plan),
      ),
    )
    .join("");
  const old = new Map(before?.architecture || []),
    next = new Map(plan.architecture);
  for (const k of new Set([...old.keys(), ...next.keys()]))
    if (old.get(k) !== next.get(k)) rows += line(k, old.get(k), next.get(k));
  const count = plan.tasks.filter((j) => j.task).length;
  return `<section class="card plDelta">
 <div class="plBar"><h2>${ic("git-branch")}${t("方案变化", "Plan changes")}</h2>${tag((before ? "v" + (plan.version - 1) + " → " : "") + "v" + plan.version, "teal")}</div>
 ${rows ? `<div class="plDiffTable">${line(t("影响范围", "Area"), before ? t("修改前", "Before") : t("原项目", "Existing"), t("本次建议", "Proposed"))}${rows}</div>` : `<p>${t("方案内容未变。可以勾选之前暂缓的任务。", "The plan is unchanged. You can queue deferred tasks.")}</p>`}
 <div class="plBar plImpact"><div>${t("继续关联 ", "Still linked ")}<b>${count}</b> · ${t("本次新增排队 ", "To queue ")}<b id="plAdded">${d.queue.length}</b></div>
 ${localButton("jobs", t("核对任务", "Review tasks"), "link", "list-checks")}</div>
 ${diff.retired.length ? `<small>${esc(diff.retired.join(" · "))}${t(" 不再关联新版，仍在原任务列表中，状态、授权和验收条件不变。", " stay in Tasks with their original status, grant and acceptance criteria, outside the revised plan.")}</small>` : ""}
 </section>`;
}
function versions(d) {
  const v = d.plan.version || 1;
  const record = d.log.find((x) => x.version === v);
  const changes = record?.labels?.join(" · ") || t("首次立项", "Initial plan");
  const ids = record?.queued?.length
    ? t(" · 已排队 ", " · Queued ") + record.queued.join(", ")
    : "";
  return `<div class="plBar plHistory"><div><b>${ic("history", 16)} ${t("方案历史", "Plan history")}</b>
 <small>${esc(changes + ids)}</small></div>
 <label><select id="plHistory" aria-label="${t("查看历史方案", "View plan history")}">${d.log.map((x, i) => `<option value="${x.version}" ${x.version === v ? "selected" : ""}>v${x.version} · ${esc(stamp(x.created))}${i === 0 ? t(" · 当前", " · Current") : ""}</option>`).join("")}</select></label>
 ${d.past ? localButton("latest", t("返回当前方案", "Current plan"), "soft") : localButton("revise", t("修订方案", "Revise plan"), "primary", "notebook-pen")}</div>`;
}

const drafts = new Map();
export function useSuggestion(project, target, spec, overwrite = false) {
  const editing = !!target;
  if (
    project !== pid ||
    (editing &&
      (!project ||
        target.project !== project ||
        target.version !== (state.plan ? state.plan.version || 1 : 0)))
  )
    throw Error("PLAN_CONFLICT");
  const view = editing ? "plan/edit" : "plan/new";
  const route = "#" + (project || "") + "/" + view;
  if (drafts.has(route) && !overwrite) return false;
  const before = editing ? state.plan : null;
  drafts.set(route, {
    route,
    lang: spec.lang,
    step: 1,
    editing,
    before,
    example: false,
    spec: structuredClone(spec),
    base: target?.version || 0,
    idea: spec.idea,
    plan: null,
    queue: [],
    extra: {},
  });
  go(view, project || "");
  return true;
}
window.addEventListener("panorama:new-plan", () =>
  drafts.delete("#" + (pid || "") + "/plan/new"),
);
let syncNotice;
export async function mount(host, project) {
  if (!$("#planStyle")) {
    const link = document.createElement("link");
    link.id = "planStyle";
    link.rel = "stylesheet";
    link.href = "/planning.css";
    document.head.append(link);
  }
  const route = location.hash,
    special = route.split("/")[2],
    demo = special === "demo",
    example = special === "changes";
  const editing =
    !!project && special === "edit" && route === "#" + project + "/plan/edit";
  const current = !!project && !special;
  const stored = current && !!state.plan;
  const blank = current && !stored;
  const alive = () =>
    host.isConnected &&
    page === "plan" &&
    project === pid &&
    location.hash === route;
  const lang = en ? "en" : "zh";
  const find = (sel) => host.querySelector(sel);
  let waiting = false,
    enabled = false;
  let d = drafts.get(route);
  if (!d || current || example || (d.lang !== lang && !d.spec)) {
    const before = editing ? state.plan : null;
    d = {
      route,
      lang,
      step: stored ? 2 : before ? 1 : 0,
      editing,
      before,
      example,
      spec: before ? structuredClone(before.spec) : null,
      base: before ? before.version || 1 : 0,
      idea:
        before?.spec.idea ||
        d?.idea ||
        (editing ? state.project.vision || state.project.name : ""),
      plan: stored ? state.plan : null,
      queue: [],
      extra: {},
    };
    if (!current && !example) drafts.set(route, d);
  }
  function error(message) {
    const el = find("#plError");
    if (!el) return;
    el.textContent = message;
    if (d.conflict)
      el.insertAdjacentHTML(
        "beforeend",
        localButton(
          "reset",
          t("丢弃草稿，重读当前方案", "Discard draft and reload"),
          "soft",
        ),
      );
    el.scrollIntoView({ block: "nearest" });
  }
  function setCount() {
    if (find("#plAdded")) find("#plAdded").textContent = String(d.queue.length);
    if (find("#plCount"))
      find("#plCount").textContent = t(
        "将排队 " + d.queue.length + " 项",
        d.queue.length + " to queue",
      );
    const create = find('[data-pl="create"]');
    if (create && release === "D28") create.disabled = !d.folder;
    const save = find('[data-pl="save"]');
    if (save)
      save.disabled =
        !!d.conflict || (!d.diff.fields.length && !d.queue.length);
  }
  function render() {
    if (!alive()) return;
    const tools =
      d.step === 2
        ? actions(
            localButton(
              "card",
              t("导出理念图", "Vision SVG"),
              "soft",
              "layers",
            ),
            localButton(
              "download",
              t("导出方案", "Export plan"),
              "soft",
              "book-open",
            ),
            stored
              ? btn(
                  "planNew",
                  t("策划新项目", "New plan"),
                  "folder-plus",
                  "soft",
                )
              : example
                ? localButton("exit", t("返回", "Back"), "quiet", "arrow-left")
                : localButton(
                    "edit",
                    t("调整方案", "Edit plan"),
                    "quiet",
                    "notebook-pen",
                  ),
          )
        : blank
          ? ""
          : localButton("exit", t("取消", "Cancel"), "quiet", "x");
    const title = example
      ? t("从预约原型到公开上线", "From prototype to launch")
      : current
        ? t("立项与方案", "Project plan")
        : editing
          ? d.before
            ? t("修订方案", "Revise plan")
            : t("补录项目方案", "Add a project plan")
          : t("策划新项目", "Plan a project");
    const subtitle = example
      ? t(
          "宠物预约小程序 · 模拟修订，可试选任务，不写入项目。",
          "Pet bookings · Explore changes and try selecting tasks. No data is saved.",
        )
      : stored
        ? d.past
          ? t(
              "历史方案只读，关联任务显示当前状态。",
              "Read-only snapshot. Linked tasks show live status.",
            )
          : t(
              "查看历史版本或调整需求，原任务记录会保留。",
              "Review past versions or change scope. Existing tasks are preserved.",
            )
        : editing || blank
          ? esc(state.project.name) +
            " · " +
            esc(project) +
            (d.base ? " · v" + d.base + " → v" + (d.base + 1) : "")
          : t(
              "为独立新项目生成建议，不影响已有项目。",
              "Plan a new independent project. Existing projects stay unchanged.",
            );
    host.innerHTML = `<div id="plRoot">${heading(title, subtitle, tools)}
    ${stored ? versions(d) : blank || example ? "" : d.before ? "" : wizardHeader(d.step)}
    <div id="plError" role="alert"></div>
    ${d.step && d.refs?.length ? `<div class="plHelp" id="plReferences"><b>${t("确认建档时保存到资源导航 · 返回想法可修改","Saved to Resources on creation · Go back to edit")}</b>
      ${d.refs.map((url,i)=>`<div class="plReference">${i+1} · ${esc(url)}</div>`).join("")}</div>` : ""}
    ${stored && !d.past && syncNotice?.project === project ? `<p class="plHelp">${esc(syncNotice.text)}</p>` : ""}
    ${blank ? landing(state.project) : d.step === 0 ? compose(d) : d.step === 1 ? editor(d.spec, d) : review(d.plan, d.queue, stored, enabled, demo, d)}
   </div>`;
    setCount();
    if (find("#planImages")) draw(find("#planImages"), d.plan, {});
    if (d.conflict) error(msg(Error("PLAN_CONFLICT")));
    const form = find("#plEdit");
    if (form)
      form.onsubmit = (e) => {
        e.preventDefault();
        e.stopPropagation();
        handle("review");
      };
    if (find("#plHistory"))
      find("#plHistory").onchange = (e) =>
        handle("version", Number(e.target.value));
  }
  function collect(form, validate = false) {
    const values = new FormData(form);
    const flow = String(values.get("flow"))
      .split(/\r?\n/)
      .map((v) => v.trim())
      .filter(Boolean);
    const title = String(values.get("requirement") || "").trim(),
      accept = String(values.get("criterion") || "").trim();
    if (
      validate &&
      (flow.length < 2 ||
        flow.length > 6 ||
        flow.some((v) => Array.from(v).length > 64))
    )
      throw Error("FLOW");
    if (validate && !!title !== !!accept) throw Error("PAIR");
    if (editing) d.extra = title || accept ? { title, accept } : {};
    if (values.has("focusTitle")) {
      values.set("focusTitle", values.get("focusTitle").trim());
      d.spec.focus = {
        title: values.get("focusTitle"),
        accept: values.get("focusAccept"),
      };
      values.delete("focusTitle");
      values.delete("focusAccept");
    }
    values.delete("requirement");
    values.delete("criterion");
    const spec = { ...d.spec, ...Object.fromEntries(values) };
    for (const key of ["customKind", "customMarket", "customLaunch"]) {
      if (!spec[key]?.trim()) delete spec[key];
    }
    const custom = String(values.get("customOptions") || "").split(/\r?\n/).map(v => v.trim().replace(/\s+/g, " ")).filter(Boolean);
    if (validate && (custom.length > 12 || custom.some(v => Array.from(v).length > 64) ||
        new Set(custom.map(v => v.toLowerCase())).size !== custom.length)) throw Error("CUSTOM_OPTIONS");
    if (custom.length) spec.customOptions = custom;
    else delete spec.customOptions;
    return {
      ...spec,
      options: values.getAll("options"),
      flow,
    };
  }
  async function preview(spec, step) {
    const revise = editing && step === 2;
    const out = await api(
      "plan",
      revise
        ? { action: "compare", project, spec, base: d.base, extra: d.extra }
        : { action: "preview", spec },
    );
    if (!alive()) return;
    const proposal = out.plan;
    if (editing && !revise) {
      proposal.spec.name = state.project.name;
      proposal.spec.id = project;
      if (state.project.vision) proposal.spec.vision = state.project.vision;
    }
    if (revise) {
      const old = d.plan?.tasks || [];
      const same = (a, b) =>
        a.phase === b.phase && a.title === b.title && a.accept === b.accept;
      d.queue = out.choices.filter((i) => {
        const j = old.findIndex((x) => same(x, proposal.tasks[i]));
        return j < 0 ? out.suggested.includes(i) : d.queue.includes(j);
      });
      d.diff = out;
    } else if (step === 2) {
      if (!d.plan || d.plan.spec.idea !== proposal.spec.idea)
        d.queue = proposal.tasks.map((_, i) => i);
      else if (d.expected !== out.expected) {
        const old = d.plan.tasks.filter((_, i) => d.queue.includes(i));
        d.queue = proposal.tasks.flatMap((q, i) =>
          old.some((x) => x.phase === q.phase && x.title === q.title)
            ? [i]
            : [],
        );
      }
    }
    if (step === 2) {
      d.plan = proposal;
      d.expected = out.expected;
    }
    if (step === 1) Object.assign(d, {answer:null,undo:null,follow:""});
    if (step === 1 && d.refs?.length) d.original = d.idea;
    d.idea = proposal.spec.idea;
    d.spec = proposal.spec;
    d.step = step;
    render();
    window.scrollTo(0, 0);
  }
  async function commit() {
    if (stored || example || d.step !== 2 || !alive() || d.conflict) return;
    busy = true;
    epoch++;
    try {
      const data = { spec: d.spec, expected: d.expected, queue: d.queue };
      let target;
      if (editing) {
        const payload = {
          project,
          command: {
            op: "plan.revise",
            expected_rev: d.diff.rev,
            request: uid(),
            data: { ...data, base: d.base, extra: d.extra },
          },
        };
        let saved;
        try {
          saved = await api("command", payload);
        } catch (e) {
          if (e.message !== "OFFLINE") throw e;
          saved = await api("command", payload);
        }
        target = project;
        const docs = saved.documents;
        syncNotice =
          docs?.warning || docs?.preserved?.length
            ? {
                project,
                text: t(
                  "方案已保存，部分文档未同步，请到架构文档核对。",
                  "Plan saved. Check Architecture for documents left unchanged.",
                ),
              }
            : null;
      } else {
        if (release === "D28") {
          if (!d.folder) throw Error("FOLDER_REQUIRED");
          if (d.refs?.length) data.references=d.refs;
          data.folder = d.folder.token;
          delete d.folder;
        }
        const created = await api("plan", { action: "confirm", ...data });
        target = created.project;
      }
      drafts.delete(route);
      if (alive()) {
        pending = false;
        filter = "all";
        history.replaceState(null, "", "#" + target + "/plan");
        window.scrollTo(0, 0);
      }
      notify(
        editing
          ? t("已保存当前项目的方案", "Plan saved to this project")
          : t("已保存新项目和立项方案", "Saved the new project and plan"),
      );
    } finally {
      busy = false;
      if (!alive()) await refresh();
    }
  }

  async function handle(action, value) {
    if (waiting || !alive() || busy) return;
    if (action === "undo" && d.undo) {
      Object.assign(d, d.undo, {undo:null});
      render();
      return;
    }
    if (action === "assist" && !editing && d.step < 2) {
      const refine = d.step === 1;
      let message = (refine ? d.follow || "" : d.idea).trim();
      let refs;
      if (!refine) {
        try { ({idea:message,refs}=separateLinks(message)); }
        catch(e) { return error(msg(e)); }
      }
      if (!message || (!refine && message.length < 2)) {
        find(refine ? "#plFollow" : "#plIdea").focus();
        return error(t("先写下你的想法或补充。","Enter your idea or a follow-up."));
      }
      try {
        if (refine && !find("#plEdit").reportValidity()) return;
        const payload = {wizard:true, lang, spec:refine ? collect(find("#plEdit"), true) : {},
          target:null, notes:"", previous:refine ? d.answer?.question || "" : "", message};
        const mod = await import("./models.js");
        if (!alive()) return;
        await mod.reviewPrompt("advisor",payload,(out,source) => {
          if (!alive()) return;
          const undo = structuredClone({spec:d.spec,step:d.step,idea:d.idea,answer:d.answer,follow:d.follow});
          if (!refine) { d.original=d.idea; d.refs=refs; }
          d.spec = out.plan.spec;
          d.idea = d.spec.idea;
          d.answer = {source,reply:out.reply,question:out.question};
          d.follow = "";
          d.undo = undo;
          d.step = 1;
          render();
          window.scrollTo(0,0);
        });
      } catch(e) { error(msg(e)); }
      return;
    }
    if (action.startsWith("sample-")) {
      d.idea = presets()[Number(action.slice(7))][1];
      render();
      find("#plIdea").focus();
      return;
    }
    if (action === "exit" || action === "reset") {
      drafts.delete(route);
      go((editing || example) && project ? "plan" : "home", project || "");
      return;
    }
    if (action === "dropFocus") {
      delete d.spec.focus;
      render();
      return;
    }
    if (action === "changes") {
      go("plan/changes", project || "");
      return;
    }
    if (action === "revise") {
      go("plan/edit", project);
      return;
    }
    if (action === "edit" || action === "idea") {
      d.step = action === "edit" ? 1 : 0;
      if (!d.step && d.refs?.length) d.idea=d.original;
      render();
      window.scrollTo(0, 0);
      return;
    }
    if (action === "jobs") {
      find(".plPhase").scrollIntoView({ block: "center" });
      return;
    }
    if (action === "toggle") {
      const boxes = [...host.querySelectorAll('[name="queue"]')],
        all = d.queue.length === boxes.length;
      d.queue = all ? [] : boxes.map((b) => Number(b.value));
      boxes.forEach((b) => (b.checked = !all));
      setCount();
      return;
    }
    if (action === "download")
      return download(
        d.plan,
        markdown(d.plan, d.queue),
        "md",
        "text/markdown;charset=utf-8",
      );
    if (action === "card")
      return download(
        d.plan,
        visionSVG(d.plan),
        "svg",
        "image/svg+xml;charset=utf-8",
      );
    const form = find("#plEdit");
    if (action === "review" && !form.reportValidity()) return;
    if (action === "suggest" && d.idea.trim().length < 2) {
      error(t("请先描述项目想法。", "Describe your idea first."));
      return;
    }
    waiting = true;
    const controls = host.querySelectorAll("button,input,select,textarea");
    try {
      const idea = action==="suggest" && !editing ? separateLinks(d.idea) : {idea:d.idea};
      if (action==="suggest" && !editing) d.refs=idea.refs;
      const spec =
        action === "review"
          ? collect(form, true)
          : d.spec?.idea === idea.idea.trim() && !d.refs?.length
            ? d.spec
            : { idea: idea.idea, lang };
      controls.forEach((b) => (b.disabled = true));
      if (action === "suggest" && spec === d.spec) {
        d.step = 1;
        render();
      } else if (action === "suggest") await preview(spec, 1);
      else if (action === "review") await preview(spec, 2);
      else if (
        (action === "create" && !editing) ||
        (action === "save" && editing)
      )
        await commit();
      else if (action === "latest" || action === "version") {
        const version = action === "latest" ? d.log[0].version : value;
        const res = await api("plan", { project, action: "history", version });
        if (!alive()) return;
        d.plan = res.plan;
        d.log = res.history;
        d.past = version !== d.log[0].version;
        render();
      }
    } catch (e) {
      if (!alive()) return;
      if (action === "create" && !d.folder && find(".dpFolder output"))
        find(".dpFolder output").textContent = t("请重新选择", "Choose a folder again");
      if (e.message === "ID_TAKEN") {
        d.step = 1;
        render();
        find('[name="id"]').focus();
      }
      if (e.message === "PLAN_CONFLICT") {
        d.conflict = true;
      }
      if (editing && ["STALE", "PLAN_STALE"].includes(e.message)) {
        d.step = 1;
        render();
        error(
          t(
            "项目刚刚有更新。草稿已保留，请重新预览变更后再保存。",
            "Project changed. Draft kept. Review changes again before saving.",
          ),
        );
        return;
      }
      error(
        e.message === "PAIR"
          ? t(
              "请同时填写补充需求和验收条件，或将两栏都留空。",
              "Complete both fields for the new requirement or leave both empty.",
            )
          : e.message === "FLOW"
            ? t(
                "请输入 2 至 6 步，每步不超过 64 个字符。",
                "Use 2 to 6 steps of up to 64 characters.",
              )
            : msg(e),
      );
    } finally {
      waiting = false;
      controls.forEach((b) => (b.disabled = false));
      if (alive()) setCount();
    }
  }
  host.onclick = (e) => {
    const picker = e.target.closest("[data-pick-folder]");
    if (picker && !waiting && !busy) {
      waiting = true;
      const create = find('[data-pl="create"]');
      create.disabled = true;
      pickProjectFolder(picker).then(folder => {
        if (folder && alive()) {
          d.folder = folder;
          find("#plError").textContent = "";
        }
      }).catch(e => { if (alive()) error(msg(e)); }).finally(() => {
        waiting = false;
        if (alive()) setCount();
      });
      return;
    }
    const toggle = e.target.closest("[data-detail]");
    if (toggle) {
      const input = find("#" + toggle.dataset.detail);
      input.hidden = !input.hidden;
      toggle.setAttribute("aria-expanded", String(!input.hidden));
      toggle.textContent = input.hidden ? t("＋ 自定义", "+ Custom") : t("移除自定义", "Remove detail");
      if (input.hidden) {
        input.value = "";
        d.spec = collect(input.form);
      } else input.focus();
      return;
    }
    const target = e.target.closest("[data-pl]");
    if (target) handle(target.dataset.pl);
  };
  host.oninput = (e) => {
    if (e.target.id === "plFollow") d.follow = e.target.value;
    if (e.target.id === "plIdea") {
      d.idea = e.target.value;
      find("#plLimit").textContent = d.idea.length + " / 400";
    }
    if (e.target.form?.id === "plEdit") d.spec = collect(e.target.form);
    if (e.target.name === "queue") {
      d.queue = [...host.querySelectorAll('[name="queue"]:checked')].map((b) =>
        Number(b.value),
      );
      setCount();
    }
  };
  if (stored) {
    const [res, log] = await Promise.all([
      api("launch", { project }),
      api("plan", { action: "history", project }),
    ]);
    enabled = res.enabled;
    d.log = log.history;
    if (d.log[0]?.version !== (d.plan.version || 1)) {
      if (alive()) await refresh();
      return;
    }
  } else if (example) {
    const res = await api("plan", { action: "example", lang });
    Object.assign(d, {
      diff: res,
      plan: res.plan,
      before: res.before,
      queue: res.suggested,
      step: 2,
    });
  } else if (demo && !d.plan) {
    d.idea = presets()[0][1];
    await preview({ idea: d.idea, lang }, 2);
    return;
  } else if (editing && d.base !== (state.plan ? state.plan.version || 1 : 0)) {
    d.conflict = true;
  }
  render();
}
