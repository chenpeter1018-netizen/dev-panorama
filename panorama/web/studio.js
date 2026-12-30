// D17. Only explicit saves leave this tab. Use the existing advisor for all edits.
const stages = () => [
  t("明确目标", "Goals"),
  t("对比路线", "Options"),
  t("验收条件", "Acceptance"),
  t("核对方案", "Review"),
];
const methods = () => ({
  local: t("通用策划 · 一次一问", "General · one question at a time"),
  superpowers: "Superpowers · brainstorming",
  essentials: "developer-essentials · E2E",
  ...(["D18","D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? {bmad: "BMAD Method · " + t("用户故事", "User story")} : {}),
  ecc: "ECC · planner",
});
const when = (v) =>
  new Date(v).toLocaleString(en ? "en-US" : "zh-CN", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
const phase = (d) => d.stage ?? 0;
const tabIds = ["coach", "shelf", "archive", "relay"];
const action = (key, label, cls = "soft", icon = "") =>
  `<button type="button" data-adv="st.${key}" class="${cls}">${icon ? ic(icon, 16) : ""}${label}</button>`;
const select = (id, options, chosen) =>
  `<select id="${id}">${Object.entries(options)
    .map(
      ([k, v]) =>
        `<option value="${esc(k)}" ${k === chosen ? "selected" : ""}>${esc(v)}</option>`,
    )
    .join("")}</select>`;
const show = (v) => esc(v || "—");
const header = (name) =>
  `<div class="adBar"><h2>${name}</h2>${action("close", t("收起", "Close"), "quiet", "x")}</div>`;
const launchCopy = () => ({
  prototype: [
    t("用样例走通主流程", "Walk through the flow with sample data"),
    t(
      "适合先验证需求。真实账号、数据与外部服务仍需后续验证。",
      "Test the idea quickly. Live accounts, data and services still need validation.",
    ),
  ],
  team: [
    t("用小范围试用收集反馈", "Gather feedback in a limited pilot"),
    t(
      "适合团队验证。需要准备访问权限、测试数据和问题反馈渠道。",
      "Prepare access, test data and a feedback channel for a small group.",
    ),
  ],
  public: [
    t("面向真实用户发布", "Launch for real users"),
    t(
      "能验证完整体验。上线前需核对服务、发布要求、监控与回退。",
      "Validate the entire experience. Check services, release requirements, monitoring and rollback first.",
    ),
  ],
});
function stats(p) {
  return `<div class="stStats"><span>${t("建议任务", "Tasks")} <b>${p.tasks.length}</b></span><span>${t("准备项", "Prerequisites")} <b>${p.checklist.length}</b></span><span>${t("架构项", "Components")} <b>${p.architecture.length}</b></span></div>`;
}
function pathCard(p, i, d, f) {
  const k = p.spec.launch,
    copy = launchCopy()[k],
    chosen = d.plan.spec.launch === k;
  return `<article class="stRoute ${chosen ? "stActive" : ""}"><div class="adBar"><b><em>${i ? "B" : "A"}</em>${f.launch[k]}</b>${chosen ? tag(t("当前方向", "Current"), "teal") : ""}</div>
  <strong>${copy[0]}</strong><p>${copy[1]}</p>
  <div class="stFacts">${[...p.architecture.slice(1), [t("交付检查", "Review"), p.tasks.at(-1).title]].map(([k, v]) => `<div><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>
  <details><summary>${t("查看准备清单和技术建议", "See prerequisites and architecture")}</summary>
  ${[...p.checklist, ...p.architecture].map(([label, value]) => `<p><b>${esc(label)}</b> · ${esc(value)}</p>`).join("")}
  </details>
  ${action("pick" + i, t("选用", "Choose") + " " + (i ? "B" : "A"), chosen ? "primary" : "soft", "arrow-right")}</article>`;
}
function coach(d, f, choices) {
  const stage = phase(d),
    s = d.plan.spec;
  const nav = `<div class="stSteps">${stages()
    .map((label, i) =>
      action(
        "step" + i,
        `<b>${i + 1}</b>${label}`,
        stage === i ? "stCurrent" : "quiet",
      ),
    )
    .join("")}</div>`;
  let form;
  if (stage === 0)
    form = `<div class="adPair"><label>${t("谁最需要这个产品？", "Who needs this the most?")}<input id="stAudience" maxlength="120" value="${esc(s.audience)}"></label>
 <label>${t("希望替他们解决什么问题？", "What problem should it solve?")}<textarea id="stVision" maxlength="300" rows="2">${esc(s.vision)}</textarea></label></div>
 <div class="adBar"><small>${t("先明确目标。每一步都可回看，只有点「应用」才更新草稿。", "Clarify the goal first. Apply changes before moving between steps.")}</small>${action("goals", t("应用并比较路线", "Apply & compare"), "primary", "arrow-right")}</div>`;
  if (stage === 1)
    form = `<div class="adBar"><div><b>${t("首版要交付到哪一步？", "What should the first release deliver?")}</b>
 <p>${esc(s.flow.join(" → "))}</p></div>${action("switch", choices[1].spec.launch === "public" ? t("改与内部试用对比", "Compare with a pilot") : t("改与公开发布对比", "Compare with public launch"), "quiet", "git-compare-arrows")}</div>
 <div class="adPair">${choices.map((p, i) => pathCard(p, i, d, f)).join("")}</div>
 <small>${t("功能范围保持相同。建议先验证最不确定的步骤，已有试用反馈时再考虑发布。", "Both routes keep the same features. Test the riskiest step before releasing.")}</small>`;
  if (stage === 2)
    form = `<div class="adPair"><label>${t("第一版最不能缺少什么？", "What must work in the first release?")}<input id="stFocus" maxlength="120" value="${esc(s.focus?.title || t("完成", "Complete ") + s.flow.at(-1))}"></label>
 <label>${t("用户做了什么，看到什么，才算成功？", "What action and visible result would prove it works?")}<textarea rows="3" maxlength="500" id="stAccept">${esc(s.focus?.accept || (en ? "After " + s.flow[0] + ", the user reaches " + s.flow.at(-1) + " and can verify the result." : "用户从「" + s.flow[0] + "」开始，完成「" + s.flow.at(-1) + "」后能核对结果。"))}</textarea></label></div>
 <div class="adBar"><small>${t("应用后会生成一条可选任务，稍后再决定是否排队。", "This creates a proposed task. Choose whether to queue it later.")}</small>${action("criteria", t("应用并核对", "Apply & review"), "primary", "check")}</div>`;
  if (stage === 3)
    form = `<div class="adPair"><div><b>${esc(s.name)} · ${f.launch[s.launch]}</b><p>${esc(s.audience)} · ${esc(s.vision)}</p><p>${esc(s.flow.join(" → "))}</p>${stats(d.plan)}</div>
 <div class="stNote">${s.focus ? `<b>${esc(s.focus.title)}</b><p>${esc(s.focus.accept)}</p>` : t("尚未设置重点需求，可返回第 3 步补充。", "No priority set. Add one in step 3.")}</div></div>
 <div class="adBar"><small>${t("核对后再选择任务，此处不建档、不授权。", "Select tasks in the editor. No project creation or grant here.")}</small>
 <div class="adPills">${action("archive", t("先保存草稿", "Save first"), "soft", "folder-plus")}${action("editor", t("进入方案核对", "Open plan review"), "primary", "arrow-right")}</div></div>`;
  return header(t("深度策划", "Guided planning")) + nav + form;
}

function archive(d) {
  const name = d.saveName ?? d.plan.spec.name;
  return `${header(t("保存一份本机草稿", "Save a local draft"))}
 <label>${t("草稿名称", "Draft name")}<input id="stTitle" maxlength="80" value="${esc(name)}"></label>
 <label class="stCheck"><input id="stChat" type="checkbox" ${d.includeChat ? "checked" : ""}>${t("同时保存最近 20 条策划消息、待答问题和输入框文字", "Include the last 20 planning messages, pending question and input")}</label>
 <small>${t("每次另存一份已应用的方案和当前阶段。保存在本机，未加密。不会保存参考文件、网址栏、摘录栏、待导入回复或模型设置。请检查方案和消息中是否含有私人信息。", "Each save keeps a separate unencrypted local copy of the applied plan and step. Files, URL and excerpt fields, raw replies and model settings are excluded. Check for private data in the plan and messages.")}</small>
 <div class="adBar"><span>${t("不会创建项目或任务", "No project or tasks will be created")}</span>${action("save", t("保存到本机", "Save locally"), "primary", "folder-plus")}</div>`;
}

function compare(left, right, f) {
  const a = left.plan,
    b = right.plan;
  const rows = [
    [t("名称", "Name"), "name"],
    [t("用户", "Audience"), "audience"],
    [t("理念", "Vision"), "vision"],
    [t("类型", "Type"), "kind"],
    [t("交付", "Release"), "launch"],
    [t("地区", "Region"), "market"],
    [t("流程", "Flow"), "flow"],
    [t("功能", "Features"), "options"],
    [t("具体形式", "Delivery format"), "customKind"],
    [t("交付说明", "Delivery goal"), "customLaunch"],
    [t("目标地区", "Target region"), "customMarket"],
    [t("自定义能力", "Custom features"), "customOptions"],
    [t("重点", "Focus"), "focus"],
    [t("验收", "Acceptance"), "accept"],
    [t("主题色", "Accent"), "accent"],
  ];
  function cell(s, k) {
    if (k === "customOptions") return (s.customOptions || []).join(" · ");
    if (k === "flow") return s.flow.join(" → ");
    if (k === "options")
      return s.options.map((key) => f.options[key]).join(" · ");
    if (k === "focus") return s.focus?.title;
    if (k === "accept") return s.focus?.accept;
    return f[k]?.[s[k]] ?? s[k];
  }
  const delta = rows
    .map(([title, k]) => [title, cell(a.spec, k), cell(b.spec, k)])
    .filter(([, a, b]) => a !== b);
  return `<div class="stDiff"><div><strong>${t("差异", "Changes")} · ${delta.length}</strong><b>A · ${esc(left.title)}</b><b>B · ${esc(right.title)}</b></div>
 ${delta.map(([title, a, b]) => `<div><strong>${title}</strong><span>${show(a)}</span><span>${show(b)}</span></div>`).join("")}
 <div><strong>${t("建议任务", "Proposed tasks")}</strong><span>${a.tasks.length}</span><span>${b.tasks.length}</span></div>
 <div><strong>${t("准备项", "Prerequisites")}</strong><span>${a.checklist.length}</span><span>${b.checklist.length}</span></div></div>`;
}

function shelf(d, box, f, project) {
  const item = box.left;
  let options = Object.fromEntries(
    box.items.map((i, index) => [
      i.id,
      box.items.length -
        index +
        " · " +
        i.title +
        " · " +
        when(i.created) +
        (i.stale ? t(" · 已过期", " · outdated") : ""),
    ]),
  );
  const others = { ...options };
  if (item) delete others[item.id];
  return `${header(t("本机草稿箱", "Local drafts") + " · " + box.items.length)}
 <div class="adBar"><small>${box.global ? t("尚未创建任何项目时保存的独立草稿", "Standalone drafts saved before the first project") : d.target ? t("仅显示当前项目的修订草稿", "Only revisions for this project") : t("仅显示此工作区的新项目草稿", "Only new-project drafts in this workspace")}</small>
 ${project && !d.target ? action("global", box.global ? t("返回本项目", "Back to this project") : t("查看独立草稿", "Standalone drafts"), "quiet", "folder-open") : ""}</div>
 ${
   item
     ? `<div class="adPair"><label>${t("A · 选择要恢复的草稿", "A · Choose a draft to restore")}${select("stLeft", options, item.id)}</label>
 <label>${t("B · 比较对象", "B · Compare with")}${select("stRight", { "": t("不比较", "No comparison"), ...(d.plan ? { current: t("编辑中的草稿", "Working draft") } : {}), ...others }, box.right?.id || "")}</label></div>
 ${
   box.right
     ? compare(item, box.right, f)
     : `<div class="stNote"><b>${esc(item.plan.spec.name)} · ${f.launch[item.plan.spec.launch]} · ${stages()[item.stage]}</b><p>${esc(item.plan.spec.vision)}</p>
 <p>${esc(item.plan.spec.flow.join(" → "))}</p>${stats(item.plan)}
 ${item.history ? `<details><summary>${t("已保存的策划消息", "Saved messages")} · ${item.history.turns.length}</summary>${item.history.turns.map(([, line, who]) => `<p><b>${esc(who)}</b> · ${esc(line)}</p>`).join("")}</details>` : ""}</div>`
 }
 ${item.stale ? `<p class="stWarn">${t("基于旧版方案，仅可查看和比较。", "Based on an earlier plan. Review and compare only.")}</p>` : ""}
 <div class="adBar">${action("remove", t("删除 A", "Delete A"), "quiet")}${item.stale ? "" : action("open", t("恢复 A 到策划师", "Restore A"), "primary", "history")}</div>
 ${
   box.confirm
     ? `<div class="adCaution">${box.confirm === "open" ? t("将替换当前未保存的对话、方案和引用。确定恢复？", "Replace the unsaved chat, plan and references?") : t("仅删除 A 的本机副本，删除后无法恢复。", "Permanently delete local copy A?")}
 ${action("cancel", t("取消", "Cancel"), "quiet")}${action(box.confirm === "open" ? "restore" : "erase", box.confirm === "open" ? t("确认恢复", "Restore now") : t("确认删除", "Delete permanently"), "soft")}</div>`
     : ""
 }`
     : `<p class="stNote">${t("这里还没有草稿。先分析一句想法，再点「保存草稿」。", "No drafts here yet. Analyze an idea, then select Save draft.")}</p>`
 }`;
}

function preferredMethod(d) {
  if (!d.target || d.target.project !== state?.project.id || d.demo) return "";
  const chosen = state.capabilities || [];
  const main = ["superpowers", "ecc", "bmad"].find(id => chosen.includes(id));
  if (main) return main;
  if (chosen.includes("brainstorming")) return "superpowers";
  if (chosen.includes("essentials") || chosen.includes("e2e-testing-patterns")) return "essentials";
  return "";
}

function relay(d, out) {
  const method = d.method || "local";
  const intro = {
    local: t("聚焦下一道问题。", "Ask the next useful question."),
    superpowers: t(
      "先问清约束，再比较两种路线，等你确认。",
      "Clarify constraints, compare alternatives and wait for approval.",
    ),
    essentials: t(
      "把主流程写成一条可验证的端到端验收条件。",
      "Turn the core flow into an end-to-end acceptance test.",
    ),
    bmad: t(
      "围绕一位用户写出首版故事与验收条件。",
      "Define one user story and its acceptance criteria for the first release.",
    ),
    ecc: t(
      "检查依赖、风险和最小交付范围。",
      "Check dependencies, risk and minimum scope.",
    ),
  };
  return `${header(t("跨工具续谈", "Continue in another tool"))}
 <div class="adPair"><div class="adStack"><label>${t("本次只用一种策划方法", "Choose one planning method")}${select("stMethod", methods(), method)}</label>
 ${preferredMethod(d) ? `<small id="stPreferred">${t("项目推荐方法", "Project suggestion")} · ${esc(methods()[preferredMethod(d)])} · ${t("可单次调整", "Override for this conversation")}</small>` : ""}
 <p>${intro[method]}</p><small>${t("这里生成可复制的提示词。未安装或调用上述插件。仅包含已应用的方案摘要、阶段、本次输入与上一条模型问题。", "Prompt only. No plugins installed or invoked here. Includes selected plan fields, step, current input and last model question.")}</small>
 <small>${t("先检查右侧内容。复制给 Codex、Claude Code、DeepSeek Harness 等工具，回来后导入 JSON。", "Check the preview. Paste it into Codex, Claude Code or another assistant, then import the JSON response.")}</small></div>
 <label>${t("即将复制的完整内容", "Full clipboard preview")}<textarea id="stPrompt" readonly rows="8">${esc(out)}</textarea></label></div>
 <div class="adBar">${action("import", t("导入工具回复", "Import reply"), "soft", "arrow-left")}${action("copy", t("复制续谈提示词", "Copy continuation prompt"), "primary", "copy")}</div>`;
}

export function studio({
  project,
  current,
  find,
  alive,
  render,
  restore,
  analyze,
  run,
  flavors,
}) {
  let choices = [],
    box = {},
    preview = "";
  function panel(d) {
    const f = flavors(),
      tab = d.tab;
    const btn = (id, label, icon) =>
      action(id, label, tab === id ? "soft" : "quiet", icon);
    const toolbar = `<div class="stBar"><div class="stGroup">${btn("coach", t("深度策划", "Guided planning"), "route")}${d.plan ? btn("relay", t("跨工具续谈", "Continue elsewhere"), "messages-square") : ""}</div>
    <div class="stGroup">${d.plan ? btn("archive", t("保存草稿", "Save draft"), "folder-plus") : ""}${!d.demo ? btn("shelf", t("草稿箱", "Drafts"), "folder-open") : ""}</div></div>`;
    if (!tabIds.includes(tab)) return toolbar;
    const body =
      tab === "archive"
        ? archive(d)
        : tab === "relay"
          ? relay(d, preview)
          : tab === "coach"
            ? coach(d, f, choices)
            : shelf(d, box, f, project);
    return toolbar + `<section class="card adPanel stPanel">${body}</section>`;
  }
  function scope(d, global = false) {
    return {
      host: global ? null : project || null,
      mode: d.target ? "active" : "new",
    };
  }
  function apiDraft(d, action, extra = {}, global = false) {
    return api("drafts", { action, ...scope(d, global), ...extra });
  }
  function base(d) {
    return { base: d.target?.version ?? null, spec: d.plan.spec };
  }
  async function read(d, id, global) {
    return apiDraft(d, "read", { id }, global);
  }
  async function list(d, global = false) {
    const { items } = await apiDraft(d, "list", {}, global);
    const left = items.length ? await read(d, items[0].id, global) : null;
    if (!alive()) return;
    box = { items, global, left };
    d.tab = "shelf";
  }
  async function guide(d, step, alternative) {
    if (step === 1) {
      const input = base(d);
      if (alternative) input.spec = { ...input.spec, launch: alternative };
      const out = await apiDraft(d, "paths", input);
      if (!alive()) return;
      choices = out.choices;
    }
    d.tab = "coach";
    d.stage = step;
  }
  async function makeRelay(d, method) {
    const out = await apiDraft(d, "handoff", {
      ...base(d),
      stage: phase(d),
      method,
      message: d.idea.trim(),
      previous: d.previous || "",
    });
    if (!alive()) return;
    d.method = method;
    preview = out.prompt;
    d.tab = "relay";
  }
  async function handle(id, arg) {
    const d = current();
    const val = (id) => find("#" + id).value.trim();
    if (id === "close" || (tabIds.includes(id) && id === d.tab)) d.tab = "";
    else if (id === "coach") {
      if (!d.plan) {
        if (!d.idea.trim()) {
          d.tab = "";
          render();
          find("#advMessage").focus();
          notify(
            t(
              "先输入一句想法，再点深度策划。",
              "Type an idea, then choose Guided planning.",
            ),
          );
          return;
        }
        await analyze();
        if (!alive()) return;
      }
      await guide(d, phase(d));
    } else if (id.startsWith("step")) await guide(d, Number(id.at(-1)));
    else if (id === "goals") {
      await analyze(
        "draft",
        { vision: val("stVision"), audience: val("stAudience") },
        t("明确目标用户和价值", "Clarify audience and value"),
      );
      if (!alive()) return;
      await guide(d, 1);
    } else if (id === "switch")
      await guide(
        d,
        1,
        choices[1].spec.launch === "public" ? "team" : "public",
      );
    else if (id.startsWith("pick")) {
      const launch = choices[Number(id.at(-1))].spec.launch;
      await analyze(
        "draft",
        { launch },
        t("选择路线 · ", "Choose route · ") + flavors().launch[launch],
      );
      if (!alive()) return;
      d.asked = [...new Set([...d.asked, "launch"])];
      await guide(d, 2);
    } else if (id === "criteria") {
      const focus = { title: val("stFocus"), accept: val("stAccept") };
      await analyze(
        "draft",
        { focus },
        t("应用验收条件", "Apply acceptance criterion"),
      );
      if (!alive()) return;
      await guide(d, 3);
    } else if (id === "editor") return run("use");
    else if (id === "archive") {
      d.includeChat = false;
      d.saveName = d.plan.spec.name.slice(0, 80);
      d.tab = "archive";
    } else if (id === "save") {
      const history = find("#stChat").checked
        ? {
            turns: d.turns.slice(-20),
            previous: d.previous || "",
            pending: d.idea.trim(),
          }
        : null;
      const item = await apiDraft(d, "save", {
        ...base(d),
        asked: [...new Set(d.asked)],
        stage: phase(d),
        method: d.method || "local",
        title: val("stTitle"),
        history,
      });
      if (!alive()) return;
      d.tab = "";
      notify(
        t("已保存到本机草稿箱 · ", "Saved to local drafts · ") + item.title,
      );
    } else if (id === "shelf") await list(d);
    else if (id === "global") await list(d, !box.global);
    else if (id === "left") {
      const left = await read(d, arg, box.global);
      if (!alive()) return;
      box = { items: box.items, global: box.global, left };
    } else if (id === "right") {
      box.right =
        arg === "current"
          ? { id: "current", title: t("编辑中", "Working draft"), plan: d.plan }
          : arg
            ? await read(d, arg, box.global)
            : null;
      box.confirm = "";
    } else if (id === "open" || id === "remove") box.confirm = id;
    else if (id === "cancel") box.confirm = "";
    else if (id === "erase" && box.confirm === "remove") {
      await apiDraft(d, "delete", { id: box.left.id }, box.global);
      if (!alive()) return;
      await list(d, box.global);
    } else if (id === "restore" && box.confirm === "open") {
      const rec = await read(d, box.left.id, box.global);
      if (!alive()) return;
      if (rec.stale) throw Error("PLAN_CONFLICT");
      restore(rec);
      box = {};
      preview = "";
      choices = [];
      notify(t("已恢复 · ", "Restored · ") + rec.title);
    } else if (id === "relay" || id === "method")
      await makeRelay(d, arg || d.method || preferredMethod(d) || "local");
    else if (id === "copy") {
      if (!preview || preview !== find("#stPrompt").value)
        throw Error("ADVISOR_STALE");
      await navigator.clipboard.writeText(preview);
      notify(t("续谈提示词已复制", "Continuation prompt copied"));
      return;
    } else if (id === "import") {
      d.tab = "tools";
      d.review = null;
      d.raw = "";
    }
    render();
    if (id === "import") find("#adRaw")?.focus();
    else if (id !== "restore")
      find(".stPanel")?.scrollIntoView({ block: "nearest" });
  }
  function invalidate(d) {
    if (d.tab === "relay") {
      preview = "";
      find("#stPrompt")?.remove();
      find('[data-adv="st.copy"]')?.remove();
      d.tab = "";
      find(".stPanel")?.remove();
    }
  }
  return {
    panel,
    handle,
    invalidate,
    drop(d) {
      if (tabIds.includes(d.tab)) d.tab = "";
      box = {};
      preview = "";
      choices = [];
    },
  };
}
