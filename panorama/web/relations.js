// Every edge comes from project membership, a saved reference or the current source index.
export async function mount(host, project, focus) {
  const kinds = {
    project: [t("项目", "Project"), "#ffe196"],
    task: [t("任务", "Task"), "#75edad"],
    doc: [t("资料", "Documents"), "#6bdcff"],
    file: [t("源码", "Source"), "#a59aff"],
    module: [t("模块", "Modules"), "#788fff"],
    resource: [t("资源", "Resources"), "#53dbcb"],
    session: [t("会话", "Sessions"), "#ff9ab6"],
    idea: [t("想法", "Ideas"), "#ffc179"],
    point: [t("检查点", "Checkpoints"), "#dd98ff"],
  };
  const [{ items }, map] = await Promise.all([
    api("library", { project }),
    api("map", { project, action: "read" }).catch(() => null),
  ]);
  if (!host.isConnected || project !== pid) return;
  const nodes = new Map(),
    root = "project:" + project;
  function add(kind, id, title, detail = "", open) {
    const key = kind + ":" + id;
    if (!nodes.has(key))
      nodes.set(key, { key, kind, title, detail, open, links: new Map() });
    return key;
  }
  function link(a, b, why) {
    if (!nodes.has(a) || !nodes.has(b) || a === b) return;
    nodes.get(a).links.set(b, why);
    nodes.get(b).links.set(a, why);
  }
  add("project", project, state.project.name, state.project.vision, () =>
    go("home"),
  );
  for (const q of state.tasks)
    add(
      "task",
      q.id,
      q.id + " · " + q.title,
      (q.scope || "") + " " + (getPoint(q)?.next || ""),
      () => taskView(q.id),
    );
  for (const r of state.resources)
    add("resource", r.id, r.name, r.env + " · " + r.kind, () =>
      go("resources"),
    );
  for (const a of state.sessions)
    add(
      "session",
      a.id,
      a.platform + " · " + a.agent + " · " + a.id.slice(-4),
      a.id + " · " + (a.ref || stamp(a.registered)),
      () => go("team"),
    );
  for (const i of state.ideas) {
    const k = add("idea", i.id, i.title, "", () => go("tasks"));
    link(k, "task:" + i.task, t("转为任务", "Queued as"));
  }
  for (const r of state.runs)
    link(
      "session:" + r.session,
      "task:" + r.task,
      t("执行记录", "Run") + " · " + r.id,
    );
  for (const p of state.checkpoints) {
    const k = add(
      "point",
      p.id,
      p.id,
      p.note + " · " + p.checks + " · " + p.next,
      () => taskView(p.task),
    );
    link(k, "task:" + p.task, t("进度", "Progress"));
    link(k, "session:" + p.actor, t("记录人", "Author"));
  }
  for (const d of items) {
    const k = add(
      "doc",
      d.id,
      d.path,
      d.format.toUpperCase() + " · " + stamp(d.created),
      () => followRelation("library", d.id),
    );
    link(k, "task:" + d.task, t("关联任务", "Linked task"));
    link(k, "resource:" + d.resource, t("关联资源", "Linked resource"));
    if (d.source) {
      const valid =
        map?.status === "ready" && Object.hasOwn(map.files, d.source);
      link(
        k,
        add(
          "file",
          d.source,
          d.source.split("/").pop(),
          d.source,
          valid ? () => followRelation("map", d.source) : undefined,
        ),
        t("关联源码", "Linked file"),
      );
    }
  }
  if (map?.status === "ready") {
    for (const g of map.groups) {
      const k = add(
        "module",
        g.id,
        (en ? g.en : null) || g.name || g.id,
        g.files.length + " " + t("个文件", "files"),
        () => followRelation("map", g.files[0]),
      );
      for (const f of g.files)
        link(k, "file:" + f, t("模块成员", "Module file"));
    }
    for (const n of nodes.values())
      if (n.kind === "file") {
        for (const dep of map.files[n.detail]?.deps || [])
          link(n.key, "file:" + dep, t("依赖关系", "Dependency"));
      }
  }
  for (const n of nodes.values())
    if (n.kind !== "file" && n.kind !== "point")
      link(root, n.key, t("项目成员", "In project"));
  const all = [...nodes.values()];
  let selected = nodes.get(focus) || nodes.get(root),
    visible = [],
    points = [],
    yaw = 0,
    pitch = 0,
    zoom = 1;
  host.innerHTML =
    heading(
      t("知识图谱", "Knowledge graph"),
      t(
        "拖动旋转，滚轮缩放。选择节点查看关系与出处。",
        "Drag to rotate, scroll to zoom. Select a node to see its links.",
      ),
      btn(
        "go:library",
        t("管理资料", "Manage documents"),
        "folder-open",
        "soft",
      ),
    ) +
    `<div class="graphGrid"><section class="orbitBox"><div class="orbitTop"><b>${ic("orbit")} 3D · ${t("项目关系", "Project relations")}</b><small id="graphStats"></small></div><canvas id="orbit" aria-label="${t("三维关系图，亦可使用右侧列表浏览", "3D relations. Browse with the adjacent list as an alternative.")}"></canvas><div class="orbitTools">${[
      ["minus", "zoom-out", t("缩小", "Zoom out")],
      ["reset", "rotate-ccw", t("复位", "Reset")],
      ["plus", "zoom-in", t("放大", "Zoom in")],
    ]
      .map(
        ([cmd, icon, text]) =>
          `<button aria-label="${text}" data-zoom="${cmd}">${ic(icon)}</button>`,
      )
      .join("")}</div><div class="orbitLegend"></div></section>
 <section class="card stack orbitPanel"><div id="nodeInfo"></div>
 <input type="search" maxlength="120" id="nodeSearch" placeholder="${t("搜索全部节点", "Search all nodes")}" aria-label="${t("搜索全部节点", "Search all nodes")}">
 <select id="nodeType" aria-label="${t("节点类型", "Node type")}"><option value="">${t("全部类型", "All types")}</option>${Object.entries(
   kinds,
 )
   .filter(([k]) => all.some((n) => n.kind === k))
   .map(([k, [name]]) => `<option value="${k}">${name}</option>`)
   .join("")}</select>
 <div id="nodeList"></div></section></div><small class="orbitNote">${t("图中仅显示实际登记的关系。源码仅含已关联文件和索引模块。", "Only recorded relationships are shown. Code includes linked files and indexed modules.")} ${map?.status === "ready" ? "" : t("源码地图待更新。", "Refresh the source map to include modules.")}</small>`;
  const get = (s) => host.querySelector(s),
    canvas = get("canvas"),
    ctx = canvas.getContext("2d");
  function show() {
    const query = get("#nodeSearch").value.toLowerCase(),
      type = get("#nodeType").value;
    const matches = all.filter(
      (n) =>
        (!type || n.kind === type) &&
        (!query || (n.title + " " + n.detail).toLowerCase().includes(query)),
    );
    const adjacent = [...selected.links.keys()].map((k) => nodes.get(k));
    const list = query || type ? matches : adjacent;
    const group = [
      ...new Set([
        nodes.get(root),
        selected,
        ...list,
        ...(!query && !type ? all : []),
      ]),
    ].slice(0, 125);
    visible = group.map((n, i) => {
      if (!i) return { ...n, x: 0, y: 0, z: 0 };
      const y = 1 - (2 * (i - 0.5)) / (group.length - 1),
        a = 2.39996 * i,
        r = Math.sqrt(1 - y * y),
        dist = n.links.size > 1 ? 0.76 : 0.99;
      return {
        ...n,
        x: Math.cos(a) * r * dist,
        y: y * dist,
        z: Math.sin(a) * r * dist,
      };
    });
    get("#graphStats").textContent =
      visible.length + " / " + all.length + " " + t("节点", "nodes");
    get(".orbitLegend").innerHTML = Object.entries(kinds)
      .filter(([k]) => visible.some((v) => v.kind === k))
      .map(
        ([k, [name, color]]) =>
          `<span><svg width="9" height="9"><circle cx="4.5" cy="4.5" r="4" fill="${color}"/></svg> ${name}</span>`,
      )
      .join("");
    get("#nodeInfo").innerHTML =
      `<div class="row wrap">${tag(kinds[selected.kind][0], "teal")}<small>${adjacent.length} ${t("条关系", "links")}</small></div><h2>${esc(selected.title)}</h2><p>${esc(selected.detail)}</p>${selected.open ? `<button class="soft" id="openNode">${ic("link", 15)}${t("打开来源", "Open source")}</button>` : ""}`;
    if (selected.open) get("#openNode").onclick = selected.open;
    get("#nodeList").innerHTML =
      list
        .map(
          (n) =>
            `<button class="kbDoc" data-to="${esc(n.key)}"><span>${esc(n.title)}<small>${kinds[n.kind][0]} · ${esc(selected.links.get(n.key) || n.key)}</small></span></button>`,
        )
        .join("") || empty(t("暂无匹配节点", "No matching nodes"));
    get("#nodeList").scrollTop = 0;
    draw();
  }
  function select(key) {
    selected = nodes.get(key);
    get("#nodeType").value = get("#nodeSearch").value = "";
    show();
  }
  function draw() {
    const w = canvas.clientWidth,
      h = canvas.clientHeight;
    if (!w || !h) return;
    const d = Math.min(2, devicePixelRatio),
      cx = w / 2,
      cy = h / 2,
      r = Math.min(w * 0.37, h * 0.39) * zoom;
    canvas.width = Math.round(w * d);
    canvas.height = Math.round(h * d);
    ctx.scale(d, d);
    for (let i = 0; i < 280; i++) {
      ctx.fillStyle = "rgba(130,188,255," + (0.08 + (i % 7) * 0.055) + ")";
      ctx.fillRect((i * 176.138) % w, (i * i * 7.332) % h, 1.25, 1.25);
    }
    ctx.lineWidth = 0.8;
    ctx.strokeStyle = "#5c99e633";
    for (let i = -1; i <= 1; i++) {
      ctx.beginPath();
      ctx.ellipse(
        cx,
        cy,
        r * 1.07,
        r * (i ? 0.48 : 1.04),
        i * 0.7 + pitch,
        0,
        2 * Math.PI,
      );
      ctx.stroke();
    }
    points = visible
      .map((n) => {
        const x = n.x * Math.cos(yaw) - n.z * Math.sin(yaw),
          z = n.x * Math.sin(yaw) + n.z * Math.cos(yaw);
        const y = n.y * Math.cos(pitch) - z * Math.sin(pitch),
          depth = z * Math.cos(pitch) + n.y * Math.sin(pitch);
        const scale = 3.6 / (3.6 - depth);
        return {
          ...n,
          x: cx + x * r * scale,
          y: cy + y * r * scale,
          z: depth,
          scale,
          active: n.key === selected.key,
        };
      })
      .sort((a, b) => a.z - b.z);
    const byKey = new Map(points.map((p, i) => [p.key, i]));
    points.forEach((n, i) => {
      for (const key of n.links.keys()) {
        const j = byKey.get(key);
        if (j == null || j <= i) continue;
        const b = points[j],
          active = (n.active || b.active) && selected.key !== root;
        ctx.strokeStyle = active
          ? "#69ecffbd"
          : n.key === root || key === root
            ? "#659cff3c"
            : "#9bafff93";
        ctx.lineWidth = active ? 1.8 : 0.9;
        ctx.beginPath();
        ctx.moveTo(n.x, n.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      }
    });
    for (const n of points) {
      const color = kinds[n.kind][1],
        s = n.scale * (n.key === root ? 10 : n.active ? 8 : 5);
      ctx.fillStyle = color;
      ctx.shadowBlur = 17;
      ctx.shadowColor = color;
      ctx.beginPath();
      ctx.arc(n.x, n.y, s, 0, 7);
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.strokeStyle = n.active ? "white" : color + "60";
      ctx.lineWidth = n.active ? 1.6 : 1;
      ctx.beginPath();
      ctx.arc(n.x, n.y, s + 4, 0, 7);
      ctx.stroke();
      ctx.fillStyle = "#fff";
      ctx.beginPath();
      ctx.arc(n.x - 1, n.y - 1, s * 0.38, 0, 7);
      ctx.fill();
    }
    const labels = [];
    const score = (n) =>
      n.active
        ? 10
        : n.key === root
          ? 8
          : n.links.has(selected.key)
            ? 5 + n.z
            : n.z;
    ctx.font = '12px "Segoe UI", sans-serif';
    ctx.textAlign = "center";
    for (const n of [...points].sort((a, b) => score(b) - score(a))) {
      const limit = w < 500 ? 9 : 16,
        name = n.title.length > limit ? n.title.slice(0, limit) + "…" : n.title;
      const half = ctx.measureText(name).width / 2 + 6,
        x = Math.max(half + 3, Math.min(w - half - 3, n.x)),
        y = n.y + (n.key === root ? 30 : 24);
      if (
        y > h - 5 ||
        y < 16 ||
        labels.some(
          (l) => Math.abs(x - l.x) < half + l.half && Math.abs(y - l.y) < 24,
        )
      )
        continue;
      ctx.fillStyle = "#081426e0";
      ctx.fillRect(x - half, y - 14, half * 2, 20);
      ctx.fillStyle = n.active ? "white" : kinds[n.kind][1];
      ctx.fillText(name, x, y);
      labels.push({ x, y, half });
    }
  }
  let drag;
  canvas.onpointerdown = (e) => {
    canvas.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, y: e.clientY, a: yaw, b: pitch };
  };
  canvas.onpointermove = (e) => {
    if (drag) {
      yaw = drag.a + (e.clientX - drag.x) * 0.009;
      pitch = drag.b + (e.clientY - drag.y) * 0.009;
      draw();
    }
  };
  canvas.onpointerup = (e) => {
    if (drag && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 5) {
      const p = [...points]
        .reverse()
        .find((n) => Math.hypot(e.offsetX - n.x, e.offsetY - n.y) < 14);
      if (p) select(p.key);
    }
    drag = null;
  };
  canvas.onpointercancel = () => (drag = null);
  function resize(delta) {
    zoom = Math.max(0.5, Math.min(2.4, zoom + delta));
    draw();
  }
  canvas.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      resize(e.deltaY > 0 ? -0.1 : 0.1);
    },
    { passive: false },
  );
  get(".orbitTools").onclick = (e) => {
    const op = e.target.closest("button")?.dataset.zoom;
    if (!op) return;
    if (op === "reset") {
      yaw = pitch = 0;
      zoom = 1;
      draw();
    } else resize(op === "plus" ? 0.15 : -0.15);
  };
  get("#nodeList").onclick = (e) => {
    const key = e.target.closest("button")?.dataset.to;
    if (key) select(key);
  };
  get("#nodeSearch").oninput = get("#nodeType").onchange = show;
  const observer = new ResizeObserver(() => {
    if (host.isConnected) draw();
    else observer.disconnect();
  });
  observer.observe(canvas);
  show();
}
