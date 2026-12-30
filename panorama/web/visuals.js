// Offline, deterministic SVGs. Only escaped labels and validated colors enter markup.
const clean = (s) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
function fit(s, limit) {
  let value = "",
    w = 0;
  for (const c of String(s)) {
    w += c.charCodeAt(0) > 255 ? 1 : 0.57;
    if (w > limit) return value + "…";
    value += c;
  }
  return value;
}
const text = (
  x,
  y,
  s,
  size = 18,
  fill = "#16243f",
  weight = 500,
  align = "start",
) =>
  `<text x="${x}" y="${y}" font-size="${size}" fill="${fill}" font-weight="${weight}" text-anchor="${align}">${clean(s)}</text>`;
const rect = (x, y, w, h, c, r = 13, edge = "none") =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${c}" stroke="${edge}"/>`;
const path = (d, c, w = 2) =>
  `<path d="${d}" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" fill="none"/>`;
const start = (s) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 460" width="800" height="460" role="img" aria-label="${clean(s).replaceAll('"', "&quot;")}" font-family="Segoe UI,Microsoft YaHei,sans-serif">`;
const num = (i) => String(i + 1).padStart(2, "0");
const color = (s) => (/^#[a-f0-9]{6}$/i.test(s.accent) ? s.accent : "#5e58d6");
const ink = (c) =>
  [1, 3, 5].reduce(
    (a, k, i) => a + parseInt(c.slice(k, k + 2), 16) * [0.299, 0.587, 0.114][i],
    0,
  ) > 151
    ? "#101c34"
    : "#fff";
const light = "#eff6ff",
  aqua = "#7beddd";
function mock(p, i) {
  const s = p.spec,
    accent = color(s),
    fg = ink(accent),
    flow = s.flow,
    tool = ["cli", "skill"].includes(s.kind);
  const label = fit(flow[i], 14),
    next = fit(flow[i + 1] || t("完成", "Done"), 13);
  let svg =
    start(s.name) + rect(0, 0, 800, 460, tool ? "#0a1426" : "#eef2fa", 0);
  if (tool) {
    svg +=
      rect(24, 22, 752, 415, "#101d32", 15, "#2e4565") +
      rect(24, 22, 752, 56, "#21304e", 14);
    svg += ["#fa8282", "#f8c26d", "#79e8ce"]
      .map((c, n) => rect(46 + n * 23, 44, 12, 12, c, 6))
      .join("");
    svg += text(400, 58, fit(s.name, 25), 20, light, 650, "middle");
    svg += text(50, 122, ">  " + s.id + "    /    " + label, 23, aqua, 600);
    flow.forEach((v, n) => {
      svg += text(
        54,
        169 + n * 34,
        (n < i ? "✓   " : n === i ? "›    " : "·    ") +
          num(n) +
          "    " +
          fit(v, 30),
        20,
        n === i ? light : n < i ? aqua : "#8495b0",
      );
    });
    return (
      svg +
      rect(46, 372, 707, 45, accent, 9) +
      text(61, 402, fit(p.surfaces[i][1], 34), 19, fg) +
      "</svg>"
    );
  }
  const booking = /预约|booking|appointment/i.test(s.idea);
  svg +=
    rect(0, 0, 800, 72, "#fff", 0) +
    rect(26, 16, 40, 40, accent, 12) +
    path("M36 42l9-14 10 14m-14-5h10", fg, 3);
  svg +=
    text(80, 45, fit(s.name, 20), 23, "#1b2844", 700) +
    text(643, 44, t("我的记录", "My activity"), 16, "#526580");
  svg +=
    rect(733, 17, 38, 38, accent, 19) +
    text(752, 42, Array.from(s.audience)[0] || "U", 18, fg, 700, "middle");
  svg += rect(24, 94, 232, 342, "#fff", 17);
  svg += text(46, 137, t("操作流程", "Your steps"), 18, "#526580", 600);
  flow.forEach((v, n) => {
    const y = 155 + n * 44;
    if (n === i) svg += rect(35, y, 210, 41, accent, 9);
    svg +=
      text(48, y + 27, num(n), 15, n === i ? fg : "#7183a1", 650) +
      text(
        82,
        y + 27,
        fit(v, 9),
        17,
        n === i ? fg : "#475474",
        n === i ? 700 : 500,
      );
  });
  svg += rect(274, 94, 502, 342, "#fff", 17);
  svg += text(300, 144, label, 27, "#1b2844", 700);
  svg += text(300, 177, fit(p.surfaces[i][1], 26), 17, "#586c89");
  if (booking && /时段|slot/i.test(flow[i])) {
    [0, 1, 2, 3, 4, 5].forEach((n) => {
      const x = 301 + (n % 3) * 151,
        y = 201 + Math.floor(n / 3) * 70,
        c = n === 1 ? accent : n === 3 ? "#f1f3f7" : "#fafbff";
      svg +=
        rect(x, y, 137, 55, c, 11, "#dce2ef") +
        text(
          x + 69,
          y + 35,
          ["09:00", "10:30", "11:00", "14:00", "16:30", "18:00"][n],
          22,
          n === 1 ? fg : n === 3 ? "#a7b4c9" : "#16243f",
          600,
          "middle",
        );
    });
  } else {
    const entries =
      booking && i === 0
        ? [
            t("基础护理", "Basic grooming"),
            t("洗护与造型", "Wash & styling"),
            t("健康检查", "Health check"),
          ]
        : [flow[i], flow[i + 1] || s.audience, s.focus?.title || flow.at(-1)];
    entries.forEach((v, n) => {
      const y = 194 + n * 50;
      svg += rect(
        300,
        y,
        448,
        43,
        n === 0 ? "#f2f5ff" : "#f8f9fd",
        9,
        n === 0 ? accent : "#e1e7f1",
      );
      svg += rect(
        313,
        y + 11,
        21,
        21,
        n === 0 ? accent : "#fff",
        11,
        n === 0 ? accent : "#bbc7dc",
      );
      if (!n) svg += path(`M318 ${y + 21}l4 4 6-7`, fg, 2);
      svg += text(347, y + 29, fit(v, 20), 18, "#243355", 600);
      if (booking && !i)
        svg += text(
          727,
          y + 28,
          [30, 60, 20][n] + " min",
          16,
          "#586e91",
          500,
          "end",
        );
    });
  }
  svg +=
    text(300, 398, i + 1 + " / " + flow.length, 18, "#6b7b98", 600) +
    rect(437, 363, 310, 52, accent, 12) +
    text(592, 396, next + "   →", 20, fg, 650, "middle");
  return svg + "</svg>";
}
function topology(p) {
  const s = p.spec,
    a = p.architecture,
    c = color(s);
  const opts = {
    accounts: t("登录与权限", "Identity"),
    payment: t("在线支付", "Payments"),
    notify: t("通知服务", "Notifications"),
    ai: t("模型调用", "Model API"),
  };
  const modules = [
    [a[2][0], a[2][1]],
    ...a.slice(3),
    ...s.options
      .filter((k) => opts[k])
      .map((k) => [
        opts[k],
        s.launch === "prototype"
          ? t("样例与模拟", "Mock only")
          : t("待接入", "Proposed"),
      ]),
  ];
  let svg =
    start(s.name) +
    `<defs><pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="#698feb" stroke-opacity=".15"/></pattern><radialGradient id="halo"><stop stop-color="${c}" stop-opacity=".54"/><stop offset="1" stop-color="#0b1429" stop-opacity="0"/></radialGradient></defs>`;
  svg +=
    rect(0, 0, 800, 460, "#0b1429", 0) +
    rect(0, 0, 800, 460, "url(#grid)", 0) +
    rect(92, 48, 600, 385, "url(#halo)", 0);
  svg +=
    text(32, 49, fit(s.name, 19), 24, light, 700) +
    text(
      766,
      46,
      t("建议架构   /   未验证", "PROPOSED   /   UNVERIFIED"),
      15,
      aqua,
      650,
      "end",
    );
  const node = (x, y, w, h, k, v, primary = false) => {
    const mid = x + w / 2;
    let box = rect(
      x,
      y,
      w,
      h,
      primary ? "#21396a" : "#12243e",
      13,
      primary ? "#83beff" : "#396690",
    );
    if (primary) box += rect(mid - 22, y + 15, 44, 4, aqua, 2);
    box += text(
      mid,
      y + h / 2 - (v ? 4 : -6),
      fit(k, (w - 18) / 19),
      19,
      light,
      670,
      "middle",
    );
    if (v)
      box += text(
        mid,
        y + h / 2 + 21,
        fit(v, (w - 18) / 15),
        15,
        "#9ed7fb",
        500,
        "middle",
      );
    return box;
  };
  svg += path("M213 245H290M489 245H537", aqua, 3);
  svg += path("M277 237l9 8-9 8", aqua, 2);
  const spacing = 344 / modules.length;
  modules.forEach(([k, v], n) => {
    const y = 73 + spacing * (n + 0.5);
    svg +=
      path(`M537 245V${y}H575`, "#69caf4", 2) +
      path(`M566 ${y - 6}l8 6-8 6`, aqua);
    svg += node(
      576,
      y - Math.min(76, spacing - 7) / 2,
      204,
      Math.min(76, spacing - 7),
      k,
      spacing >= 64 ? v : "",
    );
  });
  svg +=
    node(20, 196, 194, 98, a[0][0], a[0][1]) +
    node(290, 186, 199, 118, a[1][0], a[1][1], true);
  svg += text(
    25,
    431,
    "THOTH CONSOLE     /     " + t("架构拓扑", "ARCHITECTURE"),
    14,
    "#8fa8ce",
    600,
  );
  return svg + "</svg>";
}

export function artwork(p, mode = "ui", step = 0) {
  return mode === "map" ? topology(p) : mock(p, step);
}
export function saveArt(p, mode, step) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([artwork(p, mode, step)], { type: "image/svg+xml;charset=utf-8" }),
  );
  a.download =
    p.spec.id +
    "-" +
    (mode === "map" ? "topology" : "preview-" + (step + 1)) +
    ".svg";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 3000);
}
export function draw(host, plan, view) {
  if (!host) return;
  const s = plan.spec;
  if (!view.mode) view.mode = "ui";
  view.step = Math.min(view.step ?? 0, s.flow.length - 1);
  function button(key, label, on = false) {
    return `<button type="button" class="${on ? "soft" : "quiet"}" data-art="${key}" aria-pressed="${on}">${label}</button>`;
  }
  function paint() {
    host.innerHTML = `<div class="artToolbar"><div>${button("ui", t("界面预览", "Screen"), view.mode === "ui")}${button("map", t("架构拓扑", "Topology"), view.mode === "map")}</div>${button("export", ic("book-open", 15) + t("导出 SVG", "Save SVG"))}</div>
 <div class="artFrame">${artwork(plan, view.mode, view.step)}</div>
 ${view.mode === "ui" ? `<div class="artSteps">${s.flow.map((v, i) => button(i, esc(v), view.step === i)).join("")}</div>` : ""}
 <small>${view.mode === "ui" ? t("交互示意 · 样例内容，切换步骤查看不同页面。", "Illustrative content. Select a step to preview the screen.") : t("立项建议 · 以源码扫描结果为准。", "Proposed architecture. Check the actual source for evidence.")}</small>`;
  }
  host.onclick = (e) => {
    const key = e.target.closest("[data-art]")?.dataset.art;
    if (!key) return;
    if (key === "export") return saveArt(plan, view.mode, view.step);
    if (key === "map" || key === "ui") view.mode = key;
    else view.step = Number(key);
    paint();
  };
  paint();
}
