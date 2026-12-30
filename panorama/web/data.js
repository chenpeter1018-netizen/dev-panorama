// The operating system chooses files and folders. The browser holds a short-lived ticket.
const strings = {
  ready: ["与本机版本一致", "Current"],
  compatible: ["旧版入口，可兼容", "Compatible legacy launcher"],
  present: ["目标匹配", "Matches"],
  missing: ["未找到", "Missing"],
  different: ["指向其他安装或已修改", "Different app or modified"],
  "not-enabled": ["尚未启用", "Not enabled"],
  "windows-only": ["仅 Windows", "Windows only"],
  "name-conflict": ["同名快捷方式指向其他位置", "Shortcut points elsewhere"],
  failed: ["无法检查", "Could not inspect"],
  unknown: ["无法核对", "Unknown"],
  detached: ["未绑定", "Unlinked"],
  BACKUP_INVALID: [
    "备份损坏或格式不支持，未恢复。",
    "Damaged or unsupported backup. Nothing restored.",
  ],
  BACKUP_REVIEW: ["请先重新预览备份。", "Preview the backup again."],
  BACKUP_DESTINATION: [
    "请选择可写的普通目录。",
    "Choose a writable local folder.",
  ],
  BACKUP_EMPTY: ["没有可恢复的记录。", "No records to restore."],
  BACKUP_LIMIT: [
    "备份超过本机容量限制。",
    "Backup exceeds the supported size.",
  ],
  SELECTION_EXPIRED: [
    "选择已过期。请重新打开文件或旧目录。",
    "Selection expired. Reopen the file or older folder.",
  ],
  BACKUP_CHANGED: [
    "预览后内容发生变化。请重新选择并核对。",
    "Data changed after preview. Select it again and review.",
  ],
  SAME_HOME: [
    "这是当前数据目录。请选择其他版本的目录。",
    "This is the current data folder. Choose an older installation.",
  ],
  OLD_HOME_MISSING: [
    "未识别到唯一的旧数据库。请选择旧应用、.panorama 或 local 目录。",
    "Could not locate a single database. Select the old app, .panorama or local folder.",
  ],
  ID_TAKEN: [
    "此标识已有项目或本机数据，请换一个。",
    "That ID already has local data. Choose another.",
  ],
  INVALID_ID: [
    "标识请使用小写字母、数字和短横线。",
    "Use lowercase letters, numbers and hyphens for the ID.",
  ],
  PICKER_UNAVAILABLE: [
    "系统选择器不可用。请使用本机 storage 命令，详见 D28.md。",
    "No system picker. See D28.md for the storage commands.",
  ],
  CANCELLED: ["已取消选择。", "Selection cancelled."],
};
const textFor = (key) => (strings[key] ? h(strings[key]) : esc(key));
const act = (key, label, icon, cls = "soft") =>
  `<button type="button" class="${cls}" data-dc="${key}">${ic(icon, 16)}${label}</button>`;
const option = (key, title) =>
  `<option value="${esc(key)}">${esc(title)}</option>`;
const pathRow = (label, path) =>
  `<div class="dcPath"><small>${label}</small><code>${esc(path)}</code></div>`;
const stats = (c) =>
  `<div class="dcStats">${[
    ["tasks", "任务", "Tasks"],
    ["ideas", "想法", "Ideas"],
    ["events", "操作记录", "Events"],
    ["local_records", "成本与模块版本", "Costs & module revisions"],
    ["knowledge", "知识库文件", "Documents"],
    ["milestones", "版本", "Versions"],
    ["planner_drafts", "策划草稿", "Drafts"],
  ]
    .filter(([key]) => key in c)
    .map(([key, zh, en]) => `<div><strong>${c[key]}</strong>${t(zh, en)}</div>`)
    .join("")}</div>`;
const tagFor = (key) =>
  `<span class="dcTag ${["ready", "present", "compatible"].includes(key) ? "dcGood" : ""}">${textFor(key)}</span>`;
const warning = () =>
  `<p class="dcWarn">${ic("lock-keyhole", 16)}${t("备份未加密，含项目笔记和知识库原件。请单独保存，不要提交到 Git。", "Backups are unencrypted and include notes and original documents. Keep them private and outside Git.")}</p>`;
function sourceCard(data) {
  const q = data.current;
  if (!q)
    return `<div class="dcCard"><h2>${ic("database")}${t("本机工作台", "Local workspace")}</h2><p>${t("第一次使用或换了安装目录？请选择已有备份或旧版目录。", "New installation? Choose a backup or your previous app folder.")}</p>${pathRow(t("数据目录", "Data folder"), data.home)}</div>`;
  return `<section class="dcMain">
    <div class="dcRow"><div class="dcIdent">${ic("database", 20)} ${esc(q.id)} · r${q.rev}</div>${q.restored ? `<span class="dcTag">${t("恢复副本", "Restored copy")}</span>` : ""}</div>
    <h2>${esc(q.name)}</h2>
    ${stats(q.counts)}
    <p>${t("包含上述记录、方案、项目草稿、检查点和资源导航。源码、Git、外部文件和会话密钥需单独管理。", "Includes these records, plans, project drafts, checkpoints and resource links. Keep source, Git, external files and credentials separately.")}</p>
    <div class="dcRow">${act("backup", t("备份当前项目", "Back up project"), "download", "primary")}<small>.dpbackup</small></div>
  </section>`;
}
function diagnose(data) {
  const q = data.current;
  if (!q) return "";
  return `<section class="dcCard">
    <div class="dcRow"><h2>${ic("hard-drive")}${t("本机入口检查", "Local connections")}</h2><small>${t("只读", "Read only")}</small></div>
    <details><summary>${t("查看本机路径", "Show local paths")}</summary>${pathRow(t("数据目录", "Data folder"), data.home)}
    ${q.folder ? pathRow(t("项目目录", "Source folder"), q.folder) : ""}</details>
    <div class="dcCheck"><span>${t("项目命令入口", "Project launcher")}</span>${tagFor(q.entry)}</div>
    <div class="dcCheck"><span>${t("桌面快捷方式", "Desktop shortcut")}</span>${tagFor(q.shortcut)}</div>
    <p>${q.entry === "ready" ? t("切换安装目录后，请同时核对客户端的 MCP 配置。", "After changing installations, also check client MCP settings.") : t("请核对源码目录和旧入口，保留原文件。启用可信的新目录后再登记新会话。", "Verify the source folder and keep old launchers. Enable a trusted new folder before registering fresh sessions.")}</p>
    ${!q.folder ? enableButton(true) : ""}
    <div class="dcButtons">${btn("go:connect", t("工具接入", "Integrations"), "cable", "quiet")}${btn("go:team", t("团队与交接", "Team & handoffs"), "bot", "quiet")}</div>
    </section>`;
}
function importCard() {
  return `<section class="dcCard"><h2>${ic("history")}${t("恢复与迁移", "Restore and migrate")}</h2>
    <p>${t("先查看内容，确认后创建独立副本。已有项目保持不变。请只选择自己信任的数据。", "Preview first, then create a separate copy. Existing projects stay untouched. Only open trusted data.")}</p>
    ${act("open", t("打开备份文件", "Open backup file"), "archive")}
    ${act("older", t("从旧版目录迁移", "Import from an older app"), "folder-open", "outline")}
    <small>${t("可选旧应用文件夹、.panorama 或 local。", "Choose an old app folder, .panorama or local.")}</small>
    </section>`;
}
function previewCard(item, data) {
  const p = item.project;
  const name = p ? esc(p.name) : t("未立项草稿", "Unassigned drafts");
  let id = p?.id;
  if (id) {
    const taken = new Set(data.projects.map((x) => x.id));
    let n = 1;
    while (taken.has(id)) {
      const suffix = n === 1 ? "-copy" : "-copy-" + n;
      id = p.id.slice(0, 48 - suffix.length) + suffix;
      n++;
    }
  }
  return `<section class="dcCard dcPreview">
    <div class="dcRow"><h2>${ic("shield-check")}${t("核对恢复内容", "Review before restoring")}</h2>${act("cancel", t("取消", "Cancel"), "arrow-left", "quiet")}</div>
    <h3>${name}</h3>${p ? `<small>${esc(p.id)} · r${item.rev}</small>` : ""}
    ${p ? stats(item.counts) : `<b>${item.counts.planner_drafts} ${t("份草稿", "drafts")}</b>`}
    <small>${t("完整性校验", "Integrity check")} · SHA-256 · ${esc(item.fingerprint.slice(0, 16))}…</small>
    ${
      p
        ? `<label>${t("副本标识", "New project ID")}<input id="dcTarget" maxlength="48" value="${esc(id)}" autocomplete="off" spellcheck="false"></label>
    <p>${t("副本不绑定原目录，保留执行历史。旧会话无法操作副本。", "The copy keeps its history without linking to the old folder. Prior sessions cannot act on it.")}</p>
    <div class="dcWarn">${t("将暂停执行", "Runs to pause")} ${item.counts.running} · ${t("将撤销授权", "Grants to clear")} ${item.counts.grants}</div>`
        : `<p>${t("每份草稿都以新编号添加到当前工作台，原草稿保留。", "Each draft receives a new ID. Existing drafts stay in place.")}</p>`
    }
    <label class="dcConsent"><input id="dcAgree" type="checkbox">${t("我信任这个来源，确认添加副本。", "I trust this source and want to add a copy.")}</label>
    <button type="button" class="primary" data-dc="restore" disabled>${t("确认恢复副本", "Restore a copy")}</button>
    </section>`;
}
function selector(old) {
  return `<section class="dcCard dcPreview"><div class="dcRow"><h2>${t("已识别旧版目录", "Previous data found")} ${esc(old.version || "")}</h2>${act("cancel", t("取消", "Cancel"), "arrow-left", "quiet")}</div>
 ${pathRow(t("来源", "Source"), old.home)}
 <label>${t("每次迁移一项", "Import one at a time")}<select id="dcSource">${old.projects.map((p) => option(p.id, p.name + " · " + p.id)).join("")}${old.drafts ? option("", t("未立项草稿", "Unassigned drafts") + " · " + old.drafts) : ""}</select></label>
 ${old.projects.length || old.drafts ? act("select", t("预览所选内容", "Preview selection"), "scan-eye") : t("没有可迁移的项目或草稿。", "No projects or drafts to import.")}</section>`;
}

const releasesUrl = "https://github.com/chenpeter1018-netizen/dev-panorama/releases";
const updateErrors = {
  UPDATE_NETWORK: ["暂时连不上 GitHub，请检查网络后重试。", "Cannot reach GitHub. Check your connection and retry."],
  UPDATE_LIMIT: ["GitHub 暂时限制了请求，请稍后重试。", "GitHub is limiting requests. Try again later."],
  UPDATE_SOURCE: ["发布来源异常，已停止更新。", "Unexpected release source. Update stopped."],
  UPDATE_PACKAGE: ["程序包不完整或版本不符，已停止安装。", "The package is incomplete or has the wrong version."],
  UPDATE_FOLDER: ["安装目录含额外文件或程序已修改。请先备份并检查目录，再重新下载。", "The installation contains extra or changed files. Back up and check the folder first."],
  UPDATE_DISK: ["无法保存更新，请检查安装目录的写入权限和剩余空间。", "Check available space and write access to the installation folder."],
  UPDATE_DIGEST: ["缺少 SHA-256 或校验失败，已停止更新。", "Missing or mismatched SHA-256. Update stopped."],
  UPDATE_SIZE: ["安装包大小异常，已停止更新。", "Unexpected package size. Update stopped."],
  UPDATE_EXPIRED: ["版本信息已过期，请重新检查。", "Update information expired. Check again."],
  UPDATE_BUSY: ["更新正在进行，请稍后查看。", "An update is in progress."],
  UPDATE_DESKTOP: ["请在 Windows 桌面版中安装更新。", "Install updates from the Windows app."],
  BAD_COMMAND: ["当前服务还不支持在线更新，请先安装带更新入口的版本。", "This server needs a build with update support."],
};
function updateCard(item) {
  const label = desktopEdition ? "Windows x64" : t("源码版","Source");
  const { state, tag, size, received } = item;
  const check = act("check",t("检查更新","Check for updates"),"refresh-cw","primary");
  const mb = n => (n / 1048576).toFixed(1) + " MB";
  const link = tag ? releasesUrl + "/tag/" + encodeURIComponent(tag) : releasesUrl;
  let controls = check, detail = "";
  const texts = {
    idle: t("点击检查后才会连接 GitHub。不会发送项目内容。","Checks contact GitHub only on request. Project contents stay local."),
    checking: t("正在查询 GitHub Releases…","Checking GitHub Releases…"),
    empty: t("GitHub 还没有发布可识别的桌面版。","No compatible desktop release has been published on GitHub yet."),
    current: t("当前版本已是最新。","You are up to date."),
    missing: t("该版本还没有 Windows x64 包，请稍后再试。","No Windows x64 package for this build yet. Try again later."),
    installing: t("正在重启。完成后会打开新版页面。若未打开，请检查托盘提示。","Restarting. The updated console will open when ready. If it does not, check the tray."),
  };
  let message = texts[state] || "";
  if (state === "checking" || state === "installing") controls = "";
  if (state === "available") {
    message = [item.preview ? t("预览版","Preview") : t("新版","New release"),mb(size)].join(" · ");
    if (item.ticket) controls = act("download",t("下载并校验","Download & verify"),"download","primary");
    else message += t(" · 源码版请从发行页单独下载，保留工作区修改。"," · Use the release page for source builds. Preserve your changes.");
    if (item.notes) detail = `<details><summary>${t("更新内容","Release notes")}</summary><p class="dcNotes">${esc(item.notes)}</p></details>`;
  }
  if (state === "downloading") {
    message = received === size ? t("正在校验程序包…","Verifying package…") : t("正在下载","Downloading") + " · " + mb(received) + " / " + mb(size);
    detail = `<progress value="${received}" max="${size}"></progress>`;
    controls = "";
  }
  if (state === "ready") {
    message = t("SHA-256 与文件清单已通过校验。请保存所有标签页的草稿，结束任务并关闭使用此程序的 AI 客户端。安装时将保留原路径和旧版副本。","Verified SHA-256 and package files. Save all tabs, finish tasks and close connected AI clients. The app path stays the same and a previous copy is kept.");
    controls = act("cancel",t("取消更新","Discard update"),"x","quiet") + act("install",t("重启并安装","Restart & install"),"download","primary");
  }
  if (item.error) message = loc(updateErrors[item.error] || [msg(Error(item.error)),msg(Error(item.error))]);
  return `<div class="dcRow"><h2>${ic("github")} ${t("软件更新","Software updates")}</h2>
    <a href="${link}" target="_blank" rel="noopener noreferrer">GitHub Releases ${ic("external-link",14)}</a></div>
    <div class="dcRow"><b>${label} · ${esc(appBuild || release)}${tag && state!=="current" ? " → "+esc(tag) : ""}</b><div class="dcButtons">${controls}</div></div>
    <p role="status">${esc(message)}</p>${detail}`;
}


export async function mount(host, project) {
  if (!$("#dcCss"))
    document.head.insertAdjacentHTML(
      "beforeend",
      '<link rel="stylesheet" href="/data.css" id="dcCss">',
    );
  const live = () => host.isConnected && page === "data" && pid === project;
  const call = (action, args = {}) => api("data", { action, ...args });
  let update = {state:"idle"}, timer;
  let data,
    old,
    preview,
    result,
    pending = false;
  const find = (s) => host.querySelector(s);
  const draw = (message = "") => {
    if (!live()) return;
    host.innerHTML = `<div id="dc"><div class="dcRow"><div><h1>${t("数据与升级", "Data & upgrades")}</h1>
  <p>${t("在本机备份项目、迁移旧版数据，核对入口是否可用。", "Back up projects, move local data and check your launchers.")}</p></div>
  ${project ? act("refresh", t("重新检查", "Check again"), "refresh-cw", "quiet") : btn("exitTour", t("返回开始页", "Back to start"), "arrow-left", "quiet")}</div>
  ${release === "D28" ? `<section class="dcCard" id="dcUpdate">${updateCard(update)}</section>` : ""}
  <div class="dcNotice" role="status">${message}</div>
  ${
    result
      ? `<section class="dcSuccess"><b>${result.file ? t("已备份并复核文件", "Backup saved and verified") : t("副本已恢复", "Copy restored")}</b>
  ${result.file ? pathRow(t("备份位置", "Saved to"), result.file) : result.project ? `<div class="dcRow"><span>${esc(result.project)} · r${result.rev}</span>${btn("switch:" + result.project, t("打开副本", "Open copy"), "arrow-right", "primary")}</div>` : `<p>${t("已添加草稿", "Drafts added")} · ${result.drafts}</p>`}</section>`
      : ""
  }
  <div class="dcGrid"><div class="dcRail">${sourceCard(data)}${warning()}${diagnose(data)}</div><div class="dcRail">
  ${preview ? previewCard(preview, data) : old ? selector(old) : importCard()}
  <section class="dcCard"><div class="dcRow"><h2>${ic("lightbulb")}${t("未立项草稿", "Unassigned drafts")}</h2><b>${data.drafts}</b></div>
  <p>${t("尚未关联项目的策划草稿单独备份。", "Drafts outside any project have a separate backup.")}</p>
  ${data.drafts ? act("drafts", t("备份未立项草稿", "Back up drafts"), "download", "outline") : ""}</section>
  </div></div></div>`;
    const agree = find("#dcAgree");
    if (agree)
      agree.onchange = () => {
        find('[data-dc="restore"]').disabled = !agree.checked;
      };
  };
  const read = () => call("status", { project });
  host.textContent = t("正在核对本机数据…", "Checking local data…");
  data = await read();
  if (!live()) return;
  draw();
  async function updateAction(action) {
    const panel = find("#dcUpdate");
    if (!panel || !live()) return;
    if (action === "install" && !confirm(t("确认已保存草稿并结束任务？安装将退出当前托盘程序。","Are drafts saved and tasks stopped? Installation will close the tray app."))) return;
    clearTimeout(timer);
    const args = {action};
    if (!["check","status"].includes(action)) args.ticket = update.ticket;
    if (action === "check") panel.innerHTML = updateCard({state:"checking"});
    panel.inert = true;
    try {
      update = await api("update",args);
    } catch (e) {
      update = action === "install" || action === "cancel" ? {...update,error:e.message} : {state:"failed",error:e.message};
    } finally {
      panel.inert = false;
    }
    if (!live()) return;
    panel.innerHTML = updateCard(update);
    if (["checking","downloading"].includes(update.state))
      timer = setTimeout(() => updateAction("status"), 650);
  }
  if (appBuild) await updateAction("status");
  host.onclick = async (e) => {
    const button = e.target.closest("[data-dc]");
    if (!button || pending || !live()) return;
    const key = button.dataset.dc;
    if (button.closest("#dcUpdate")) return updateAction(key);
    if (key === "restore" && !find("#dcAgree")?.checked) return;
    pending = true;
    find("#dc").inert = true;
    find(".dcNotice").textContent = t(
      "正在处理，请留意系统文件选择窗口…",
      "Working… Check for a system file dialog.",
    );
    result = null;
    let message = "";
    try {
      if (key === "open") {
        preview = await call("open");
      }
      if (key === "older") {
        old = await call("older");
      }
      if (key === "select") {
        preview = await call("select", {
          ticket: old.ticket,
          project: find("#dcSource").value || null,
        });
      }
      if (key === "restore") {
        const ticket = preview.ticket;
        const target = preview.project ? find("#dcTarget").value.trim() : null;
        preview = null;
        result = await call("restore", { ticket, target });
        old = null;
        data = await read();
        if (live()) projects = data.projects;
      }
      if (key === "cancel") {
        preview = null;
        old = null;
      }
      if (key === "refresh") {
        preview = null;
        old = null;
        data = await read();
      }
      if (key === "backup" || key === "drafts") {
        result = await call("backup", {
          project: key === "backup" ? project : null,
        });
      }
    } catch (err) {
      if (err.message === "SELECTION_EXPIRED") {
        old = null;
        preview = null;
      }
      message = err.message in strings ? textFor(err.message) : esc(msg(err));
    } finally {
      pending = false;
      draw(message);
      if (live()) {
        if (result || message)
          find(".dcNotice").scrollIntoView({ block: "center" });
        else find(".dcPreview")?.scrollIntoView({ block: "nearest" });
      }
    }
  };
}
