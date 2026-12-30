// Compare local milestones. Git history and recorded work have independent sources.
const button = (id, icon, label, style = "quiet") =>
  `<button type="button" id="${id}" class="${style}">${ic(icon, 16)}${label}</button>`;
const workspace = () => t("当前工作区", "Working tree");
const titleText = () => t("版本演进", "Version history");
const time = (d) =>
  new Date(d).toLocaleString(en ? "en-GB" : "zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
const terms = () => ({
  added: t("新增", "Added"),
  changed: t("修改", "Modified"),
  removed: t("移出扫描", "No longer scanned"),
});
const stage = (k) =>
  ({
    declared: t("依赖声明", "Declared"),
    import: t("代码引用", "Imported"),
    call: t("调用代码", "Call site"),
  })[k];
const who = (s) =>
  s.platform ? [s.platform, s.agent].join(" · ") : actor(s.id || s.actor);
const shortGit = (g) =>
  !g
    ? t("未连接 Git", "No Git repository")
    : [
        g.branch || "HEAD",
        g.head?.slice(0, 8) || t("尚无提交", "No commits"),
        g.dirty
          ? t("有未提交改动", "Uncommitted changes")
          : t("工作区干净", "Clean tree"),
      ].join(" · ");
const sourceButton = (path, allowed) =>
  allowed
    ? `<button class="link" type="button" data-file="${esc(path)}" title="${t("在当前源码地图中查找", "Find on the current source map")}">${esc(path)}${ic("arrow-up-right", 13)}</button>`
    : `<code>${esc(path)}</code>`;
function rail(data, gitLog) {
  const selected = data.item.name;
  const item = (name, title, created) =>
    `<button type="button" class="vrPoint" data-version="${esc(name)}" aria-pressed="${name === selected}"><i></i><span><b>${esc(name || workspace())}</b><span>${esc(title)}</span>${created ? `<small>${time(created)}</small>` : ""}</span></button>`;
  const list =
    item(
      "",
      data.history.length
        ? t("对比已存版本", "Compare with a milestone")
        : t("创建第一份基线", "Start a baseline"),
    ) + data.history.map((v) => item(v.name, v.title, v.created)).join("");
  const git = gitLog.length
    ? gitLog
        .map(
          (c) =>
            `<div class="vrCommit"><div>${ic("git-commit-horizontal", 16)}<code title="${esc(c.head)}">${esc(c.head.slice(0, 8))}</code></div>${c.tags.map((x) => tag(esc(x), "blue")).join(" ")}<small>${time(c.created)}</small></div>`,
        )
        .join("")
    : mut(t("还没有可显示的 Git 提交。", "No commits to show yet."));
  return `<div class="stack vrRail">${card("milestone", t("本地版本", "Local versions"), `<div class="vrList">${list}</div>`, tag(data.history.length, "blue"))}${card("git-branch", t("近期提交", "Recent commits"), `<div class="vrGit">${git}</div>`)}</div>`;
}
function archChanges(d) {
  const lines = [];
  for (const l of d.languages) {
    if (!l.before || !l.after) lines.push((l.after ? "+ " : "− ") + l.name);
  }
  for (const x of d.detected)
    lines.push(
      (x.previous ? "↻ " : "+ ") +
        x.name +
        " · " +
        (x.previous ? stage(x.previous) + " → " : "") +
        stage(x.kind),
    );
  for (const x of d.missing) lines.push("− " + x.name);
  for (const [k, list] of Object.entries(d.modules))
    for (const m of list)
      lines.push(
        (k === "added" ? "+ " : "− ") + t("模块", "Module") + " · " + loc(m),
      );
  return lines;
}
function overview(data) {
  const { item, history, diff: d, base, git: g } = data;
  const before = history.filter((v) => v.seq < item.seq);
  const select = before.length
    ? `<label class="vrBase">${t("对比基线", "Compare with")}<select id="vrBase">${before.map((x) => `<option ${x.name === base ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select></label>`
    : tag(t("首份基线", "First baseline"), "blue");
  const counts = d.baseline
    ? `<div class="vrFirst">${t("首份基线记录当前状态，保存下一版后即可对比。", "The first milestone records the starting point for future comparisons.")}</div>`
    : Object.entries(terms())
        .map(
          ([key, label]) =>
            `<div class="vrStat ${key}"><b>${d.files[key].count}</b><span>${label}</span></div>`,
        )
        .join("");
  const previous =
    !d.baseline &&
    (d.previous_git?.head !== g?.head || d.previous_git?.branch !== g?.branch)
      ? shortGit(d.previous_git) + " → "
      : "";
  const git = `<div class="vrMeta">${ic("git-branch", 16)}<span title="${esc(g?.head)}">${esc(previous + shortGit(g))}</span>${g?.tags.map((x) => tag(ic("tag", 12) + esc(x), "blue")).join(" ") || ""}</div>`;
  return `<div class="docHero vrHero">
 <div class="row wrap">${tag(item.name ? t("本机快照", "Local milestone") : t("实时预览", "Live preview"), "teal")}${select}</div>
 <h2 id="vrTitle">${item.name ? `<strong>${esc(item.name)}</strong>${esc(item.title)}` : workspace()}</h2>
 <div class="vrMeta">${item.created ? ic("clock-3", 15) + time(item.created) + " · " + t("记录人 ", "Recorded by ") + esc(who(item.recorder)) + " · " : ""}r${item.rev} · ${data.activity.count} ${t("条执行与验收记录", "work and review records")}</div>
 ${git}
 <div class="vrStats"><div class="vrStat"><b>${d.total}</b><span>${t("扫描文件", "Scanned files")}</span></div>${counts}</div>
 </div>`;
}
function architecture(data) {
  const d = data.diff,
    lines = archChanges(d);
  const chips = d.languages
    .map(
      (k) =>
        `<span>${esc(k.name)} <b>${k.before === k.after ? k.after : k.before + " → " + k.after}</b></span>`,
    )
    .join("");
  const tech = d.tech
    .map(
      (x) =>
        `<div class="vrEvidence"><b>${esc(x.name)}</b>${tag(stage(x.kind), "blue")}<code>${esc(x.path)}${x.line ? " · L" + x.line : ""}</code></div>`,
    )
    .join("");
  const note = d.baseline
    ? t("记录当前语言和技术证据。", "Language and technology baseline.")
    : t(
        "未检测到语言、技术或模块增减。",
        "No language, technology or module changes detected.",
      );
  return card(
    "layers",
    t("架构变化", "Architecture"),
    `<div class="vrChips">${chips}</div>
 ${lines.length ? `<div class="vrChips vrDelta">${lines.map((l) => `<span>${esc(l)}</span>`).join("")}</div>` : mut(note)}
 ${tech}${d.skipped || d.partial ? `<small>${t("跳过", "Skipped")} ${d.skipped} · ${t("部分解析", "Partially parsed")} ${d.partial}</small>` : ""}`,
    btn("go:docs", t("当前文档", "Current docs") + chev(), "", "link"),
  );
}
function work(data) {
  const a = data.activity;
  const events = a.records
    .map(
      (
        r,
      ) => `<article class="vrEvent"><div class="row wrap"><b>${esc(who(r))}</b><small>${time(r.created)} · r${r.rev}</small></div>
 <div class="vrMeta">${tag(h(ops[r.op] || r.op), r.op === "task.accept" ? "teal" : "blue")}${r.task ? btn("task:" + r.task, esc(r.task) + " · " + esc(r.title), "", "link") : t("项目级", "Project-wide")}${r.execution ? `<code>${esc(r.execution)}</code>` : ""}</div>
 <p>${esc(r.note)}</p>
 ${r.checks ? `<div class="vrCheck">${ic("test-tube-diagonal", 15)}<span>${esc(r.checks)} <small>${esc(r.checkpoint)}</small></span></div>` : ""}
 ${r.next ? `<small>${t("下一步", "Next")} · ${esc(r.next)}</small>` : ""}</article>`,
    )
    .join("");
  const range =
    a.end > a.start
      ? `r${a.start + 1} – r${a.end}`
      : t("无新增修订", "No new revisions");
  return card(
    "history",
    t("执行与验收", "Work & review"),
    `<div class="row wrap"><small>${range} · ${a.records.length} / ${a.count}</small>${btn("go:log", t("全部记录", "All activity") + chev(), "", "link")}</div>${events || mut(t("这段时间没有执行或验收记录。", "No work or reviews in this period."))}`,
  );
}
function files(data) {
  const d = data.diff;
  if (d.baseline) return "";
  const rows = Object.entries(terms())
    .map(([k, label]) => {
      const { paths, count } = d.files[k];
      return (
        paths
          .map(
            (p) =>
              `<div class="vrFile">${tag(label, { added: "teal", removed: "amber", changed: "blue" }[k])}${sourceButton(p, k !== "removed" && state.project.root && p !== "panorama-map.json")}</div>`,
          )
          .join("") +
        (count > paths.length
          ? mut(t("仅显示前 40 项，共 ", "First 40 of ") + count)
          : "")
      );
    })
    .join("");
  return card(
    "files",
    t("文件变化", "File changes"),
    `<div id="vrFiles">${rows || mut(t("纳入扫描的文件内容一致。", "Scanned contents match."))}</div><small>${t("仅比较可扫描的源码与配置。移出可能是删除、改名或忽略。链接打开当前源码。", "Eligible source and configuration only. A file may have been deleted, renamed or ignored. Links open current source.")}</small>`,
    btn("go:map", t("源码地图", "Source map") + chev(), "", "link"),
  );
}

function markdown(data) {
  const { item, base, diff: d, git: g, activity: a } = data;
  const lines = [
    "# " + state.project.name + " · " + (item.name || workspace()),
    "",
    item.title,
    t("本地记录", "Local record") +
      " · r" +
      item.rev +
      (base ? " · " + base + " → " + (item.name || workspace()) : ""),
    shortGit(g) + (g?.tags.length ? " · " + g.tags.join(", ") : ""),
    "",
    "## " + t("架构与源码", "Architecture and source"),
    d.languages
      .filter((l) => l.after)
      .map((l) => l.name)
      .concat(d.tech.map((x) => x.name + " (" + stage(x.kind) + ")"))
      .join(", "),
    ...archChanges(d).map((l) => "- " + l),
    "",
    t("扫描文件", "Scanned files") + " · " + d.total,
  ];
  if (!d.baseline)
    for (const [key, label] of Object.entries(terms()))
      lines.push("- " + label + " · " + d.files[key].count);
  lines.push(
    "",
    "## " + t("执行与验证", "Activity and checks"),
    item.checks || t("未填写版本验证说明", "No milestone checks supplied"),
  );
  for (const r of a.records)
    lines.push(
      "- r" +
        r.rev +
        " · " +
        who(r) +
        " · " +
        loc(ops[r.op] || r.op) +
        (r.task ? " · " + r.task : ""),
    );
  if (a.count > a.records.length)
    lines.push(t("仅列最近 40 条。", "Latest 40 records only."));
  return lines.join("\n");
}
function saveDialog(project, data, after, redraw, draft) {
  const prior = data.history[0]?.name;
  const suggest = prior?.match(/^D\d{1,6}$/)
    ? "D" + String(+prior.slice(1) + 1).padStart(prior.length - 1, "0")
    : "";
  const range = data.base
    ? data.base + " → " + workspace()
    : t("首份基线", "First milestone");
  popup(
    t("保存本地版本", "Save local version"),
    `<div class="vrSummary"><b>${esc(range)}</b><p>${esc(shortGit(data.git))}</p>
 ${
   data.diff.baseline
     ? ""
     : "<p>" +
       Object.entries(terms())
         .map(([k, label]) => label + " " + data.diff.files[k].count)
         .join(" · ") +
       "</p>"
 }
 <span>${t("扫描文件", "Scanned files")} ${data.diff.total} · r${data.item.rev} · ${data.activity.count} ${t("条执行与验收记录", "work and review records")}</span></div>
 <label>${t("版本号", "Version")}<input id="vrName" maxlength="64" value="${esc(suggest)}" placeholder="v0.1.0 · 1.0.0-preview.1 · D01"></label>
 <label>${t("这一版做了什么", "What changed")}<input id="vrLabel" maxlength="120" placeholder="${t("例如，新增商品搜索和本地数据库", "For example, add search and a local database")}"></label>
 <label>${t("验证结果与待确认项（可选）", "Checks and open questions (optional)")}<textarea id="vrChecks" maxlength="800" rows="3" placeholder="${t("记录实际验证结果，不要填写密钥。", "Record observed results. Omit credentials.")}"></textarea></label>
 <small>${t("保存后不可覆盖。仅记录本机摘要，不备份源码，不会创建 Git 标签、提交或发布。", "Milestones are write-once summaries. No source backups, Git tags, commits or publishing.")}</small>${button("vrConfirm", "milestone", t("确认保存", "Save version"), "primary")}`,
  );
  if (draft) {
    $("#vrName").value = draft.name;
    $("#vrLabel").value = draft.title;
    $("#vrChecks").value = draft.checks;
    $("dialog .alert").textContent = t(
      "项目已发生变化。已保留输入，请确认最新对比结果后再保存。",
      "The project changed. Draft preserved. Review the new comparison before saving again.",
    );
  }
  const confirm = $("#vrConfirm");
  confirm.onclick = async () => {
    if (pid !== project || !confirm.isConnected) return;
    const values = {
      name: $("#vrName").value,
      title: $("#vrLabel").value,
      checks: $("#vrChecks").value,
    };
    if (!values.name.trim() || !values.title.trim()) {
      $("dialog .alert").textContent = t(
        "请填写版本号和本版说明。",
        "Enter a version and its summary.",
      );
      return;
    }
    confirm.disabled = true;
    try {
      const result = await api("versions", {
        project,
        action: "save",
        ...values,
        expected: data.expected,
      });
      if (!confirm.isConnected || pid !== project) return;
      dlg.close();
      notify(t("已保存本地版本 ", "Saved locally · ") + result.name);
      await after(result.name);
    } catch (e) {
      if (
        confirm.isConnected &&
        pid === project &&
        (e.message === "VERSION_STALE" || e.message === "WORKTREE_CHANGED")
      ) {
        try {
          const fresh = await api("versions", { project });
          if (!confirm.isConnected || pid !== project || !dlg.open) return;
          redraw(fresh);
          saveDialog(project, fresh, after, redraw, values);
          return;
        } catch (refreshError) {
          e = refreshError;
        }
      }
      if (confirm.isConnected) {
        confirm.disabled = false;
        fail(e);
      }
    }
  };
  $(suggest ? "#vrLabel" : "#vrName").focus();
}
export async function mount(host, project) {
  if (!$("#vrStyle")) {
    const link = document.createElement("link");
    link.id = "vrStyle";
    link.rel = "stylesheet";
    link.href = "/versions.css";
    document.head.append(link);
  }
  let serial = 0,
    gitLog = [];
  const live = () => host.isConnected && pid === project;
  const find = (s) => host.querySelector(s);
  const subtitle = t(
    "按本地版本回看架构、文件和执行记录。Git 标签单独显示。",
    "Compare architecture, files and recorded work. Git tags appear separately.",
  );
  async function load(target = "auto", base = "") {
    const n = ++serial;
    host.setAttribute("aria-busy", "true");
    if (!host.children.length)
      host.innerHTML =
        heading(titleText(), subtitle) +
        mut(t("正在核对源码和版本…", "Checking source and milestones…"));
    try {
      const data = await api("versions", { project, target, base });
      if (!live() || n !== serial) return;
      if (data.commits) gitLog = data.commits;
      draw(data);
    } catch (e) {
      if (!live() || n !== serial) return;
      host.innerHTML =
        heading(titleText(), subtitle) +
        (e.message === "ENABLE_FIRST"
          ? enableButton(true)
          : empty(
              esc(msg(e)),
              btn("reload", t("刷新", "Refresh"), "refresh-cw", "soft"),
            ));
    } finally {
      if (n === serial) host.removeAttribute("aria-busy");
    }
  }
  function draw(data) {
    const { item } = data;
    const save = button(
      "vrSave",
      "plus",
      t("保存当前版本", "Save current version"),
      "primary",
    );
    const verification = item.name
      ? `<div class="vrProof">${ic("test-tube-diagonal", 18)}<div><b>${t("版本验证记录", "Reported checks")}</b><p>${esc(item.checks || t("未填写验证说明", "No check notes supplied"))}</p></div></div>`
      : "";
    host.innerHTML =
      heading(
        titleText(),
        subtitle,
        actions(
          release === "D12"
            ? btn(
                "go:handoff",
                t("接手中心", "AI handoff"),
                "git-compare-arrows",
                "quiet",
              )
            : "",
          button("vrCopy", "copy", t("复制版本说明", "Copy notes"), "soft"),
          save,
        ),
      ) +
      `<div id="vrPanel">${rail(data, gitLog)}<div class="stack vrDetail">${overview(data)}${verification}${architecture(data)}${files(data)}${work(data)}</div></div>`;
    const railBox = find(".vrList"),
      current = railBox.querySelector('[aria-pressed="true"]');
    railBox.scrollLeft = Math.max(
      0,
      current.offsetLeft -
        railBox.firstElementChild.offsetLeft -
        railBox.clientWidth +
        current.offsetWidth,
    );
    railBox.scrollTop = Math.max(
      0,
      current.offsetTop -
        railBox.firstElementChild.offsetTop -
        railBox.clientHeight +
        current.offsetHeight,
    );
    for (const el of host.querySelectorAll("[data-version]"))
      el.onclick = () => load(el.dataset.version);
    for (const el of host.querySelectorAll("[data-file]"))
      el.onclick = () => followRelation("map", el.dataset.file);
    if (find("#vrBase"))
      find("#vrBase").onchange = (e) => load(item.name, e.target.value);
    find("#vrCopy").onclick = async () => {
      try {
        await navigator.clipboard.writeText(markdown(data));
        notify(
          t(
            "已复制 Markdown，请复核后分享。",
            "Markdown copied. Review before sharing.",
          ),
        );
      } catch {
        popup(
          t("复制版本说明", "Copy notes"),
          `<textarea rows="12" readonly>${esc(markdown(data))}</textarea>`,
        );
      }
    };
    find("#vrSave").onclick = async (e) => {
      const trigger = e.currentTarget;
      trigger.disabled = true;
      try {
        // Always preview the live tree against the latest baseline, never save the viewed historical state.
        const preview =
          !item.name &&
          (!data.history.length || data.base === data.history[0].name)
            ? data
            : await api("versions", { project });
        if (!live() || !trigger.isConnected || dlg.open) return;
        if (preview !== data) {
          gitLog = preview.commits;
          draw(preview);
        }
        saveDialog(project, preview, load, draw);
      } catch (e) {
        fail(e);
      } finally {
        trigger.disabled = false;
      }
    };
  }
  await load();
}
