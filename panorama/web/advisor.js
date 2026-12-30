import { draw } from "./visuals.js";
import { useSuggestion } from "./planning.js";

const sessions = new Map(),
  activeScopes = new Set();
const flavors = () => ({
  launch: {
    prototype: t("先做原型", "Prototype"),
    team: t("内部试用", "Internal trial"),
    public: t("公开发布", "Public launch"),
  },
  market: {
    cn: t("中国大陆", "Mainland China"),
    global: t("海外 / 多地区", "International"),
    unsure: t("暂不确定", "Undecided"),
  },
  kind: {
    web: t("网站", "Website"),
    mini: t("小程序", "Mini program"),
    app: t("应用", "App"),
    saas: "SaaS",
    cli: t("命令行", "CLI"),
    skill: "Skill",
  },
  options: {
    data: t("存储", "Storage"),
    accounts: t("登录", "Accounts"),
    files: t("上传", "Uploads"),
    payment: t("支付", "Payments"),
    notify: t("通知", "Notifications"),
    ai: t("模型", "AI"),
  },
});
const presets = () => [
  [
    t("宠物预约小程序", "Pet bookings"),
    t(
      "我想做宠物预约小程序，顾客选时段，门店收到通知。",
      "A pet booking mini program with time slots and shop notifications.",
    ),
  ],
  [
    t("摄影作品网站", "Portfolio"),
    t(
      "面向海外公开发布摄影作品网站，按主题浏览作品。",
      "Build an international photography portfolio website for a public launch.",
    ),
  ],
  [
    t("整理资料的 Skill", "Document Skill"),
    t(
      "做一个归档 Markdown 文档、自动生成目录的 Skill。",
      "Build a Skill to organize Markdown files and generate an index.",
    ),
  ],
];
const act = (id, label, cls = "soft", icon = "") =>
  `<button type="button" data-adv="${id}" class="${cls}">${icon ? ic(icon, 16) : ""}${label}</button>`;
function fresh(target, idea = "", demo = false) {
  return {
    target,
    idea,
    plan: null,
    lang: en ? "en" : "zh",
    notes: "",
    source: "",
    seen: "",
    ...modelSettings(),
    raw: "",
    turns: [],
    asked: [],
    tab: "",
    image: null,
    view: {},
    demo,
  };
}
function question(d) {
  const s = d.plan?.spec;
  if (!s) return "";
  const opts = flavors();
  const choose = (field) =>
    Object.entries(opts[field])
      .map(([k, v]) =>
        act(field + "." + k, v, s[field] === k ? "soft" : "quiet"),
      )
      .join("");
  const open = !d.asked.includes("launch")
    ? "launch"
    : !d.asked.includes("market") && s.launch === "public"
      ? "market"
      : !d.asked.includes("options")
        ? "options"
        : "done";
  const ask = {
    launch: t("这次要做到哪一步？", "How far should this version go?"),
    market: t("准备先在哪个地区发布？", "Where will you launch first?"),
    options: t(
      "哪些功能需要保留？点一下就能增减。",
      "Which features should stay? Toggle any below.",
    ),
    done: t(
      "还有什么需求？也可以开始核对完整方案。",
      "Any other changes? You can also review the full plan.",
    ),
  };
  const choices =
    open === "done"
      ? ""
      : open === "options"
        ? act("asked", t("选好了", "Done"), "soft")
        : choose(open);
  return `<div class="adQuestion"><b>${ask[open]}</b><div class="adPills">${choices}</div></div>`;
}
function brief(d) {
  const p = d.plan;
  if (!p)
    return `<div class="adEmpty"><div class="adOrbit">${ic("layers", 38)}</div>
 <h2>${t("在动手写代码前，先看见成果", "See the result before you build")}</h2>
 <p>${t("一起确定主流程，预览界面、架构和上线准备。", "Set the flow, preview a screen and explore the architecture.")}</p>
 ${act("demo", t("体验预约案例", "Try the booking example"), "soft", "compass")}</div>`;
  const s = p.spec,
    f = flavors(),
    bits = s.options.map((k) => f.options[k]).join(" · ");
  return `<div class="adTitle"><div><b>${esc(s.name)}</b><small>${[f.kind[s.kind], f.launch[s.launch], f.market[s.market]].join(" · ")}</small></div>${tag(t("草稿", "Draft"), "teal")}</div>
 <p class="adVision">${esc(s.vision)}</p>
 <div class="artBox" id="advArt"></div>
 <details class="adDetails"><summary>${t("上线与开发准备", "Prerequisites")} · ${p.checklist.length}</summary>
 ${p.checklist.map(([k, v]) => `<p><b>${esc(k)}</b> ${esc(v)}</p>`).join("")}</details>
 ${s.focus ? `<p class="adFocus"><b>${esc(s.focus.title)}</b><br>${esc(s.focus.accept)}</p>` : ""}
 <div class="adApprove"><small>${t("下一步可修改方案和选择任务。此处不会建档或授权。", "Review and select tasks next. No project or grant is created here.")}</small>
 ${act("use", d.target ? t("核对当前项目方案", "Review for this project") : t("核对新项目方案", "Review new project"), "primary", "arrow-right")}</div>
 ${d.overwrite ? `<div class="adCaution">${t("此项目已有未保存的编辑草稿。替换只影响草稿。", "An unsaved editor draft exists. Only that draft will be replaced.")}${act("replace", t("替换编辑草稿", "Replace draft"), "soft")}${act("keep", t("保留", "Keep"), "quiet")}</div>` : ""}`;
}
function talk(d) {
  const s = d.plan?.spec;
  const prompt = s
    ? t("例如，再加在线支付，暂时不要登录", "Try adding payment without login")
    : t(
        "例如，做一个宠物预约小程序，顾客选时段，门店收到通知。",
        "A booking app where customers choose a time and staff receive notifications.",
      );
  return `<div class="adTitle"><div>${ic("bot", 20)}<b>${t("策划对话", "Conversation")}</b></div>
 ${act("tools", t("模型与工具", "Models & tools"), "quiet", "square-terminal")}</div>
 <div id="adChat" aria-live="polite">${
   d.turns.length
     ? d.turns
         .map(
           ([role, content, source]) =>
             `<div class="adBubble ${role}"><small>${esc(source)}</small><div>${esc(content)}</div></div>`,
         )
         .join("")
     : d.restored
       ? `<div class="adGreeting"><b>${t("已恢复", "Restored")} · ${esc(d.restored)}</b><p>${t("没有保存历史对话。可继续输入或点「深度策划」回到上一步。", "No chat was saved. Continue typing or reopen Guided planning to resume.")}</p></div>`
       : `<div class="adGreeting"><b>${t("想为谁解决什么问题？", "Who is this for? What do they need?")}</b><p>${t("可以从一句话开始，或选择已有想法和资料。", "Start with one sentence, an idea or reference material.")}</p>
 <div class="adPills">${presets()
   .map(([name], i) => act("sample." + i, name))
   .join("")}</div></div>`
 }</div>
 ${question(d)}
 ${
   s
     ? `<div class="adPills adOpts">${Object.entries(flavors().options)
         .map(([k, v]) =>
           act(
             "opt." + k,
             (s.options.includes(k) ? "✓ " : "＋ ") + v,
             s.options.includes(k) ? "soft chosen" : "quiet",
           ),
         )
         .join("")}</div>`
     : ""
 }
 <div class="adInput">
 <textarea id="advMessage" aria-label="${t("策划消息", "Message")}" maxlength="400" rows="3" placeholder="${prompt}">${esc(d.idea)}</textarea>
 <div class="adBar">${act("refs", t("参考资料", "References") + (d.notes || d.source || d.image ? " •" : ""), "quiet", "book-open")}${act("send", t("本地分析", "Use rules"), "soft")}${release === "D28" ? act("assist",t("让 AI 分析","Ask AI"),"primary","bot") : ""}</div></div>
 <small>${t("默认使用本机规则。输入「目标用户：…」「理念：…」或用 → 描述流程。模型调用需另行确认。", "Rules by default. Try “Audience: …”, “Vision: …” or steps separated by →. Model calls require a separate review.")}</small>
 ${
   s
     ? `<details class="adDetails"><summary>${t("调整交付方式与重点需求", "Delivery & priority requirement")}</summary>
 <div class="adFields">${["kind", "launch", "market"]
   .map(
     (k, i) =>
       `<label>${[t("类型", "Type"), t("目标", "Goal"), t("地区", "Market")][i]}<select id="ad-${k}">${Object.entries(
         flavors()[k],
       )
         .map(
           ([id, v]) =>
             `<option value="${id}" ${s[k] === id ? "selected" : ""}>${v}</option>`,
         )
         .join("")}</select></label>`,
   )
   .join("")}</div>
 <label>${t("重点需求（可选）", "Priority requirement (optional)")}<input id="adFocus" maxlength="120" value="${esc(s.focus?.title)}"></label>
 <label>${t("对应验收条件", "Acceptance criterion")}<input id="adAccept" maxlength="500" value="${esc(s.focus?.accept)}"></label>${act("fields", t("更新草稿", "Update draft"))}</details>`
     : ""
 }`;
}

function refs(d) {
  const ideas = (state?.ideas || []).filter((i) => !i.task);
  const links = (state?.resources || []).filter((r) => r.kind === "link");
  const select = (name, rows) =>
    `<select aria-label="${name}" id="adSources"><option value="">${name}</option>${rows.map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join("")}</select>`;
  const rows = [
    ...ideas.map((v) => ["idea." + v.id, t("想法 · ", "Idea · ") + v.title]),
    ...links.map((v) => ["link." + v.id, t("网址 · ", "Link · ") + v.name]),
    ...(d.docs || []).map((v) => [
      "doc." + v.id,
      t("知识库 · ", "Library · ") + v.path,
    ]),
  ];
  return `<section class="card adPanel">
  <div class="adBar"><h2>${t("选择参考资料", "Choose references")}</h2>${act("close", t("收起", "Close"), "quiet", "x")}</div>
  <div class="adPair"><div class="adStack">${rows.length ? select(t("选择想法、资源或知识库文件", "Select an idea, link or library file"), rows) : ""}
  <label>${t("参考网址 · 仅本页记录，不会访问", "Reference URL · tab only, never fetched")}<input id="adUrl" maxlength="512" placeholder="https://example.com" value="${esc(d.source)}"></label>
  <label>${t("参考图片 · 仅在本机提取主题色", "Reference image · local accent sampling only")}<input id="adFile" type="file" accept="image/png,image/jpeg,image/webp"></label>
  ${d.image ? `<div class="adBar"><img id="adThumb" alt="${t("参考图片", "Reference image")}"><input aria-label="${t("调整配色", "Choose accent")}" type="color" id="adColor" value="${esc(d.image.color)}">${act("clearImage", t("移除图片", "Remove image"), "quiet")}</div>` : ""}
  </div><div class="adStack"><label>${t("参考摘录 · 可编辑，最多 1400 字", "Editable excerpt · up to 1,400 characters")}<textarea rows="5" id="adNotes" maxlength="1400" placeholder="${t("粘贴值得借鉴的功能，或写下图片、网站中喜欢的部分。", "Describe the features, layout or details you want to borrow.")}">${esc(d.notes)}</textarea></label>
  <small>${t("选入知识库文件时先取开头片段，可以修改。图片和网址不会附在提示词中。请删去敏感内容。", "Review the opening excerpt. Images and URLs are excluded from prompts. Remove sensitive details.")}</small>
  <div class="adBar">${act("clearRefs", t("清除引用", "Clear references"), "quiet")}${act("applyRefs", t("应用参考", "Apply references"), "primary")}</div>
  </div></div></section>`;
}
function toolsPanel(d) {
  return `<section class="card adPanel"><div class="adBar"><h2>${t("模型与工具", "Models & tools")}</h2>${act("close", t("收起", "Close"), "quiet", "x")}</div>
 <div class="adPair"><div class="adStack"><b>${t("使用已安装的 AI 工具", "Use an existing AI tool")}</b>
 <small>${t("先预览，再复制给 Codex、Claude 或其他工具。将回复粘贴回来，检查建议后再建档。", "Review and copy to Codex, Claude or another tool. Paste its response to review the draft.")}</small>
 ${!d.idea.trim() && d.lastInput ? act("recall", t("带回上一条输入", "Reuse last message"), "quiet") : ""}
 ${act("prompt", t("预览策划提示词", "Preview prompt"), "soft", "book-open")}
 ${d.review ? `<textarea readonly id="adPrompt" rows="6" aria-label="Prompt">${esc(d.review.prompt)}</textarea>${act("copy", t("复制策划提示词", "Copy prompt"), "soft", "copy")}` : ""}
 ${["D17","D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) ? `<label>${t("回复来源 · 手动标注", "Source · self-reported")}<select id="adPlatform"><option value="">${t("其他工具 / 未注明", "Other / unspecified")}</option>${["Codex", "Claude Code", "DeepSeek Harness", "OpenCode", "OpenClaw"].map((v) => `<option ${v === d.platform ? "selected" : ""}>${v}</option>`).join("")}</select></label>` : ""}
 <label>${t("粘贴 AI 返回的 JSON", "Paste JSON from the AI")}<textarea id="adRaw" rows="3" maxlength="12000" placeholder='{"suggestions":{"kind":"mini"}}'>${esc(d.raw)}</textarea></label>
 ${act("import", t("导入建议到草稿", "Import suggestions"), "primary", "arrow-right")}
 </div><div class="adStack">
 ${d.claude ? `<b>Claude API · ${esc(d.model)}</b><small>${t("调用会把预览内容发送给 Anthropic，可能产生费用。","Sends previewed text to Anthropic. Charges may apply.")}</small>${d.review ? act("model", t("确认发送给 Claude API","Send to Claude API"),"primary","bot") : ""}` : `
 <b>${t("连接本机模型", "Connect a local model")}</b>
 <small>${t("使用已运行的兼容服务。不填 API Key，只向下方地址发送左侧预览中的纯文本。仅连接你信任的服务。", "Use a running compatible server. No API key. Only the reviewed prompt text is sent. Connect to a trusted service.")}</small>
 <label>${t("本机端口", "Local port")}<input id="adPort" type="number" min="1024" max="65535" value="${esc(d.port)}"></label>
 <label>${t("模型名称", "Model name")}<input id="adModel" maxlength="100" value="${esc(d.model)}" placeholder="model-name"></label>
 <code id="adAddress">http://127.0.0.1:${esc(d.port)}/v1/chat/completions</code>
 ${d.review ? act("model", t("确认发送给本机模型", "Send to local model"), "primary", "bot") : `<small>${t("请先预览策划提示词。", "Preview the prompt first.")}</small>`}
 `}
 </div></div></section>`;
}

async function sampleImage(blob) {
  if (
    !/^image\/(png|jpeg|webp)$/.test(blob.type) ||
    blob.size > 5 * 1024 * 1024
  )
    throw Error("BAD_FILE");
  const img = await createImageBitmap(blob, {
    resizeWidth: 32,
    resizeHeight: 32,
  });
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 32;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(img, 0, 0, 32, 32);
  img.close();
  const pixels = ctx.getImageData(0, 0, 32, 32).data;
  const colors = new Map();
  for (let i = 0; i < pixels.length; i += 4) {
    if (pixels[i + 3] < 128) continue;
    const rgb = [pixels[i], pixels[i + 1], pixels[i + 2]];
    const bucket = rgb.map((v) => v >> 5).join("");
    const current = colors.get(bucket) || { score: 0, rgb };
    current.score += Math.max(...rgb) - Math.min(...rgb) + 5;
    colors.set(bucket, current);
  }
  const winner = [...colors.values()].sort((a, b) => b.score - a.score)[0];
  if (!winner) throw Error("BAD_FILE");
  return {
    url: URL.createObjectURL(blob),
    color:
      "#" + winner.rgb.map((v) => v.toString(16).padStart(2, "0")).join(""),
  };
}

export async function mount(host, project, ideaId) {
  const route = location.hash,
    comparison = ["D17","D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release) && route.endsWith("/compare"),
    demo = route.endsWith("/demo") || comparison,
    key = project || "";
  const alive = () =>
    host.isConnected &&
    pid === project &&
    page === "advisor" &&
    route === location.hash;
  const find = (s) => host.querySelector(s);
  const item = state?.ideas.find((v) => v.id === ideaId);
  const target = () =>
    project
      ? { project, version: state.plan ? state.plan.version || 1 : 0 }
      : null;
  function selectScope(active, reset = false) {
    if (!demo) {
      if (active) activeScopes.add(key);
      else activeScopes.delete(key);
    }
    const sessionKey = key + (demo ? "/demo" : active ? "/active" : "/new");
    let draft = sessions.get(sessionKey);
    if (!draft || reset || (demo && draft.lang !== (en ? "en" : "zh"))) {
      if (draft?.image) URL.revokeObjectURL(draft.image.url);
      draft = fresh(active ? target() : null, "", demo);
      sessions.set(sessionKey, draft);
    }
    return draft;
  }
  let d = selectScope(
    !demo &&
      !!project &&
      (item ? true : ideaId === "new" ? false : activeScopes.has(key)),
  );
  if (item) {
    d.idea = item.title.slice(0, 400);
    d.review = null;
  }
  const workbench =
    ["D17","D18", "D19", "D20", "D21", "D22", "D23", "D24", "D25", "D26", "D27", "D28"].includes(release)
      ? (await import("./studio.js")).studio({
          project,
          current: () => d,
          find,
          alive,
          render,
          analyze,
          run,
          flavors,
          restore(rec) {
            const active = !!d.target;
            if (active && rec.base !== target().version)
              throw Error("PLAN_CONFLICT");
            const previous = rec.history;
            d = selectScope(active, true);
            Object.assign(d, {
              plan: rec.plan,
              lang: rec.plan.spec.lang,
              stage: rec.stage,
              method: rec.method,
              asked: rec.asked,
              idea: previous?.pending || "",
              turns: previous?.turns || [],
              previous: previous?.previous || "",
              restored: rec.title,
            });
          },
        })
      : null;
  if (!alive()) return;
  workbench?.drop(d);
  let waiting = false;
  if (release === "D28") {
    Object.assign(d, {claude:false}, modelSettings());
    const changed = e => {
      Object.assign(d,{claude:false},e.detail);
      if (alive() && !waiting) render();
    };
    document.addEventListener("dp-model", changed);
    new MutationObserver(function(_, observer) {
      if (!host.isConnected) {
        observer.disconnect();
        document.removeEventListener("dp-model", changed);
      }
    }).observe(document.querySelector("main"), {childList:true});
  }
  function render() {
    if (!alive()) return;
    const choose =
      project && !demo
        ? `<div class="adMode">${act("new", t("新项目", "New project"), d.target ? "quiet" : "soft")}${act("here", t("当前项目", "This project"), d.target ? "soft" : "quiet")}</div>`
        : "";
    const stale = d.target && d.target.version !== target().version;
    const label = d.target
      ? esc(state.project.name) +
        " · " +
        (d.target.version ? "v" + d.target.version : t("补录方案", "Add plan"))
      : demo
        ? t(
            "体验案例 · 仅预览，确认前不写入项目",
            "Example · preview only until confirmed",
          )
        : t(
            "从一个想法开始，边讨论边看方案。",
            "Start with an idea and see the plan take shape.",
          );
    host.innerHTML = `<div id="advisor">${heading(t("AI 项目策划师", "AI project planner"), label, actions(choose, demo ? act("exit", t("返回", "Back"), "quiet", "arrow-left") : act("demo", t("案例", "Example"), "quiet", "compass"), act("reset", t("清空", "Clear"), "quiet", "refresh-cw")))}
    ${workbench?.panel(d) || ""}
    <div id="adError" role="alert"></div>
    ${stale ? `<div class="adCaution">${t("当前项目已有更新。核对旧草稿后，点击清空，重新从最新方案开始。", "The project plan changed. Review this earlier draft, then clear it to use the latest plan.")}</div>` : ""}
    ${d.reset ? `<div class="adCaution">${t("清空本次对话、草稿和引用？已保存的项目不会受影响。", "Clear this chat, draft and references? Saved projects stay intact.")}${act("confirmReset", t("清空当前草稿", "Clear draft"))}${act("keep", t("取消", "Cancel"), "quiet")}</div>` : ""}
    ${d.tab === "refs" ? refs(d) : d.tab === "tools" ? toolsPanel(d) : ""}
    <div class="adGrid"><section class="card adTalk">${talk(d)}</section>
    <section class="card adSheet">${brief(d)}</section></div></div>`;
    if (find("#adThumb")) find("#adThumb").src = d.image.url;
    if (d.plan) draw(find("#advArt"), d.plan, d.view);
    const chat = find("#adChat");
    chat.scrollTop = chat.scrollHeight;
  }
  function sayError(error) {
    if (!alive()) return;
    const box = find("#adError");
    if (!box) {
      render();
      return sayError(error);
    }
    box.textContent =
      {
        EMPTY: t("先写一句项目想法。", "Start with an idea."),
        EMPTY_NOTE: t(
          "请先描述项目或填写参考摘录。",
          "Describe the project or add an excerpt.",
        ),
        MISSING: t(
          "请填写需求和验收条件。",
          "Add both the requirement and its acceptance criterion.",
        ),
        BAD_FILE: t(
          "请使用 5 MB 以内的 PNG、JPG 或 WebP。",
          "Use a PNG, JPG or WebP up to 5 MB.",
        ),
        NO_TEXT: t(
          "文件没有可读文字，可以手动填写参考摘录。",
          "No readable text. Add notes manually.",
        ),
        BAD_LINK: t(
          "只引用普通网页地址，请去掉参数和登录信息。",
          "Use a simple web address without credentials or parameters.",
        ),
      }[error.message] || msg(error);
    box.scrollIntoView({ block: "nearest" });
  }
  function addImage(image) {
    if (d.image) URL.revokeObjectURL(d.image.url);
    d.image = image;
  }
  function summary(before, p) {
    const s = p.spec,
      f = flavors();
    const answers = [];
    if (
      !before ||
      s.kind !== before.kind ||
      s.launch !== before.launch ||
      s.market !== before.market
    )
      answers.push(
        [f.kind[s.kind], f.launch[s.launch], f.market[s.market]].join(" · "),
      );
    if (!before || s.vision !== before.vision) answers.push(s.vision);
    if (before && s.audience !== before.audience) answers.push(s.audience);
    if (!before || s.flow.join() != before.flow.join())
      answers.push(s.flow.join(" → "));
    if (!before || s.options.join() != before.options.join())
      answers.push(
        t("功能范围 · ", "Features · ") +
          (s.options.map((k) => f.options[k]).join(" / ") ||
            t("仅主流程", "Core flow")),
      );
    if (s.focus?.title !== before?.focus?.title && s.focus)
      answers.push(s.focus.title);
    if (before && s.accent && s.accent !== before.accent)
      answers.push(t("已应用图片主题色", "Image accent applied"));
    return (
      answers.join("\n") ||
      t(
        "暂时没有识别到新的设置。可以用下方选项调整，或打开「模型与工具」继续讨论。",
        "No new settings detected. Use the choices below or open Models & tools.",
      )
    );
  }
  async function analyze(
    action = "draft",
    patch = {},
    label = "",
    withNotes = false,
  ) {
    const before = d.plan?.spec;
    let message = label ? "" : d.idea.trim();
    if (!before && !message) throw Error("EMPTY");
    const request = {
      action,
      lang: d.lang,
      target: d.target,
      spec: before || {},
      previous: d.previous || "",
      message,
      notes:
        d.tab === "coach"
          ? ""
          : action !== "draft" || withNotes || d.seen !== d.notes
            ? d.notes.trim()
            : "",
    };
    if (action === "draft")
      request.patch = {
        ...patch,
        ...((d.image && withNotes) || (d.image && !before)
          ? { accent: d.image.color }
          : {}),
      };
    if (action === "import") request.reply = d.raw.trim();
    if (action === "model")
      Object.assign(request, {
        port: Number(d.port),
        model: d.model.trim(),
        reviewed: d.review?.reviewed,
      });
    if (action === "model" && d.claude) {
      delete request.port;
      request.action = "claude";
    }
    const out = await api("advisor", request);
    if (!alive()) return;
    if (action === "prompt") {
      d.review = out;
      render();
      return;
    }
    const who =
      action === "draft"
        ? t("本地规则", "Local rules")
        : action === "import"
          ? t("导入的 AI 建议", "Imported AI") +
            (d.platform ? " · " + d.platform : "")
          : d.model;
    if (message || label)
      d.turns.push(["human", message || label, t("我", "You")]);
    d.turns.push([
      "advisor",
      [out.reply || summary(before, out.plan), out.question]
        .filter(Boolean)
        .join("\n"),
      who,
    ]);
    d.plan = out.plan;
    d.previous = out.question;
    d.seen = d.notes;
    d.review = null;
    d.raw = "";
    d.platform = "";
    d.overwrite = false;
    if (message) {
      d.lastInput = message;
      d.idea = "";
    }
    d.tab = "";
    render();
  }
  async function reference(value, file) {
    const [kind, id] = value.split(".");
    if (file) addImage(await sampleImage(file));
    if (kind === "idea")
      d.idea = state.ideas.find((v) => v.id === id).title.slice(0, 400);
    if (kind === "link")
      d.source = state.resources.find(
        (v) => v.id === id && v.kind === "link",
      ).location;
    if (kind === "doc") {
      const chosen = d.docs.find((v) => v.id === id);
      const doc = await api("library", { project, action: "read", id });
      if (!alive()) return;
      if (!chosen || doc.id !== id || chosen.version !== doc.version)
        throw Error("STALE");
      if (doc.coverage === "image") {
        const type = doc.format === "jpg" ? "jpeg" : doc.format;
        const bin = Uint8Array.from(atob(doc.content), (c) => c.charCodeAt(0));
        addImage(await sampleImage(new Blob([bin], { type: "image/" + type })));
      } else {
        if (!doc.plain.trim()) throw Error("NO_TEXT");
        d.notes = (d.notes.trim() + "\n" + doc.plain.trim().slice(0, 650))
          .trim()
          .slice(0, 1400);
      }
    }
    d.review = null;
    render();
  }
  async function run(id, arg) {
    const [action, value] = id.split(".");
    if (action === "st" && workbench) return workbench.handle(value, arg);
    const s = d.plan?.spec,
      f = flavors();
    if (action === "demo") {
      go("advisor/demo", key);
      return;
    }
    if (action === "exit") {
      go("advisor", key);
      return;
    }
    if (action === "reset") {
      d.reset = true;
      render();
      return;
    }
    if (action === "keep") {
      d.reset = false;
      d.overwrite = false;
      render();
      return;
    }
    if (action === "confirmReset") {
      let next = null;
      if (d.target) {
        const current = await api("state?project=" + project);
        if (!alive()) return;
        next = {
          project,
          version: current.plan ? current.plan.version || 1 : 0,
        };
      }
      d = selectScope(!!d.target, true);
      if (next) {
        d.target = next;
        if (next.version !== target().version) return refresh();
      }
      if (demo) go("advisor", key);
      else render();
      return;
    }
    if (action === "here" || action === "new") {
      workbench?.drop(d);
      d = selectScope(action === "here");
      workbench?.drop(d);
      render();
      return;
    }
    if (action === "assist") {
      d.tab = "tools";
      Object.assign(d, {claude:false}, modelSettings());
      await analyze("prompt");
      find(".adPanel")?.scrollIntoView({block:"start"});
      return;
    }
    if (action === "tools" || action === "close" || action === "refs") {
      d.tab = action === "close" || d.tab === action ? "" : action;
      if (d.tab === "refs" && project)
        d.docs = (await api("library", { project, action: "list" })).items;
      render();
      return;
    }
    if (action === "recall") {
      if (!d.idea.trim() && d.lastInput) {
        d.idea = d.lastInput;
        d.review = null;
        render();
        find("#advMessage").focus();
      }
      return;
    }
    if (action === "sample") {
      d.idea = presets()[Number(value)][1];
      d.review = null;
      render();
      find("#advMessage").focus();
      return;
    }
    if (action === "send") {
      if (!d.idea.trim()) throw Error("EMPTY");
      return analyze();
    }
    if (action === "asked") {
      d.asked.push("options");
      render();
      return;
    }
    if (action === "launch" || action === "market") {
      await analyze("draft", { [action]: value }, f[action][value]);
      if (!alive()) return;
      d.asked = [...new Set([...d.asked, action])];
      render();
      return;
    }
    if (action === "opt") {
      const options = s.options.includes(value)
        ? s.options.filter((k) => k !== value)
        : [...s.options, value];
      return analyze(
        "draft",
        { options },
        (options.includes(value) ? t("添加", "Add") : t("移除", "Remove")) +
          " · " +
          f.options[value],
      );
    }
    if (action === "fields") {
      const patch = Object.fromEntries(
        ["kind", "launch", "market"].map((k) => [k, find("#ad-" + k).value]),
      );
      const title = find("#adFocus").value.trim(),
        accept = find("#adAccept").value.trim();
      if (!!title !== !!accept) throw Error("MISSING");
      patch.focus = title ? { title, accept } : null;
      return analyze(
        "draft",
        patch,
        t("调整交付方式和重点需求", "Update delivery and requirements"),
      );
    }
    if (action === "reference") return reference(arg);
    if (action === "file") return reference("", arg);
    if (action === "clearImage") {
      if (d.image && d.plan) delete d.plan.spec.accent;
      addImage(null);
      render();
      return;
    }
    if (action === "clearRefs") {
      d.notes = "";
      d.source = "";
      if (d.image && d.plan) delete d.plan.spec.accent;
      addImage(null);
      d.review = null;
      render();
      return;
    }
    if (action === "applyRefs") {
      if (d.source) {
        let u;
        try {
          u = new URL(d.source);
        } catch {
          throw Error("BAD_LINK");
        }
        if (
          !["http:", "https:"].includes(u.protocol) ||
          u.search ||
          u.username ||
          u.password ||
          u.hash
        )
          throw Error("BAD_LINK");
      }
      if (!s && !d.idea.trim()) {
        d.tab = "";
        render();
        find("#advMessage").focus();
        return;
      }
      return analyze(
        "draft",
        {},
        s ? t("应用参考资料", "Apply references") : "",
        true,
      );
    }
    if (action === "prompt" || action === "model" || action === "import")
      return analyze(action);
    if (action === "copy") {
      await navigator.clipboard.writeText(d.review.prompt);
      notify(t("提示词已复制", "Prompt copied"));
      return;
    }
    if (action === "use" || action === "replace") {
      if (d.target) {
        const status = await api("state?project=" + project);
        if (!alive()) return;
        if (d.target.version !== (status.plan ? status.plan.version || 1 : 0))
          throw Error("PLAN_CONFLICT");
      }
      if (!useSuggestion(project, d.target, s, action === "replace")) {
        d.overwrite = true;
        render();
        find(".adCaution")?.scrollIntoView({ block: "nearest" });
      }
    }
  }
  async function handle(id, arg) {
    if (!alive() || waiting) return;
    waiting = true;
    const controls = host.querySelectorAll(
      ":is(button,textarea,select,input):enabled",
    );
    controls.forEach((v) => (v.disabled = true));
    find("#adError").textContent = "";
    if (id === "model")
      find("#adError").textContent = t(
        "正在等待模型…",
        "Waiting for model…",
      );
    try {
      await run(id, arg);
    } catch (e) {
      sayError(e);
    } finally {
      waiting = false;
      controls.forEach((v) => (v.disabled = false));
    }
  }
  host.onclick = (e) => {
    const a = e.target.closest("[data-adv]");
    if (a) handle(a.dataset.adv);
  };
  host.onkeydown = (e) => {
    if (
      e.target.id === "advMessage" &&
      e.key === "Enter" &&
      !e.shiftKey &&
      !e.isComposing
    ) {
      e.preventDefault();
      handle(d.model && release === "D28" ? "assist" : "send");
    }
  };
  host.oninput = (e) => {
    const input = e.target,
      k = {
        advMessage: "idea",
        adNotes: "notes",
        adUrl: "source",
        adPort: "port",
        adModel: "model",
        adRaw: "raw",
      }[input.id];
    if (k) d[k] = input.value;
    if (k === "idea") workbench?.invalidate(d);
    if (k === "port")
      find("#adAddress").textContent =
        "http://127.0.0.1:" + input.value + "/v1/chat/completions";
    if (k === "idea" || k === "notes") {
      d.review = null;
      for (const v of host.querySelectorAll(
        "[data-adv=model],[data-adv=copy],#adPrompt",
      ))
        v.remove();
    }
    if (input.id === "adColor" && d.image) d.image.color = input.value;
  };
  host.onchange = (e) => {
    if (e.target.id === "adPlatform") d.platform = e.target.value;
    const change = { stLeft: "left", stRight: "right", stMethod: "method" }[
      e.target.id
    ];
    if (change) handle("st." + change, e.target.value);
    if (e.target.id === "adSources" && e.target.value)
      handle("reference", e.target.value);
    if (e.target.id === "adFile" && e.target.files?.length)
      handle("file", e.target.files[0]);
  };
  if (demo && !d.plan) {
    d.idea = presets()[0][1];
    d.view.step = 1;
    await analyze("draft", {
      launch: "public",
      market: en ? "global" : "cn",
      options: ["data", "notify", "accounts", "payment"],
    });
    if (!alive()) return;
    d.asked = ["launch", "market"];
  }
  if (comparison && workbench) {
    render();
    await handle("st.step1");
    return;
  }
  render();
}
