// Browser and CLI both use the server's allowlisted document and Markdown.
export const button = (op, text, icon, cls = "outline") =>
  `<button type="button" class="${cls}" data-rp="${op}">${ic(icon, 16)}${text}</button>`;
const value = (n) => n ?? "—";
const flag = (state, name) =>
  `<span class="rpFlag rp-${state}">${ic(state === "ok" ? "circle-check" : state === "missing" ? "circle-alert" : "circle-dashed", 15)}${esc(name)}</span>`;
const checks = [
  "identity",
  "grant",
  "chain",
  "ack",
  "summary",
  "point",
  "marker",
  "files",
];
const workspace = [
  "zh.txt",
  "en.txt",
  "draft.txt",
  "only_expected",
  "head",
  "rules",
  "entry",
];

function summary(r) {
  const m = r.metrics;
  const stat = (name, count, max, detail, icon) =>
    `<div class="rpStat"><div>${ic(icon, 17)}${name}</div><b>${value(count)}${max ? `<small> / ${max}</small>` : ""}</b><span>${detail}</span></div>`;
  const trail = r.stages
    .map(
      (s) =>
        `<span class="rpDot rp-${s.state}" title="${esc(r.labels[s.state])}"></span>`,
    )
    .join("");
  const verified = r.phase === "review",
    attention = ["blocked", "unavailable"].includes(r.phase);
  return `<section class="rpBanner ${attention ? "rpAlert" : ""}">
  <div class="rpRow"><div class="rpLine"><span class="rpSource">${ic(r.source === "local" ? "hard-drive" : "test-tube-diagonal", 15)}${esc(r.origin)}</span><span>${esc(r.scenario)}${r.revision !== null ? " · r" + r.revision : ""}</span></div>${r.source === "example" ? `<div class="rpSwitch">${button("sample", t("完整示例", "Complete"), "circle-check", r.example === "complete" ? "selected" : "")}${button("gap", t("异常示例", "Missing evidence"), "circle-alert", r.example === "gap" ? "selected" : "")}</div>` : button("refresh", t("刷新报告", "Refresh"), "refresh-cw", "soft")}</div>
  <div class="rpLead"><div class="rpBadge">${ic(verified ? "shield-check" : attention ? "shield-alert" : "clock-3", 27)}</div><div><h2>${esc(r.outcome)}</h2><p>${esc(r.next)}</p></div></div>
  <div class="rpStats">
  ${stat(t("已核对步骤", "Stages verified"), m.verified, 3, `<span class="rpTrack">${trail}</span>`, "list-checks")}
  ${stat(t("已核实交接", "Verified handoffs"), m.handoffs, 2, t("跨平台认领 ", "Cross-platform claims ") + value(m.claims_across_platforms), "git-branch")}
  ${stat(t("已结束步骤的摘要", "Closed stages logged"), m.closed ? m.logged : null, m.closed, t("主动 ", "Explicit ") + value(m.explicit) + t(" · 自动 ", " · Auto ") + value(m.automatic), "notebook-pen")}
  ${stat(t("记账提醒", "Log reminders"), m.reminders, null, t("其中等待中 ", "Pending ") + value(m.pending_logs), "bell")}
  </div></section>`;
}
function stage(s, r) {
  const labels = r.labels;
  const relevant = checks.filter((k) => s.checks[k] === "missing");
  const events = ["grant_rev", "claim", "ack", "summary_rev", "end"].filter(
    (k) => s.events[k] != null,
  );
  const name = s.reported || s.planned || "—";
  const planned = s.reported ? t("自报", "Reported") : t("计划", "Planned");
  return `<details class="rpStage rp-${s.state}" ${relevant.length ? "open" : ""}><summary>
 <span class="rpStep">0${s.step}</span>
 <div class="rpGrow"><div class="rpLine"><strong>${esc(s.role)}</strong><span class="rpState">${esc(labels[s.state])}</span></div>
 <div class="rpMeta">${planned} · ${esc(name)}${s.reported !== s.planned && s.reported ? " / " + t("计划 ", "Planned ") + esc(s.planned) : ""} · ${esc(labels[s.summary])}</div>
 ${relevant.length ? `<div class="rpMissing">${t("未通过", "Not verified")} · ${relevant.map((k) => esc(labels[k])).join(" / ")}</div>` : ""}</div>
 ${ic("chevron-down", 17)}</summary>
 <div class="rpMore">${events.length ? `<div class="rpEvents">${events.map((k) => `<span>${esc(labels[k === "ack" ? "ack_event" : k])} r${s.events[k]}</span>`).join(ic("chevron-right", 12))}</div>` : ""}
 <div class="rpGrid">${checks.map((k) => flag(s.checks[k], labels[k] + " · " + labels[s.checks[k]])).join("")}</div>
 </div></details>`;
}
function pageContent(payload, notice) {
  const r = payload.report,
    l = r.labels;
  return `<div id="rp" data-phase="${r.phase}" data-source="${r.source}">
 <div class="rpRow"><div><h1>${esc(r.title)}</h1><p>${ic("lock-keyhole", 14)}${t("已脱敏 · 仅在本机生成", "Redacted · Generated locally")}</p></div>
 <div class="rpButtons">${button("back", t("返回向导", "Relay lab"), "arrow-left", "quiet")}${button("copy", t("复制报告", "Copy"), "copy", "outline")}${button("md", t("下载 Markdown", "Download Markdown"), "download", "primary")}${button("json", "JSON", "download", "outline")}</div></div>
 <div class="rpNotice" role="status">${esc(notice)}</div>
 ${summary(r)}
 <div class="rpCols">
 <section class="rpCard"><div class="rpRow"><h2>${ic("route", 19)}${t("执行过程", "Execution history")}</h2><small>${t("展开查看每一步的证据", "Expand for evidence")}</small></div>
 ${r.stages.map((s) => stage(s, r)).join("")}
 <p class="rpHint">${esc(r.scope)}</p></section>
 <div class="rpRail">
 <section class="rpCard"><h2>${ic("folder-open", 19)}${t("当前工作区", "Current workspace")}</h2>
 <div class="rpGrid">${workspace.map((k) => flag(r.workspace[k], l[k] + " · " + l[r.workspace[k]])).join("")}</div></section>
 <section class="rpCard"><h2>${ic("shield-check", 19)}${t("分享范围", "What’s shared")}</h2><p class="rpHint">${esc(r.privacy)}</p>
 <div class="rpButtons">${button("preview-md", t("预览 Markdown", "Preview Markdown"), "eye", "soft")}${button("preview-json", t("预览 JSON", "Preview JSON"), "code-xml", "quiet")}</div></section></div></div>
 </div>`;
}

export async function mountReport(host, custom = null) {
  if (!$("#rpStyle"))
    document.head.insertAdjacentHTML(
      "beforeend",
      '<link rel="stylesheet" id="rpStyle" href="/relay-report.css">',
    );
  const hash = location.hash,
    local = Boolean(custom) || hash === "#/relay/report",
    id = history.state?.relayCase;
  const live = () =>
    host.isConnected &&
    page === (custom ? "receipts" : "relay") &&
    location.hash === hash;
  const lang = en ? "en" : "zh";
  const read = custom
    ? custom.read
    : () =>
        api(
          "relay-report",
          local
            ? { id, lang }
            : { example: hash === "#/relay/gap" ? "gap" : "complete", lang },
        );
  let payload,
    locked = false;
  const navigate = (dest) => {
    history.pushState(id ? { relayCase: id } : null, "", dest);
    window.scrollTo(0, 0);
    return refresh();
  };
  const draw = (notice = "") => {
    if (live()) host.innerHTML = (custom?.draw || pageContent)(payload, notice);
  };
  function manual(text, json) {
    popup(
      json ? "JSON" : "Markdown",
      `<textarea id="rpRaw" dir="ltr" aria-label="${t("报告内容", "Report text")}" readonly rows="16">${esc(text)}</textarea>`,
      true,
    );
    $("#rpRaw").select();
  }
  host.onclick = async (e) => {
    const key = e.target.closest("[data-rp]")?.dataset.rp;
    if (!key || locked || !live()) return;
    if (key === "back") return custom ? custom.back() : navigate("#/relay");
    if (key === "sample" || key === "gap") return navigate("#/relay/" + key);
    if (!payload) return;
    locked = true;
    host.setAttribute("aria-busy", "true");
    try {
      if (custom && key === "details")
        return await custom.details(payload, live);
      if (local) {
        const fresh = await read();
        if (!live()) return;
        if (
          key === "refresh" ||
          JSON.stringify(fresh) !== JSON.stringify(payload)
        ) {
          payload = fresh;
          draw(
            key === "refresh"
              ? t("已重新核对本机记录。", "Checked the latest records.")
              : t(
                  "记录已变化，已更新预览。请复核后再次操作，本次未导出。",
                  "Records changed. Review the updated report before exporting again. Nothing was exported.",
                ),
          );
          return;
        }
      }
      const json = key.endsWith("json");
      const text = json
        ? JSON.stringify(payload.report, null, 2)
        : payload.markdown;
      if (key.startsWith("preview-")) return manual(text, json);
      if (key === "copy") {
        try {
          await navigator.clipboard.writeText(text);
          notify(t("已复制脱敏报告", "Redacted report copied"));
        } catch {
          if (live()) manual(text, false);
        }
        return;
      }
      if (key !== "md" && key !== "json") return;
      const url = URL.createObjectURL(
        new Blob([text], {
          type: json
            ? "application/json;charset=utf-8"
            : "text/markdown;charset=utf-8",
        }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = `dev-panorama-${custom ? "task" : local ? "relay" : "example-" + payload.report.example}-${lang}.${key}`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch (e) {
      if (live()) notify(msg(e));
    } finally {
      locked = false;
      host.removeAttribute("aria-busy");
    }
  };
  host.textContent = t("正在核对报告…", "Checking evidence…");
  try {
    if (!custom && local && !id) throw Error("NOT_FOUND");
    payload = await read();
    draw();
  } catch (e) {
    if (!live()) return;
    if (custom) {
      host.textContent = msg(e);
      return;
    }
    host.innerHTML = `<div class="stack"><h2>${t("无法读取报告，请在向导中选择案例", "Choose a case in the relay lab")}</h2><div>${button("back", t("返回向导", "Relay lab"), "arrow-left")}</div></div>`;
  }
}
