// Loaded on demand by the D08 dashboard. No raw source or executable commands are fetched.
const base = (p) => p.split("/").pop();
const nameOf = (g) => (en ? g.en || g.name || g.id : g.name || g.id);
const cut = (v, n) => (v.length <= n ? v : "…" + v.slice(1 - n));
const modes = () => ({
  ast: "Python · AST",
  pattern: t("静态匹配", "Pattern match"),
  html: "HTML",
  file: t("仅路径", "Path only"),
  unparsed: t("解析失败", "Parse failed"),
});
const errorsMap = () => ({
  NO_ROOT: t(
    "先绑定本地 Git 仓库，再建立索引。",
    "Bind a local Git repository before indexing.",
  ),
  BAD_MAP_RULES: t(
    "panorama-map.json 不符合模块规则，请检查文件路径和字段。",
    "Review the fields and paths in panorama-map.json.",
  ),
  MAP_TOO_LARGE: t(
    "超出本地索引限制，请缩小项目范围。",
    "This project exceeds the local index limits.",
  ),
  GIT_ROOT_REQUIRED: t(
    "未找到已绑定的 Git 仓库，请检查目录。",
    "The linked Git repository is unavailable.",
  ),
});
function control(key, label, icon, cls = "soft") {
  return `<button type="button" class="${cls}" data-map="${key}">${icon ? ic(icon, 16) : ""}${label}</button>`;
}
function fileBtn(path, label, cls = "", extra = "") {
  return `<button type="button" data-file="${esc(path)}" title="${esc(path)}" class="${cls}">${label}${extra}</button>`;
}
function tree(files, selected, query, modulePaths) {
  const root = { folders: new Map(), paths: [] };
  let count = 0;
  for (const [path, info] of Object.entries(files)) {
    const symbol =
      query && info.symbols.find((s) => s.name.toLowerCase().includes(query));
    if (query && !symbol && !path.toLowerCase().includes(query) && !modulePaths.has(path)) continue;
    count++;
    let cur = root;
    for (const part of path.split("/").slice(0, -1)) {
      if (!cur.folders.has(part))
        cur.folders.set(part, { folders: new Map(), paths: [] });
      cur = cur.folders.get(part);
    }
    cur.paths.push([path, symbol]);
  }
  function branch(dir, pre) {
    const folders = Array.from(dir.folders, ([part, child]) => {
      const key = pre + part + "/";
      return `<details data-dir="${esc(key)}" ${query || selected.startsWith(key) ? "open" : ""}><summary>${ic("chevron-right", 13)}${ic("folder-open", 16)}${esc(part)}</summary>${branch(child, key)}</details>`;
    });
    return (
      folders.join("") +
      dir.paths
        .map(([path, symbol]) => {
          const f = files[path];
          return fileBtn(
            path,
            ic(f.test ? "test-tube-diagonal" : "file-code", 15) +
              `<span>${esc(base(path))}${symbol ? `<small>${esc(symbol.name)} · L${symbol.line}</small>` : ""}</span>`,
            path === selected ? "active" : "",
            f.entry ? `<i>${t("入口", "Entry")}</i>` : "",
          );
        })
        .join("")
    );
  }
  return (
    (query
      ? `<small class="matchCount">${count} ${t("个匹配文件", "matching files")}</small>`
      : "") + branch(root, "")
  );
}
function graph(file, group, data, view, offset) {
  const byModule = view === "modules";
  const gById = new Map(data.groups.map((g) => [g.id, g]));
  const nodes = new Map();
  if (byModule) {
    const owner = new Map();
    for (const g of data.groups) {
      nodes.set(g.id, {
        label: nameOf(g),
        desc: `${g.files.length} ${t("个文件", "files")}`,
        to: new Set(),
        from: new Set(),
      });
      for (const path of g.files) if (!owner.has(path)) owner.set(path, g.id);
    }
    for (const [path, item] of Object.entries(data.files)) {
      const src = owner.get(path);
      for (const dep of item.deps) {
        const target = owner.get(dep);
        if (src === target) continue;
        nodes.get(src).to.add(target);
        nodes.get(target).from.add(src);
      }
    }
  } else {
    for (const [path, item] of Object.entries(data.files))
      nodes.set(path, {
        label: base(path),
        desc: path.slice(0, -base(path).length) || "./",
        to: item.deps,
        from: item.usedBy,
      });
  }
  const key = byModule ? group.id : file;
  const pivot = nodes.get(key);
  const left = [...pivot.from],
    right = [...pivot.to];
  const pageSize = 5;
  const last = Math.max(
    1,
    Math.ceil(Math.max(left.length, right.length) / pageSize),
  );
  const row = Math.min(last - 1, offset);
  const page = (arr) => arr.slice(row * pageSize, (row + 1) * pageSize);
  const height = Math.max(
    268,
    55 + 65 * Math.max(page(left).length, page(right).length),
  );
  const cy = height / 2 + 10;
  const links = [],
    boxes = [];
  function node(id, x, y, where) {
    const { label, desc } = nodes.get(id);
    const center = where === "center",
      w = center ? 208 : 204;
    const meta = byModule ? nameOf(gById.get(id)) : id;
    const act = center
      ? ""
      : `tabindex="0" role="button" aria-label="${esc(meta)}" data-${byModule ? "module" : "file"}="${esc(id)}"`;
    return `<g class="mapNode ${where}" transform="translate(${x},${y})" ${act}><title>${esc(meta)}</title>
      <rect x="${-w / 2}" y="-24" width="${w}" height="48" rx="10"/>
      <circle cx="${13 - w / 2}" cy="-5" r="3.5"/>
      <text x="${24 - w / 2}" y="-2" font-size="13.5" font-weight="600">${esc(cut(label, /[\u4e00-\u9fff]/.test(label) ? 12 : 22))}</text>
      <text x="${24 - w / 2}" y="15" font-size="11" class="nodeDesc">${esc(cut(desc, /[\u4e00-\u9fff]/.test(desc) ? 14 : 26))}</text></g>`;
  }
  for (const [side, all] of [
    ["left", left],
    ["right", right],
  ]) {
    const isLeft = side === "left",
      x = isLeft ? 122 : 678;
    const list = page(all);
    boxes.push(
      `<text class="edgeLabel ${side}" x="${x}" y="24" text-anchor="middle">${isLeft ? t("引用方", "Imported by") : t("依赖项", "Imports")} · ${all.length}</text>`,
    );
    if (!all.length)
      boxes.push(
        `<text class="nodeDesc" x="${x}" y="${cy + 5}" text-anchor="middle">${t("未识别到本地引用", "No local links found")}</text>`,
      );
    list.forEach((id, i) => {
      const y = cy + (i - (list.length - 1) / 2) * 64,
        start = isLeft ? 225 : 505,
        end = isLeft ? 293 : 573;
      let a = isLeft ? y : cy,
        b = isLeft ? cy : y;
      links.push(
        `<path d="M${start},${a} C${start + 38},${a} ${end - 38},${b} ${end},${b}" stroke="${isLeft ? "#928aff" : "#4cdac7"}" fill="none" opacity=".87" stroke-width="1.7" marker-end="url(#arr-${side})"/>`,
      );
      boxes.push(node(id, x, y, side));
    });
  }
  return `<div class="mapSurface"><svg role="group" aria-label="${t("本地依赖关系", "Local dependencies")}" viewBox="0 0 800 ${height}">
    <defs>${["left", "right"].map((d, i) => `<marker id="arr-${d}" markerWidth="6" markerHeight="6" refX="5" refY="3" orient="auto"><path fill="${i ? "#4cdac7" : "#a79bff"}" d="M0,0 L6,3 L0,6Z"/></marker>`).join("")}
      <linearGradient id="mapCenter" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#40448c"/><stop offset="1" stop-color="#143d5b"/></linearGradient>
    </defs>
    <g fill="none" stroke="#727eff" opacity=".29"><circle cx="400" cy="${cy}" r="94" stroke-dasharray="2,5"/><circle cx="400" cy="${cy}" r="78"/><ellipse cx="400" cy="${cy}" rx="119" ry="54" transform="rotate(-24 400 ${cy})"/></g>
    <circle cx="400" cy="${cy - 78}" r="3.5" fill="#8f9dff"/>
    ${links.join("")}${boxes.join("")}${node(key, 400, cy, "center")}</svg></div>
    ${last > 1 ? `<div class="row graphPages">${control("prev", t("上一组", "Previous"), "", "link")}<small>${row + 1} / ${last}</small>${control("next", t("下一组", "Next"), "", "link")}</div>` : ""}`;
}

let poll;
export function mount(host, project, initial,sourcePath=null) {
  clearInterval(poll);
  let selected = "",
    group,
    task = initial || "",
    data,
    view = "files",
    offset = 0,
    seq = 0,
    checking = false,
    locationText = "";
  const find = (sel) => host.querySelector(sel);
  const live = () => host.isConnected && project === pid && page === "map";
  const tasks = state.tasks
    .map(
      (q) =>
        `<option value="${q.id}" ${task === q.id ? "selected" : ""}>${esc(q.id + " · " + q.title)}</option>`,
    )
    .join("");
  host.innerHTML =
    heading(
      t("源码地图", "Source map"),
      t(
        "从任务追到入口文件、函数和测试。仅分析本地仓库。",
        "Trace tasks to entry points, symbols and tests in the local repository.",
      ),
      actions(
        control(
          "refresh",
          t("更新索引", "Update index"),
          "refresh-cw",
          "primary",
        ),
      ),
    ) + `<div id="mapStatus" role="status"></div><div id="mapBody"></div>`;
  const body = find("#mapBody"),
    status = find("#mapStatus");
  function choose(path, preferred) {
    selected = path;
    const groups = data.groups.filter((g) => g.files.includes(path));
    group = groups.find((g) => g.id === preferred) || groups[0];
    offset = 0;
  }
  function routeLine() {
    const r = data.route;
    const why = {
      keyword: t("按标题关键词推荐", "Suggested by title"),
      scope: t("匹配任务目录", "Task scope match"),
      symbol: t("匹配符号名称", "Symbol match"),
      path: t("匹配文件名", "File match"),
      none: t(
        "没有明确关联，请搜索文件或函数",
        "No match. Search by file or symbol.",
      ),
    };
    return `<div class="mapRoute">
      <div class="scopeSelection">${ic("route")}<select id="mapTask" aria-label="${t("按任务定位", "Locate task")}"><option value="">${t("选择任务，定位代码", "Locate a task")}</option>${tasks}</select></div>
      ${r ? `<div class="group wrap">${tag(why[r.reason], r.paths.length ? "blue" : "amber")}${r.paths.length ? control("resetTask", t("返回推荐位置", "Show match"), "", "link") : ""}<small>${t("仅供阅读，不授予执行权限", "Navigation only. No grant.")}</small></div>` : mut(t("也可直接在下方查找模块、文件、符号或接口。", "Or search modules, files, symbols and APIs below."))}</div>`;
  }
  function renderList() {
    const q = find("#mapQuery").value.trim().toLowerCase();
    const list = find("#sourceTree");
    const opened = new Set(
      [...list.querySelectorAll("details[open]")].map((x) => x.dataset.dir),
    );
    const groups = q ? data.groups.filter(g => g.custom && [g.name, g.en, g.id].some(
      label => label?.toLowerCase().includes(q)
    )) : [];
    list.innerHTML = tree(data.files, selected, q, new Set(groups.flatMap(g => g.files)));
    for (const item of list.querySelectorAll("details"))
      if (opened.has(item.dataset.dir)) item.open = true;
    const active = list.querySelector(".active");
    if (!q && active) {
      const delta =
        active.getBoundingClientRect().top - list.getBoundingClientRect().top;
      if (delta < 0 || delta + 35 > list.clientHeight)
        list.scrollTop += delta - list.clientHeight / 2;
    }
    return groups[0];
  }
  function details() {
    const f = data.files[selected],
      focus = group.focus;
    const q = find("#mapQuery").value.trim().toLowerCase();
    const symbolMatch = q && f.symbols.some(s => s.name.toLowerCase().includes(q));
    const highlight = (s) =>
      symbolMatch ? s.name.toLowerCase().includes(q) : s.name === focus;
    const symbols = [...f.symbols].sort(
      (a, b) => Number(highlight(b)) - Number(highlight(a)),
    );
    const first = symbols.find(highlight);
    locationText = first
      ? selected + ":" + first.line + " · " + first.name
      : selected;
    const nav = group.files
      .map((p) => fileBtn(p, esc(base(p)), p === selected ? "chosen" : ""))
      .join("");
    const graphTabs = `<div class="graphTabs">${control("files", t("文件依赖", "Files"), "", view === "files" ? "selected" : "")}${control("modules", t("模块关系", "Modules"), "", view === "modules" ? "selected" : "")}</div>`;
    const lines = symbols
      .map(
        (s) =>
          `<button class="symbolLine ${highlight(s) ? "hit" : ""}" data-loc="${esc(selected)}:${s.line}" title="${t("复制位置", "Copy location")}"><span>L${s.line}</span><b>${esc(s.name)}</b><small>${esc(s.kind)}</small>${ic("copy", 14)}</button>`,
      )
      .join("");
    const isTest = f.test || f.entry;
    const checks = group.checks
      .map(
        (c, i) =>
          `<div class="row"><code>${esc(c)}</code>${control("check-" + i, "", "copy", "quiet")}</div>`,
      )
      .join("");
    find("#mapDetail").innerHTML = `<section class="card mapGraph">
      <div class="row wrap"><div class="group grow">${ic("network")}<h2>${esc(nameOf(group))}</h2>${isTest ? tag(f.test ? t("测试", "Test") : t("入口", "Entry"), "blue") : ""}</div>${graphTabs}</div>
      <div class="quickRoute row wrap"><code>${esc(locationText)}</code>${control("copyRoute", t("复制给 AI", "Copy for AI"), "copy", "link")}</div>
      <div class="moduleFiles">${nav}</div>${graph(selected, group, data, view, offset)}
      <div class="group wrap graphFooter">${ic("git-branch", 14)}${t("箭头表示静态引用方向，点击节点继续追踪。", "Arrows follow static imports. Select a node to explore.")}${view === "modules" ? mut(t("重叠文件按首个模块统计", "Shared files count in the first module")) : ""}</div>
      </section>
      <section class="card symbolCard"><div class="row wrap"><div class="group grow">${ic("file-code")}<b id="sourcePath">${esc(selected)}</b></div>${control("copyPath", t("复制路径", "Copy path"), "copy", "link")}</div>
      <div class="row wrap symbolMeta"><small>${modes()[f.mode]} · ${symbols.length} ${t("个符号", "symbols")}${f.limited ? t(" · 部分", " · partial") : ""}</small>${symbols.length ? mut(t("点击符号复制文件与行号", "Select a symbol to copy path and line")) : ""}</div>
      <div class="symbolList">${lines || mut(t("没有识别到声明或接口。", "No declarations or endpoints identified."))}</div>
      </section>
      <section class="card checkCard"><div class="row wrap"><h2>${ic("test-tube-diagonal")}${t("建议验证", "Suggested checks")}</h2>${tag(t("未执行", "Not run"))}</div>
      ${checks || `<p>${t("该模块未匹配到可生成命令的测试文件。", "No supported test command found for this module.")}</p>`}
      ${checks ? `<small>${t("根据模块内的测试文件生成。请在可信项目的根目录核对后运行。", "Derived from module test files. Review before running in a trusted repository.")}</small>` : ""}</section>`;
    const surface = find(".mapSurface");
    surface.scrollLeft = Math.max(
      0,
      (surface.scrollWidth - surface.clientWidth) / 2,
    );
    const chosen = find(".moduleFiles .chosen");
    if (chosen)
      chosen.parentElement.scrollLeft =
        chosen.offsetLeft - chosen.parentElement.offsetLeft - 6;
    const next = find('[data-map="next"]');
    if (next) {
      find('[data-map="prev"]').disabled = offset === 0;
      const paging = find(".graphPages small").textContent.split(" / ");
      next.disabled = paging[0] === paging[1];
    }
    for (const b of host.querySelectorAll('[data-map^="check-"]'))
      b.setAttribute("aria-label", t("复制验证命令", "Copy test command"));
  }
  function display() {
    if (data.status !== "ready") {
      const missing = data.status === "missing";
      status.innerHTML = "";
      body.innerHTML = `<section class="card mapBlank"><h2>${ic(missing ? "map" : "circle-alert")}${missing ? t("建立第一份源码地图", "Build your first map") : t("工作区已变化", "Workspace changed")}</h2><p>${missing ? t("将读取 Git 中已跟踪及未忽略的本地代码。索引保存在你的电脑上，不保存源码原文。", "Reads tracked and non-ignored local code. Only index metadata is saved on this computer.") : t("为避免使用已移动或删除的文件，旧地图已隐藏。更新后再继续定位。", "The previous map is hidden to avoid obsolete paths. Refresh to continue.")}</p>${control("refresh", missing ? t("建立索引", "Build index") : t("更新索引", "Update index"), "refresh-cw", "primary")}</section>`;
      return;
    }
    const paths = Object.keys(data.files);
    status.innerHTML = `<div class="row wrap mapStats"><div class="group wrap">${tag(t("索引可用", "Ready"), "teal")}<b>${paths.length} ${t("文件", "files")}</b><b>${data.symbols} ${t("符号", "symbols")}</b><b>${data.groups.length} ${t("模块", "modules")}</b></div><small>${stamp(data.built)} · ${t("解析", "Parsed")} ${data.parsed} · ${t("复用", "Reused")} ${data.reused} · ${t("移除", "Removed")} ${data.removed}</small></div>`;
    if (!paths.length) {
      body.innerHTML = empty(
        t(
          "没有可索引的源码。请检查文件类型与忽略设置。",
          "No eligible sources. Review file types and ignore rules.",
        ),
      );
      return;
    }
    const path =
      (sourcePath && Object.hasOwn(data.files,sourcePath) ? sourcePath:null)||
      data.route?.selected ||
      (data.files[selected] ? selected : null) ||
      data.groups[0].files[0];
    if(sourcePath && path!==sourcePath)notify(t("该文件已不在当前索引中。","This file is no longer indexed."));
    sourcePath=null;
    choose(path, data.route?.group);
    body.innerHTML =
      routeLine() +
      `<div class="sourceGrid"><section class="card browserCard">
      <div class="row"><h2>${ic("folder-tree")}${t("项目目录", "Files")}</h2>${control("collapse", t("收起", "Collapse"), "", "link")}</div>
      <div class="sourceSearch">${ic("search", 16)}<input id="mapQuery" aria-label="${t("搜索源码索引", "Search source index")}" autocomplete="off" placeholder="${t("模块、文件、函数、接口…", "Modules, files, APIs…")}"></div>
      <div id="sourceTree"></div><div class="moduleList"><h2>${ic("layers")}${t("功能模块", "Modules")}</h2><select id="moduleSelect" aria-label="${t("选择模块", "Choose module")}">${data.groups.map((g) => `<option value="${esc(g.id)}">${esc(nameOf(g))} · ${g.files.length}</option>`).join("")}</select></div>
      <details class="mapCoverage"><summary>${t("索引范围", "Coverage")} · ${data.partial} ${t("部分解析", "partial")}</summary>
      <p>${t("只读静态分析。仅路径、未解析或被截断的文件计入部分解析。忽略动态加载、外部包和未解析的别名。", "Static analysis. Partial includes path-only, failed or truncated files. Dynamic loading, external packages and unresolved aliases may be absent.")}</p>
      <p>${t("额外跳过的候选文件", "Additional candidates skipped")} · ${data.skipped}</p>${control("full", t("重新解析全部", "Rebuild all"), "rotate-ccw", "link")}</details>
      </section><div class="stack" id="mapDetail"></div></div>`;
    find("#mapTask").value = task;
    find("#moduleSelect").value = group.id;
    renderList();
    details();
  }
  async function load(action) {
    const serial = ++seq;
    host.setAttribute("aria-busy", "true");
    status.innerHTML = `<p>${t("正在核对本地索引…", "Checking local index…")}</p>`;
    body.innerHTML = "";
    try {
      const value = await api("map", { project, action, task: task || null });
      if (!live() || seq !== serial) return;
      data = value;
      display();
    } catch (e) {
      if (!live() || seq !== serial) return;
      status.innerHTML = "";
      body.innerHTML = `<div class="card mapBlank"><h2>${ic("circle-alert")}${esc(errorsMap()[e.message] || msg(e))}</h2>${e.message === "NO_ROOT" ? binding() : control("read", t("重新检查", "Check again"), "refresh-cw", "soft")}</div>`;
    } finally {
      if (live() && seq === serial) host.removeAttribute("aria-busy");
    }
  }
  function goFile(path, groupId) {
    choose(path, groupId);
    find("#moduleSelect").value = group.id;
    find("#mapQuery").value = "";
    renderList();
    details();
    if (innerWidth <= 780)
      find("#mapDetail").scrollIntoView({ block: "start" });
  }
  async function copy(value) {
    try {
      await navigator.clipboard.writeText(value);
      notify(t("已复制", "Copied"));
    } catch {
      popup(t("复制内容", "Copy text"), `<pre>${esc(value)}</pre>`);
    }
  }
  host.onchange = (e) => {
    if (e.target.id === "mapTask") {
      task = e.target.value;
      sourceFocus = { pid: project, task };
      history.replaceState(
        null,
        "",
        "#" + project + "/map" + (task ? "/" + task : ""),
      );
      load("read");
    }
    if (e.target.id === "moduleSelect") {
      const g = data.groups.find((x) => x.id === e.target.value);
      goFile(g.files[0], g.id);
    }
  };
  host.oninput = (e) => {
    if (e.target.id !== "mapQuery") return;
    const matched = renderList();
    const first = find("#sourceTree [data-file]");
    if (!first && e.target.value.trim()) {
      find("#mapDetail").innerHTML = empty(
        t(
          "未找到匹配项，请换用文件名、函数名或接口路径。",
          "No matches. Try a file, symbol or endpoint.",
        ),
      );
      return;
    }
    if (first && e.target.value.trim()) {
      const hit = matched?.files.find(path => data.files[path].symbols.some(s=>s.name===matched.focus));
      choose(hit || matched?.files[0] || first.dataset.file, matched?.id);
      find("#moduleSelect").value = group.id;
      for (const b of host.querySelectorAll("#sourceTree [data-file]"))
        b.classList.toggle("active", b.dataset.file === selected);
    }
    details();
  };
  host.onkeydown = (e) => {
    if (["Enter", " "].includes(e.key) && e.target.matches("g[role=button]")) {
      e.preventDefault();
      e.target.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    }
  };
  host.onclick = (e) => {
    const el = e.target.closest(
      "[data-map],[data-file],[data-module],[data-loc]",
    );
    if (!el || !live() || host.getAttribute("aria-busy")) return;
    const { file, module, map, loc } = el.dataset;
    if (file) {
      if (el.closest("#sourceTree") && find("#mapQuery").value.trim()) {
        choose(file, group?.id);
        find("#moduleSelect").value = group.id;
        renderList();
        details();
        if (innerWidth <= 780)
          find("#mapDetail").scrollIntoView({ block: "start" });
        return;
      }
      return goFile(file, group?.id);
    }
    if (module) {
      const g = data.groups.find((x) => x.id === module);
      return goFile(g.files[0], g.id);
    }
    if (loc) return copy(loc);
    if (["full", "refresh", "read"].includes(map)) return load(map);
    if (map === "resetTask")
      return goFile(data.route.selected, data.route.group);
    if (map === "collapse")
      for (const d of host.querySelectorAll("#sourceTree details"))
        d.open = false;
    if (map === "copyRoute") {
      const heading = task ? project + " / " + task : project;
      const lines = [
        heading,
        t(
          "请先只读核对以下源码位置。",
          "Review these locations read-only first.",
        ),
        t("当前位置", "Location") + " · " + locationText,
        t("模块", "Module") +
          " · " +
          nameOf(group) +
          " · " +
          group.files.slice(0, 10).join(", "),
        t("直接依赖", "Imports") +
          " · " +
          (data.files[selected].deps.slice(0, 10).join(", ") || "—"),
        t("建议验证（未执行）", "Suggested checks (not run)") +
          " · " +
          (group.checks.join(" | ") || "—"),
        t(
          "先确认当前索引与工作区一致。此信息不授予执行、修改或发布权限。",
          "Verify freshness first. These references grant no permission to execute, edit or publish.",
        ),
      ];
      return copy(lines.join("\n"));
    }
    if (map === "copyPath") return copy(selected);
    if (map?.startsWith("check-"))
      return copy(group.checks[Number(map.slice(6))]);
    if (["files", "modules"].includes(map)) {
      view = map;
      offset = 0;
      details();
    }
    if (map === "prev" || map === "next") {
      offset = Math.max(0, offset + (map === "prev" ? -1 : 1));
      details();
    }
  };
  async function watch() {
    if (!live()) {
      clearInterval(timer);
      return;
    }
    if (
      document.hidden ||
      checking ||
      host.getAttribute("aria-busy") ||
      data?.status !== "ready"
    )
      return;
    const serial = seq;
    checking = true;
    try {
      const probe = await api("map", { project, action: "check" });
      if (
        live() &&
        serial === seq &&
        (probe.status !== data.status || probe.built !== data.built)
      )
        await load("read");
    } catch {
      if (live() && serial === seq) await load("read");
    } finally {
      ((checking = false), (locationText = ""));
    }
  }
  const timer = setInterval(watch, 15000);
  poll = timer;
  load("read");
}
