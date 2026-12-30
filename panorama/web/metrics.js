const n = value => Number(value || 0).toLocaleString();
const stats = rows => `<div class="dpTotals">${rows.map(([name,v])=>`<span>${name}<b>${v}</b></span>`).join("")}</div>`;
function bars(data) {
  const max = Math.max(1,...data.map(v=>v[1]));
  return data.map(([name,v])=>`<div class="dpBar"><span>${esc(name)}</span><progress value="${v}" max="${max}"></progress><b>${n(v)}</b></div>`).join("");
}
export async function mount(host,project) {
  const data = await api("metrics",{project});
  if (!host.isConnected || project!==pid) return;
  const {source:s,tasks,usage,active,span,created,last,first}=data;
  const sum = key => usage.reduce((v,i)=>v+i[key],0);
  const missing=t("未上报","Not reported");
  const total = Object.values(tasks).reduce((a,b)=>a+b,0);
  const code = s ? `${stats([[t("源文件","Source files"),n(s.totals.files)],[t("物理行","Physical lines"),n(s.totals.lines)],
    [t("非空行","Non-blank"),n(s.totals.nonblank)],[t("代码字符","Characters"),n(s.totals.characters)],
    [t("已定义模块","Defined modules"),n(s.modules)],[t("其他目录分组","Other directories"),n(s.directories)],
    [t("测试文件","Test files"),n(s.tests)],[t("内部依赖关系","Dependencies"),n(s.dependencies)]])}
    <h3>${t("各语言代码行数","Lines by language")}</h3>${bars(Object.entries(s.languages).map(([k,v])=>[k,v.lines]).sort((a,b)=>b[1]-a[1]))}
    <small>${t("按当前可索引的 UTF-8 源文件统计，含测试、注释及空行。字符包含空白和换行。模块按项目地图定义。跳过 / 部分解析","Current indexable UTF-8 source includes tests, comments and blank lines. Characters include whitespace. Modules follow the project map. Skipped / partial")} · ${s.skipped} / ${s.partial}</small>` : t("未取得源码统计，检查项目目录后刷新。","Source unavailable. Check the folder and refresh.");
  host.innerHTML=`<div class="dpRecords stack">
    ${heading(t("项目大数据","Project analytics"),t("建档于 ","Created ")+esc(created)+" · r"+data.rev,btn("reload",t("刷新统计","Refresh"),"refresh-cw","soft"))}
    ${stats([[t("建档天数","Calendar days"),span],[t("开发活跃天数","Active days"),active],
      [t("完成 / 全部任务","Done / tasks"),n(tasks.accepted)+" / "+n(total)],[t("待验收","Review"),n(tasks.review)],
      [t("版本数","Milestones"),data.versions], [t("已报 Token","Reported tokens"),sum("reported")?n(sum("tokens")):"—"]])}
    <div class="dpProgressGrid"><section class="card stack"><h2>${t("代码规模","Codebase")}</h2>${code}</section>
    <div class="stack"><section class="card stack"><h2>${t("平台与实际模型","Platform & reported model")}</h2>
    <small>${t("已上报 Token 的回执","Receipts with usage")} · ${sum("reported")} / ${sum("turns")} · ${t("Agent 自报，仅汇总有数据的轮次。","Self-reported. Missing turns are excluded.")}</small>
    ${usage.map(i=>`<div><b>${esc(i.platform||missing)} · ${esc(i.model||missing)}</b><p>${i.reported? n(i.tokens)+" tokens":missing} · ${i.reported}/${i.turns} ${t("轮有用量","turns reported")}</p></div>`).join("")}
    ${btn("go:receipts",t("核对执行回执","Review receipts"),"activity","link")}</section>
    <section class="card stack"><h2>${t("开发活动","Development activity")}</h2>
    <small>${esc(first||"—")} → ${esc(last||"—")} · UTC</small>
    ${bars(data.recent)}<small>${t("最近 14 个活跃日的开发事件，按认领、检查点、交接、提交和回执计数。","Last 14 active days. Counts claims, checkpoints, handoffs, submissions and receipts.")}</small></section></div></div></div>`;
}
