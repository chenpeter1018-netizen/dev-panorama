import {keeper} from "./keeper.js";
import {hosts, show} from "./guide.js";
import {reviewPrompt} from "./models.js";

function customerPreview(html) {
  // Display the same labels as the offline report. Do not mount HTML from a response.
  const doc = new DOMParser().parseFromString(html,"text/html");
  const value = sel => esc(doc.querySelector(sel)?.textContent);
  return `<section class="dpPreview"><small>THOTH CONSOLE</small><h2>${value("h1")}</h2>
    <p>${value("strong")} · ${esc(doc.querySelector("header").lastChild.textContent)}</p>
    <div>${Array.from(doc.querySelectorAll("main > div")).map(el =>
      `<span>${esc(el.firstChild.textContent)}<b>${esc(el.lastChild.textContent)}</b></span>`).join("")}</div>
    <small>${value("footer")}</small></section>`;
}

export async function mount(host, project) {
  const lang = en ? "en" : "zh";
  const alive = () => host.isConnected && project === pid && page === "progress" && location.hash === "#" + project + "/progress";
  const payload = {project, lang};
  const history = [];
  const data = await api("progress",{...payload, action:"view"});
  if (!alive()) return;
  const {tasks,counts:c,changes,latest,version,rev} = data.facts;
  const names = {
    running:t("进行中","In progress"),queued:t("排队中","Queued"),review:t("待验收","In review"),
    interrupted:t("待接手","On hold"),manual:t("手动完成","Manual"),accepted:t("已验收","Accepted")
  };
  const questions = [t("做到哪了，下一步做什么？","Where are we and what comes next?"),
    t("哪些文件变了？","Which files changed?"),t("有什么需要我确认？","What needs my review?")];
  const files = changes.status === "ok" ? `<p>${t("对比基准","Compared with")} · ${esc(changes.base || t("项目启用时","Initial setup"))} · ${changes.partial ? t("扫描不完整","Partial scan") : t("可索引文件","Indexable files")}</p>
    ${[["added",t("新增","Added")],["changed",t("修改","Changed")],["removed",t("移除","Removed")]].map(([k,label])=>{
      const group = changes.files[k];
      return `<details ${group.count && group.count < 6 ? "open" : ""}><summary>${label} · ${group.count}</summary>
      ${group.paths.map(path=>`<code>${esc(path)}</code>`).join("")}${group.paths.length < group.count ? t("仅显示前 40 项","First 40 only") : ""}</details>`;
    }).join("")}` : `<p>${t("没有可比较的快照。请检查已启用的目录，或在「版本演进」中记录一次版本。","No comparable snapshot. Check the folder or record a milestone in Versions.")}</p>`;
  host.innerHTML = `<div class="dpProgress stack">
    ${heading(t("对话项目","Project chat"),esc(state.project.name)+" · "+esc(version)+" r"+rev,
      actions(tag(t("只读问答","Read only"),"teal"),btn("reload",t("更新快照","Refresh snapshot"),"refresh-cw","soft")))}
    <div class="card dpSteward"><label>${t("项目管家 · 当前只读范围","Project steward · scope")}
      <select id="dpScope">${projects.map(p=>`<option value="${esc(p.id)}" ${p.id===project?"selected":""}>${esc(p.name)}</option>`).join("")}</select></label>
      <label>${t("下一棒","Next tool")}<select id="dpTarget">${hosts.map(name=>`<option ${name==="OpenCode"?"selected":""}>${name}</option>`).join("")}</select></label>
      <button id="dpTakeover" class="soft">${t("生成接手提示词","Prepare takeover prompt")}</button>
    </div>
    <div class="dpProgressGrid"><div class="stack">
      <section class="card stack"><h2>${ic("bot")}${t("项目进行到哪里了？","How is the project going?")}</h2>
        <p>${latest ? `<b>${esc(latest.platform || t("项目记录","Project log"))} · r${latest.rev}</b><br>${esc(latest.note)}` : t("还没有开发小结。先看下方的任务状态。","No work summary yet. Check the tasks below.")}</p>
        <div id="dpThread" role="log"></div>
        <div class="group wrap">${questions.map((q,i)=>`<button type="button" class="quiet" data-ask="${i}">${q}</button>`).join("")}</div>
        <textarea rows="2" maxlength="400" id="dpQuestion" aria-label="${t("项目对话","Project chat")}" placeholder="${t("问问项目进度，或说「帮我记下模型充值 100 元」","Ask about progress, or say “Log a USD 20 model top-up”")}"></textarea>
        <div class="row wrap"><div class="group wrap">
        <button type="button" id="dpMic" class="quiet">${t("语音输入","Dictate")}</button>
        <button type="button" id="dpSpeak" class="quiet">${t("朗读 / 停止","Brief / stop")}</button></div>
        <div class="group wrap"><button type="button" id="dpNote" class="soft">${t("帮我记","Draft records")}</button>
        <button type="button" id="dpAsk" class="primary">${t("问进度","Ask AI")}</button></div></div>
        <small id="dpVoiceStatus" role="status"></small><div id="dpPending"></div>
        <small>${t("问进度只读。帮我记可整理想法、任务、网址和费用，逐条确认后保存，不启动开发。","Questions are read-only. Draft ideas, tasks, resources and expenses. Confirm each entry. No AI work starts.")}</small>
        <small>${t("对话仅保留在当前页面。追问会带上最近两轮摘要，发送前可查看。","Chat stays on this page. Review excerpts from up to two prior turns before sending.")}</small>
      </section>
      ${card("list-checks",t("任务与最近执行平台","Tasks & last platform")+" · "+c.total,
        tasks.map(item=>`<p><b>${item.id}</b>　${esc(item.title)} <small>${names[item.status]} · ${esc(item.platform || "—")}</small></p>`).join("") +
        (tasks.length < c.total ? t("优先显示进行中的 20 项","Showing up to 20, active first"):""),btn("go:tasks",t("全部","All"),"","link"))}
      ${card("git-branch",t("文件变化","File changes"),files + `<small>${t("只列相对路径。文件差异不能证明由哪个 Agent 修改。","Relative paths only. Changes alone cannot identify the author.")}</small>`, btn("go:versions",t("版本演进","Versions"),"","link"))}
    </div><section class="card stack"><h2>${ic("book-open")}${t("客户报告预览","Customer report preview")}</h2>
      ${customerPreview(data.html)}
      <small>${t("仅含版本与统计，不含问答、任务详情、人员或路径。保存为独立的网页，存放在全景台数据目录的 reports 下。","Version and totals only. Questions, task details, people and paths are excluded. A standalone HTML page is saved under reports in Panorama data.")}</small>
      <button type="button" id="dpReport" class="soft">${t("保存客户报告","Save customer report")}</button>
      <div id="dpReportPath" role="status"></div>
    </section></div></div>`;
  const find = selector => host.querySelector(selector);
  host.querySelectorAll("[data-ask]").forEach(b=>b.onclick=()=>{
    find("#dpQuestion").value = questions[Number(b.dataset.ask)];
  });
  const answerReceived=keeper(host,project,alive,c);
  find("#dpScope").onchange = e => go("progress", e.target.value);
  find("#dpTakeover").onclick = () => show("switch", null, find("#dpTarget").value);
  find("#dpQuestion").onkeydown = e => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      const draft = /^(?:请)?(?:帮我|给我|替我)?(?:记下|记一(?:笔|下)|记录|记账|记个|添加(?:想法|任务|资源)|新增(?:想法|任务|资源))|^(?:please )?(?:log|record|add|note down)\b/i.test(e.target.value.trim());
      find(draft ? "#dpNote" : "#dpAsk").click();
    }
  };
  find("#dpAsk").onclick = () => {
    const question = find("#dpQuestion").value.trim() || questions[0];
    const mentioned = hosts.filter(name=>question.toLowerCase().includes(name.toLowerCase()));
    if (mentioned.length) find("#dpTarget").value = mentioned.at(-1);
    reviewPrompt("progress",{...payload,question,history:history.slice(-2)},(out, source)=>{
      if (!alive()) return;
      const box = find("#dpThread");
      history.push({question, answer:Array.from(out.answer).slice(0,600).join("")});
      box.insertAdjacentHTML("beforeend", `<div class="dpMine">${esc(question)}</div><div class="dpReply"><small>${esc(source)} · r${out.rev}</small>${esc(out.answer)}</div>`);
      box.scrollTop = box.scrollHeight;
      answerReceived(out.answer);
      find("#dpQuestion").value = "";
    });
  };
  find("#dpReport").onclick = async e => {
    const button = e.currentTarget;
    button.disabled = true;
    try {
      const out = await api("progress",{...payload,action:"save",expected:data.expected});
      if (alive()) find("#dpReportPath").textContent = t("已保存 · ","Saved · ") + out.file;
    } catch(error) {
      if (alive()) find("#dpReportPath").textContent = msg(error);
      button.disabled = false;
    }
  };
}
