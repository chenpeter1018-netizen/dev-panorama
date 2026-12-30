// Private, explicit local imports. No rendering of executable or embedded document content.
const label = (type) =>
  ({
    image: t("图片", "Image"),
    text: t("可检索", "Text"),
    name: t("仅文件名", "Filename only"),
    excerpt: t("节选", "Excerpt"),
  })[type];
const size = (n) =>
  n < 1024
    ? n + " B"
    : n < 1048576
      ? Math.ceil(n / 1024) + " KB"
      : (n / 1048576).toFixed(1) + " MB";
const asBase64 = (file) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(Error("BAD_FILE"));
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.readAsDataURL(file);
  });
function options(list, selected) {
  const known = list.some(([id]) => id === selected);
  if (!known && selected) list.unshift([selected, selected]);
  return [["", t("未关联", "Unlinked")], ...list]
    .map(
      ([k, v]) =>
        `<option value="${esc(k)}" ${k === selected ? "selected" : ""}>${esc(v)}</option>`,
    )
    .join("");
}
const icon = (item) =>
  ic(item.coverage === "image" ? "image" : "file-text", 18);
function problem(e) {
  return (
    {
      BAD_FILE: t("格式有误或超过 5 MB", "Invalid or larger than 5 MB"),
      UNSUPPORTED_FILE: t("格式暂不支持", "Unsupported format"),
      DOCUMENT_EXISTS: t("同名文件内容不同", "Different file with this name"),
      LIBRARY_FULL: t("本项目存储已满", "Project library full"),
      MAP_REQUIRED: t("先刷新源码地图", "Refresh the source map first"),
    }[e.message] || msg(e)
  );
}
export async function mount(host, project, focus) {
  const view = (id) => host.querySelector("#kb" + id);
  const live = () => host.isConnected && pid === project;
  const request = (action, extra = {}) =>
    api("library", { project, action, ...extra });
  let seq = 0,
    reading = 0,
    url,
    current;
  host.innerHTML =
    heading(
      t("项目知识库", "Project library"),
      t(
        "按文件名和正文检索，关联任务、源码和资源。",
        "Search files and text. Connect documents to tasks, code and resources.",
      ),
      actions(
        btn("go:graph", t("知识图谱", "Knowledge graph"), "orbit", "soft"),
      ),
    ) +
    `<div class="card stack tight kbPanel"><div class="group wrap">
 <input id="kbQuery" maxlength="160" placeholder="${t("搜索当前项目的资料", "Search this project")}" aria-label="${t("搜索资料", "Search documents")}">
 <button id="kbImport" class="primary">${ic("paperclip", 16)}${t("添加文件", "Add files")}</button>
 <button id="kbFolder" class="soft">${ic("folder-plus", 16)}${t("添加文件夹", "Add folder")}</button>
 <input type="file" id="kbFiles" hidden multiple accept=".md,.txt,.csv,.tsv,.xlsx,.png,.jpeg,.jpg,.webp,.pdf"><input type="file" id="kbTree" hidden multiple webkitdirectory></div>
 <small>${t("仅导入可信资料的本机副本。请勿导入密钥或整个代码仓库。每份最多 5 MB。", "Import trusted local copies only. Exclude secrets and repositories. 5 MB per file.")} · MD / TXT / CSV / TSV / XLSX / PDF / PNG / JPEG / WebP</small>
 <div id="kbInfo" role="status"></div></div>
 <div class="kbGrid"><section class="card"><div class="row cap"><h2>${ic("folder-open")}${t("资料", "Documents")}</h2><small id="kbCount"></small></div><div id="kbRows"></div></section>
 <section class="card stack" id="kbReader"></section></div>`;
  const releaseUrl = () => {
    if (url) {
      URL.revokeObjectURL(url);
      url = null;
    }
  };
  const watch = new MutationObserver(() => {
    if (!live()) {
      releaseUrl();
      watch.disconnect();
    }
  });
  watch.observe($("main"), { childList: true });
  const info = (text) => {
    if (live()) view("Info").textContent = text;
  };
  async function display(id) {
    const turn = ++reading;
    releaseUrl();
    current = id;
    for (const row of host.querySelectorAll("[data-doc]"))
      row.setAttribute("aria-pressed", String(row.dataset.doc === id));
    const box = view("Reader");
    if (!id) {
      box.innerHTML = empty(
        t(
          "添加立项方案、界面图或开发说明，在这里查看和关联。",
          "Add plans, screenshots or guides to preview and link them here.",
        ),
      );
      return;
    }
    box.textContent = t("正在读取…", "Reading…");
    try {
      const d = await request("read", { id });
      if (!live() || turn !== reading) return;
      const mime =
        {
          png: "image/png",
          jpg: "image/jpeg",
          jpeg: "image/jpeg",
          webp: "image/webp",
        }[d.format] || "application/octet-stream";
      const blob = new Blob(
        [Uint8Array.from(atob(d.content), (ch) => ch.charCodeAt(0))],
        { type: mime },
      );
      url = URL.createObjectURL(blob);
      box.innerHTML = `<div><div class="row wrap"><b>${esc(d.path)}</b><span>${tag(label(d.coverage), "teal")}</span></div><small>${esc(d.format.toUpperCase())} · ${size(d.bytes)} · ${stamp(d.created)}</small></div>
    <div class="group wrap"><button class="soft" id="kbGraph">${ic("orbit", 16)}${t("查看关系", "Explore links")}</button>
    <a class="kbDownload" href="${url}" download="${esc(d.path.split("/").pop())}">${ic("download", 16)}${t("下载副本", "Download copy")}</a>
    <button class="quiet" id="kbRemove">${ic("trash-2", 16)}${t("删除副本", "Delete copy")}</button></div>
    <div id="kbBody">${d.coverage === "image" ? `<img alt="${esc(d.path)}" src="${url}">` : d.plain ? `<pre>${esc(d.plain)}</pre>` : mut(t("没有可提取的文字，可按文件名检索。", "No text extracted. Search by filename."))}</div>
    <div class="row wrap"><h2>${ic("link")}${t("关联项目", "Project links")}</h2><small id="kbSaved"></small></div>
    <div class="guideRow"><label>${t("任务", "Task")}<select id="kbTask">${options(
      state.tasks.map((q) => [q.id, q.id + " · " + q.title]),
      d.task,
    )}</select></label>
    <label>${t("资源", "Resource")}<select id="kbResource">${options(
      state.resources.map((r) => [r.id, r.name]),
      d.resource,
    )}</select></label></div>
    <label>${t("源码文件", "Source file")}<select id="kbSource" disabled>${options([], d.source)}</select></label>
    <div class="row wrap"><small id="kbHint"></small><button id="kbSave" class="primary" disabled>${t("保存关联", "Save links")}</button></div>`;
      view("Graph").onclick = () => followRelation("graph", "doc:" + id);
      view("Remove").onclick = async () => {
        if (
          !confirm(
            t(
              "确定删除知识库副本及关联？原始文件会保留。",
              "Delete this library copy and its links? The original file stays in place.",
            ),
          )
        )
          return;
        try {
          await request("remove", { id, version: d.version });
          if (live()) await reload();
        } catch (e) {
          info(problem(e));
        }
      };
      let map;
      try {
        map = await api("map", { project, action: "read" });
      } catch {}
      if (!live() || turn !== reading) return;
      if (map?.status === "ready")
        view("Source").innerHTML = options(
          Object.keys(map.files)
            .sort()
            .map((k) => [k, k]),
          d.source,
        );
      else
        view("Hint").textContent = t(
          "请先更新源码地图以关联文件。",
          "Refresh the source map to link a file.",
        );
      view("Source").disabled = map?.status !== "ready" && !d.source;
      view("Save").disabled = false;
      view("Save").onclick = async (e) => {
        const b = e.currentTarget;
        b.disabled = true;
        try {
          await request("link", {
            id,
            version: d.version,
            task: view("Task").value,
            resource: view("Resource").value,
            source: view("Source").value,
          });
          if (live() && turn === reading) {
            await reload(id);
            if (live() && current === id)
              view("Saved").textContent = t("已保存", "Saved");
          }
        } catch (e) {
          info(problem(e));
          b.disabled = false;
        }
      };
    } catch (e) {
      if (live() && turn === reading) box.textContent = problem(e);
    }
  }
  async function reload(prefer) {
    const n = ++seq;
    try {
      const { items } = await request("list", { query: view("Query").value });
      if (n !== seq || !live()) return;
      view("Count").textContent = items.length;
      view("Rows").innerHTML =
        items
          .map(
            (d) =>
              `<button class="kbDoc" data-doc="${d.id}">${icon(d)}<span>${esc(d.path)}<small>${label(d.coverage)} · ${size(d.bytes)} ${esc(d.task || "")}</small>${d.excerpt ? `<small>…${esc(d.excerpt)}…</small>` : ""}</span></button>`,
          )
          .join("") || empty(t("没有找到资料。", "No matching documents."));
      await display(items.find((d) => d.id === prefer)?.id || items[0]?.id);
    } catch (e) {
      info(problem(e));
    }
  }
  async function upload(e) {
    const files = Array.from(e.target.files);
    e.target.value = "";
    if (!files.length) return;
    if (files.length > 1000) {
      info(
        t(
          "每批最多 1000 份，请选择更小的文件夹。",
          "Select up to 1,000 files at a time.",
        ),
      );
      return;
    }
    view("Folder").disabled = view("Import").disabled = true;
    let added = 0,
      same = 0,
      skipped = 0,
      last;
    const reasons = new Set();
    for (const file of files) {
      if (!live()) return;
      info(
        t("正在导入 ", "Importing ") +
          (added + same + skipped + 1) +
          " / " +
          files.length,
      );
      try {
        const path = file.webkitRelativePath || file.name;
        if (!file.size || file.size > 5 * 1024 * 1024) throw Error("BAD_FILE");
        if (!/\.(md|txt|csv|tsv|xlsx|png|jpe?g|webp|pdf)$/i.test(path))
          throw Error("UNSUPPORTED_FILE");
        if (path.split("/").some((part) => part.startsWith(".")))
          throw Error("INVALID_SCOPE");
        const content = await asBase64(file);
        if (!live()) return;
        const res = await request("import", { path, content });
        last = res.id;
        if (res.replayed) same++;
        else added++;
      } catch (e) {
        skipped++;
        reasons.add(problem(e));
      }
    }
    if (!live()) return;
    view("Folder").disabled = view("Import").disabled = false;
    info(
      t(
        `新增 ${added} · 已存在 ${same} · 跳过 ${skipped}`,
        `Added ${added} · Existing ${same} · Skipped ${skipped}`,
      ) +
        " " +
        [...reasons].join(" / "),
    );
    view("Query").value = "";
    await reload(last);
  }
  view("Rows").onclick = (e) => {
    const b = e.target.closest("[data-doc]");
    if (b) display(b.dataset.doc);
  };
  view("Import").onclick = () => view("Files").click();
  view("Folder").onclick = () => view("Tree").click();
  view("Files").onchange = view("Tree").onchange = upload;
  let timer;
  view("Query").oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (live()) reload();
    }, 180);
  };
  await reload(focus);
}
