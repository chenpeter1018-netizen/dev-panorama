// Project documents and client diagnostics share the current project selection, never file paths from the browser.
const statusName = (value) =>
  ({
    current: t("已同步", "Current"),
    missing: t("待生成", "New"),
    manual: t("保留手写文件", "Handwritten"),
    changed: t("可更新", "Changed"),
    unsafe: t("无法安全写入", "Unsafe file"),
    reserved: t("任务占用", "Reserved"),
    conflict: t("生成段被修改", "Edited block"),
  })[value];
const step = (icon, title, value) =>
  `<div class="dpStep"><span>${ic(icon, 19)}${title}</span><b>${esc(value)}</b></div>`;
const localBtn = (id, icon, label, style = "quiet") =>
  `<button type="button" class="${style}" id="${id}">${ic(icon, 16)}${label}</button>`;
const ruleLabel = (s) =>
  ({
    ready: t("已检测", "Detected"),
    missing: t("未找到", "Missing"),
    review: t("需复核", "Review"),
    unknown: t("待启用", "Not linked"),
    unsupported: t("无内置钩子", "No built-in hooks"),
  })[s];
const receipt = (e) =>
  e ? `<small>${stamp(e.created)} · r${e.rev}</small>` : "";
function report(data) {
  const delivered = data.hosts.filter(
    (h) => h.start || h.hooks === "ready",
  ).length;
  const overview = `<div class="dpMetrics">
 ${step("square-terminal", t("找到 CLI", "CLI found"), data.hosts.filter((h) => h.cli).length)}
 ${step("settings", t("钩子配置齐全", "Hook pairs configured"), data.hosts.filter((h) => h.hooks === "ready").length)}
 ${step("activity", t("最近一轮收到起止", "Last pair received"), delivered ? data.paired + " / " + delivered : t("尚未接入", "No hooks"))}
 ${step("notebook-pen", t("待核对记录", "Open reminders"), data.gaps)}
 </div>`;
  const clients = data.hosts
    .map((h) => {
      const paired = h.start && h.stop;
      const status = paired
        ? t("起止已收到", "Start and stop received")
        : h.start
          ? t("待结束", "Awaiting stop")
          : h.observed
            ? t("收到单轮事件", "Observed JSONL")
            : h.hooks === "ready"
              ? t("等待首个事件", "Waiting for a signal")
              : h.sessions
                ? t("有登记记录", "Session registered")
                : t("暂无事件", "No events");
      const cli =
        h.cli === null
          ? t("未检测", "Unknown")
          : h.cli
            ? t("找到 CLI", "CLI found")
            : t("未找到 CLI", "CLI not found");
      const tip = paired
        ? t(
            "最近一次开始和结束属于同个会话。",
            "Last start and stop are from the same session.",
          )
        : h.start
          ? t(
              "已开始，尚未收到同一会话的停止事件。",
              "A start was recorded. The matching stop has not arrived.",
            )
          : h.client
            ? h.hooks === "ready"
              ? t(
                  "在客户端审阅并信任钩子。从根目录打开新会话，发一条消息后回这里核对。",
                  "Review and trust hooks in your client. Start a new chat from the project root, then check here.",
                )
              : t(
                  "先启用项目，再按需配置对话事件并在客户端审阅。",
                  "Enable the folder, configure events if desired, then review in the client.",
                )
            : t(
                "可通过开工提示词、CLI 或已接入的 MCP 读取进度。",
                "Use a start prompt, the CLI or a configured MCP connection.",
              );
      const line = (title, value) =>
        `<div><small>${title}</small><b>${value}</b></div>`;
      return `<article class="dpClient card" data-host="${esc(h.name)}"><div class="row wrap"><h2>${ic("bot")}${esc(h.name)}</h2>${tag(status, paired ? "teal" : h.start ? "amber" : "blue")}</div>
    <div class="dpFacts">${line(t("本机命令", "Command"), cli)}${line(t("项目钩子", "Project hooks"), ruleLabel(h.hooks))}${line(t("会话", "Sessions"), h.sessions)}${line(t("待核对", "Reminders"), h.gaps)}</div>
    <div class="dpTrace">
    <div><i class="${h.start ? "lit" : ""}"></i>${t("对话开始", "Start")}${receipt(h.start) || "<small>—</small>"}</div>
    <div><i class="${h.stop ? "lit" : ""}"></i>${t("对话结束", "Stop")}${receipt(h.stop) || "<small>—</small>"}</div>
    <div><i class="${h.summary ? "lit" : ""}"></i>${t("最近摘要", "Last summary")}${receipt(h.summary) || "<small>—</small>"}</div></div>
    <p>${tip}</p><div class="row wrap"><small>${h.last ? t("最近活动 ", "Last activity ") + stamp(h.last) : t("尚无本项目记录", "No project records")}</small>
    ${h.client ? btn("clientRules:" + h.client, t("查看配置", "Review setup"), "settings", "soft") : btn("guide:start", t("开工提示词", "Start prompt"), "copy", "soft")}
    </div></article>`;
    })
    .join("");
  const files = Object.entries(data.files)
    .map(
      ([file, value]) =>
        `<div class="lineitem row wrap"><code>${esc(file)}</code>${tag(ruleLabel(value), value === "ready" ? "teal" : "amber")}</div>`,
    )
    .join("");
  return (
    heading(
      t("接入与运行健康", "Client health"),
      t(
        "逐项核对本机命令、项目配置和客户端实际送达的事件。",
        "Compare local commands and project setup with events actually received.",
      ),
      actions(
        btn("reload", t("重新检查", "Check again"), "refresh-cw", "soft"),
        btn(
          "go:team",
          t("核对记录", "Review records"),
          "users-round",
          "primary",
        ),
      ),
    ) +
    `<div class="stack" id="dpDoctor">${overview}${!data.root ? enableButton(true) : ""}
 <div class="dpClients">${clients}</div>
 ${card("shield-check", t("项目规则与入口", "Project files"), files)}
 <small>${t("CLI 仅检查当前进程的 PATH。桌面版安装、规则加载和客户端信任无法从文件推断。最近摘要可能来自先前会话。", "CLI detection uses this process’s PATH. Files cannot verify desktop installation, loaded rules or trust. The latest summary may belong to an earlier session.")}</small></div>`
  );
}
function narrative(view, readme) {
  const items = (title, values) =>
    values.length
      ? `<section class="docSection"><h3>${title}</h3><ul>${values.map((v) => `<li>${esc(v)}</li>`).join("")}</ul></section>`
      : "";
  const entries = view.entries
    .slice(0, readme ? 5 : 20)
    .map(
      (x) =>
        `<div class="docEntry"><code>${esc(x.path)}</code>${x.role ? `<span>${esc(x.role)}</span>` : ""}</div>`,
    )
    .join("");
  return `<div id="docArticle"><h2>${esc(readme ? view.name : view.title)}</h2><p>${esc(view.about)}</p>
 ${readme ? items(t("本地运行", "Run locally"), view.run) : ""}
 <div class="docStack">${view.summary.map(([key, value]) => `<div><span>${esc(key)}</span><b>${esc(value)}</b></div>`).join("")}</div>
 ${readme ? "" : items(t("运行流程与数据边界", "Runtime and data boundaries"), view.flow)}
 ${entries ? `<section class="docSection"><h3>${t("入口与职责", "Entry points and responsibilities")}</h3>${entries}</section>` : ""}
 ${!readme && view.groups.length ? `<section class="docSection"><h3>${t("模块与目录", "Modules and directories")}</h3>${view.groups.map((g) => `<details class="docEntry"><summary>${esc(g.name)} · ${g.count}</summary>${g.paths.map((p) => `<code>${esc(p)}</code>`).join("")}</details>`).join("")}</section>` : ""}
 ${
   readme
     ? ""
     : items(
         t("主要静态依赖", "Static dependencies"),
         view.edges.map((pair) => pair.join(" → ")),
       )
 }
 ${items(t("如何验证", "Verification"), view.checks)}
 <p>${esc(view.note)}</p></div>`;
}
export async function mount(host, project) {
  const live = () => host.isConnected && project === pid;
  const find = (s) => host.querySelector(s);
  if (page === "doctor") {
    const data = await api("doctor", { project });
    if (live()) host.innerHTML = report(data);
    return;
  }
  let seq = 0,
    data,
    tab = 0,
    raw = false,
    lang = en ? "en" : "zh",
    feedback = "";
  const request = (action, extra = {}) =>
    api("docs", { project, action, ...extra });
  async function load(language) {
    const n = ++seq;
    host.innerHTML = `<div class="card">${ic("refresh-cw", 18)} ${t("正在核对项目文件…", "Checking project files…")}</div>`;
    try {
      data = await request("preview", language ? { language } : {});
      if (!live() || seq !== n) return;
      if (!data.views[lang]) lang = Object.keys(data.views)[0];
      renderDoc();
    } catch (e) {
      if (!live() || seq !== n) return;
      host.innerHTML =
        heading(
          t("架构文档", "Architecture"),
          t(
            "启用一个项目目录后即可识别源码并生成 README。",
            "Enable a project folder to inspect source and generate a README.",
          ),
        ) +
        (e.message === "ENABLE_FIRST"
          ? enableButton(true)
          : empty(
              esc(msg(e)),
              btn("reload", t("重试", "Retry"), "refresh-cw", "soft"),
            ));
    }
  }
  function renderDoc() {
    const view = data.views[lang],
      doc = view.documents[tab],
      files = Object.values(data.views).flatMap((x) => x.documents);
    const blocked = files.some((f) =>
        ["reserved", "unsafe", "conflict"].includes(f.status),
      ),
      manual = files.some((f) => f.status === "manual");
    const changed = files.some((f) =>
      ["missing", "changed"].includes(f.status),
    );
    const stateLabel = blocked
      ? t("需复核", "Review")
      : manual
        ? t("保留手写内容", "Manual text kept")
        : changed
          ? t("有待同步的变化", "Changes available")
          : t("文件已同步", "Up to date");
    const reference = view.references
      .map(
        (
          ref,
        ) => `<div class="dpRef"><div class="row wrap"><b>${esc(ref.name)}</b>${tag(ref.reason, ref.kind === "declared" ? "amber" : "teal")}</div>
      <code>${esc(ref.path)}${ref.line ? ":" + ref.line : ""}</code></div>`,
      )
      .join("");
    const controls = actions(
      localBtn("docRefresh", "refresh-cw", t("重新识别", "Rescan"), "soft"),
      localBtn(
        "docSave",
        "files",
        data.active
          ? t("同步到项目", "Sync files")
          : t("写入并开启同步", "Write & enable sync"),
        "primary",
      ),
    );
    const switcher = (index, text) =>
      `<button class="quiet" data-tab="${index}" aria-pressed="${index === tab}">${text}</button>`;
    const languages = [
      ["zh", "中文"],
      ["en", "English"],
      ["both", t("中英双语", "English + 中文")],
    ];
    host.innerHTML =
      heading(
        t("架构文档", "Architecture"),
        t(
          "根据当前源码与依赖清单生成，保留手写内容。",
          "Generated from source and manifests. Handwritten text is preserved.",
        ),
        controls,
      ) +
      `<div class="stack" id="dpDocs">
    <section class="docHero"><div class="row wrap"><div class="group wrap">${tag(esc(view.summary[0][1]), "teal")}<span>${esc(view.name)}</span></div><small>${data.files} ${t("份文件", "files")} · ${data.git ? "Git" : t("本地目录", "Local folder")}</small></div>
    <div class="dpLayers">${step("panels-top-left", view.summary[2][0], view.summary[2][1])}${ic("chevrons-right")}${step("server", view.summary[3][0], view.summary[3][1])}${ic("chevrons-right")}${step("database", view.summary[4][0], view.summary[4][1])}</div></section>
    <div id="docFeedback" role="status">${esc(feedback)}</div>
    <div class="docLayout"><section class="card docPaper">
      <div class="row wrap docTools"><div class="group wrap">${switcher(0, t("架构说明", "Architecture"))}${switcher(1, "README")}</div><div class="group">
      ${localBtn("docRaw", raw ? "book-open" : "code-xml", raw ? t("阅读", "Read") : "Markdown")}
      ${localBtn("docCopy", "copy", t("复制", "Copy"))}${localBtn("docDownload", "download", t("下载", "Save"))}</div></div>
      <div class="row wrap docByline"><code>${esc(doc.name)}</code>${data.mode === "both" ? `<button class="link" id="docLang">${lang === "zh" ? "English" : "中文"}</button>` : ""}</div>
      ${raw ? `<pre id="docText" tabindex="0">${esc(doc.content)}</pre>` : narrative(view, tab === 1)}</section>
      <div class="stack"><section class="card stack tight"><div class="row wrap"><h2>${ic("files")}${t("文档同步", "Document sync")}</h2>${tag(stateLabel, blocked || manual || changed ? "amber" : "teal")}</div>
        <label>${t("输出语言", "File language")}<select id="docMode">${languages.map(([k, v]) => `<option value="${k}" ${k === data.mode ? "selected" : ""}>${v}</option>`).join("")}</select></label>
        ${files.map((f) => `<div class="docFile"><code>${esc(f.name)}</code><small>${statusName(f.status)}</small></div>`).join("")}
        <small>${t("预览和下载只含生成内容。同步仅更新标记段，手写内容留在原处。", "Preview and download show generated text only. Sync preserves text outside managed sections.")}</small>
        ${blocked ? mut(t("请复核受管段修改、文件类型或任务占用。不会覆盖冲突。", "Review edited sections, unsafe files or reserved paths. Conflicts are preserved.")) : ""}
        ${manual ? `<label class="docOpt"><input id="docAdopt" type="checkbox">${t("在已有手写文档末尾追加生成段", "Append a managed section to handwritten files")}</label>` : ""}
        <div class="row wrap"><b>${data.active ? t("已开启自动同步", "Auto sync on") : t("自动同步未开启", "Auto sync off")}</b>${data.active ? localBtn("docPause", "pause", t("暂停", "Pause"), "link") : ""}</div>
        <small>${t("更新源码索引或运行 finish 时同步。更换输出语言需手动同步一次，保留旧语言文件。", "Refresh the source index or run finish to sync. Apply language changes with Sync. Existing translations stay in place.")}</small>
      </section>
      ${card("scan-eye", t("技术依据", "Evidence"), (reference || mut(t("未识别到框架或数据库依赖。", "No framework or database detected."))) + `<p>${esc(view.score)}</p>` + (data.git ? btn("go:map", t("查看源码地图", "Source map"), "map", "link") : ""))}
      </div>
    </div></div>`;
    find("#docSave").disabled = blocked;
    find("#docRefresh").onclick = () => {
      feedback = "";
      load(data.mode);
    };
    find("#docMode").onchange = (e) => {
      feedback = "";
      load(e.target.value);
    };
    if (find("#docLang"))
      find("#docLang").onclick = () => {
        lang = lang === "en" ? "zh" : "en";
        renderDoc();
      };
    for (const b of host.querySelectorAll("[data-tab]"))
      b.onclick = () => {
        tab = Number(b.dataset.tab);
        renderDoc();
      };
    find("#docRaw").onclick = () => {
      raw = !raw;
      renderDoc();
    };
    find("#docDownload").onclick = () => {
      const url = URL.createObjectURL(
        new Blob([doc.content], { type: "text/markdown;charset=utf-8" }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = doc.name;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
    };
    find("#docCopy").onclick = async () => {
      try {
        await navigator.clipboard.writeText(doc.content);
        notify(t("已复制 Markdown", "Markdown copied"));
      } catch {
        if (live()) {
          raw = true;
          renderDoc();
          window.getSelection().selectAllChildren(find("#docText"));
          notify(t("请手动复制", "Copy the selection"));
        }
      }
    };
    const save = async (action) => {
      const adopt = !!find("#docAdopt")?.checked;
      const n = ++seq;
      for (const b of host.querySelectorAll("button,select")) b.disabled = true;
      try {
        const result = await request(
          action,
          action === "pause"
            ? {}
            : { expected: data.token, language: data.mode, adopt },
        );
        feedback =
          action === "pause"
            ? t("已暂停自动同步，项目文件保留。", "Paused. Files kept.")
            : t(
                "已更新 " +
                  result.updated.length +
                  " 份，保留 " +
                  result.preserved.length +
                  " 份手写或受保护文档。",
                "Updated " +
                  result.updated.length +
                  ". Preserved " +
                  result.preserved.length +
                  " manual or protected files.",
              );
      } catch (e) {
        feedback =
          e.message === "DOC_STALE"
            ? t(
                "源码或文档刚刚变化，已刷新预览。请核对后重新同步。",
                "Source or files changed. Review the refreshed preview and sync again.",
              )
            : msg(e);
      }
      if (live() && seq === n) load();
    };
    find("#docSave").onclick = () => save("sync");
    if (find("#docPause")) find("#docPause").onclick = () => save("pause");
  }
  await load();
}
