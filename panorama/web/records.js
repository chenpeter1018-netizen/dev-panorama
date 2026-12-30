// Owner-only records share the local project backup, never the model prompt.
const button = (key, label, css="soft") => `<button type="button" data-rec="${esc(key)}" class="${css}">${label}</button>`;
const unique = arr => [...new Set(arr.filter(Boolean))];
const options = (values, current="") => Object.entries(values).map(([v,label]) =>
  `<option value="${esc(v)}" ${v===current?"selected":""}>${esc(label)}</option>`).join("");
const list = values => options(Object.fromEntries(unique(values).map(v=>[v,v])));
const cents = text => {
  const [whole,fraction=""] = text.split(".");
  return BigInt(whole)*100n + BigInt(fraction.padEnd(2,"0"));
};
const money = total => (total/100n).toLocaleString(en?"en":"zh") + "." + String(total%100n).padStart(2,"0");
function totals(rows,key) {
  const sums = new Map();
  for (const row of rows) {
    const name = (key ? (row[key] || "—")+" · " : "")+row.currency;
    sums.set(name,(sums.get(name)||0n)+cents(row.amount));
  }
  return Array.from(sums,([k,v])=>`<span>${esc(k)}<b>${money(v)}</b></span>`).join("");
}
export async function mount(host, project) {
  const kind = page, cost = kind==="costs";
  const alive = () => host.isConnected && pid===project && page===kind;
  const request = (action, fields={})=>api("records",{project,kind,action,...fields});
  const types = {manual:t("说明书","Manual"),logic:t("业务逻辑","Business logic"),tips:t("避坑记录","Pitfalls"),topic:t("专题文档","Topic")};
  const bills = {unknown:t("待确认","Unknown"),yes:t("已开票","Invoiced"),no:t("未开票","Not invoiced"),partial:t("部分开票","Partial")};
  const common = en ? ["Model provider","Third-party AI","AI plan","Cloud","Software","Office","Equipment","Delivery"] :
    ["模型官方","第三方模型","充值模型套餐","云服务器资源","软件购买","办公支持","设备采购","U盘交付"];
  const key = cost?"category":"module";
  let data = await request("list"), filter="", query="", month="", waiting=false, draft=null;
  const find = selector => host.querySelector(selector);
  function editor(item) {
    const input = (key,label,max=160,attrs="required")=>`<label>${label}<input autocomplete="off" name="${key}" value="${esc(item[key])}" maxlength="${max}" ${attrs}></label>`;
    const select = (key,name,values)=>`<label>${name}<select name="${key}">${options(values,item[key])}</select></label>`;
    const body = cost ? `${input("title",t("费用名称","Expense"),160,'required list="rcTitles"')}
      ${input("category",t("分类 · 可自填","Category · editable"),48,'list="rcGroups" required')}
      ${input("amount",t("金额","Amount"),14,'type="number" step="0.01" min="0" max="9999999999.99" required')}
      ${input("currency",t("币种 · 三位大写字母","Currency · 3 letters"),3,'list="rcCurrencies" pattern="[A-Z]{3}" required')}
      ${input("date",t("发生日期","Date"),10,'type="date" required')}
      ${select("invoiced",t("发票","Invoice"),bills)}
      ${input("vendor",t("平台 / 供应商","Vendor"),120,'list="rcVendors"')}
      ${input("url",t("渠道网址 · 无登录参数","Public channel URL"),1024,'type="url"')}
      <datalist id="rcCurrencies">${list(["CNY","USD","EUR","JPY","HKD"])}</datalist>
      <datalist id="rcTitles">${list(data.items.map(i=>i.title))}</datalist>
      <datalist id="rcVendors">${list(data.items.map(i=>i.vendor))}</datalist>
      <datalist id="rcGroups">${list([...common,...data.items.map(i=>i.category)])}</datalist>` :
      `${input("title",t("文档标题","Title"))}${input("module",t("所属模块 · 可自填","Module · editable"),80,'required list="rcGroups"')}
      <datalist id="rcGroups">${list(data.items.map(i=>i.module))}</datalist>
      ${select("type",t("资料类型","Document type"),types)}
      ${item.source?`<small>${t("只读原文","Original")} · ${esc(item.source)}</small>`:""}`;
    return `<form id="dpEditRecord" class="card stack"><h2>${cost?t("记录支出","Expense"):t("模块资料","Module note")}</h2>
       <div class="dpPair">${body}</div>
       <label>${cost?t("备注","Notes"):t("正文 · 仅保存在全景台","Text · stored in Panorama only")}<textarea name="${cost?"note":"content"}" maxlength="${cost?1200:7500}" rows="${cost?2:10}" ${cost?"":"required"}>${esc(cost?item.note:item.content)}</textarea></label>
       <div class="group wrap">${button("cancel",t("取消","Cancel"),"quiet")}<button type="submit" class="primary">${cost?t("保存记录","Save expense"):t("保存新版本","Save version")}</button></div></form>`;
  }
  const current = () => data.items.filter((r,i,all)=>all.findIndex(v=>v.id===r.id)===i);
  const match = row => (!filter || row[key]===filter) && (!month || row.date?.startsWith(month)) &&
    (!query || Object.values(row).join(" ").toLowerCase().includes(query));
  function rows() {
    const items = current().filter(match);
    const controls = i => actions(button("edit:"+i.id,t("编辑","Edit"),"link"),button("delete:"+i.id,t("删除","Delete"),"quiet"));
    const stats = cost?`<section class="card stack"><div class="dpTotals"><span>${t("记录","Records")}<b>${items.length}</b></span>
      ${totals(items)}<span>${t("已开票","Invoiced")}<b>${items.filter(i=>i.invoiced==="yes").length}</b></span></div>
      <details open><summary>${filter?t("各平台合计","By vendor"):t("各分类合计","By category")}</summary>
        <div class="dpTotals">${totals(items,filter?"vendor":"category")}</div></details></section>`:"";
    const group = cost?items.sort((a,b)=>b.date.localeCompare(a.date)).map(i=>`<div class="dpRecord">
      <div><b>${esc(i.title)}</b><small>${i.date} · ${esc(i.category)} · ${bills[i.invoiced]}</small></div>
      <div><strong>${money(cents(i.amount))} ${i.currency}</strong><small>${i.url ? `<a rel="noopener noreferrer" target="_blank" href="${esc(i.url)}">${esc(i.vendor||t("打开渠道","Channel"))} ↗</a>` : esc(i.vendor)}</small></div>
      <div>${esc(i.note)}</div>${controls(i)}</div>`).join("") :
      items.map(i=>`<article class="card stack"><div class="row wrap"><b>${esc(i.module)} · ${esc(i.title)}</b>${controls(i)}</div>
        <small>${types[i.type]} · v${i.version} · ${esc(i.created)} ${esc(i.source)}</small>
        <div class="dpContent">${esc(i.content)}</div>
        ${data.items.filter(v=>v.id===i.id && v.version<i.version).map(v=>`<details><summary>v${v.version} · ${esc(v.title)} · ${esc(v.created)}</summary><div class="dpContent">${esc(v.content)}</div></details>`).join("")}</article>`).join("");
    const paths = cost ? "" : `<section class="card stack"><h2>${t("项目 docs 目录 · 只读","Project docs · read only")}</h2>
      ${data.paths.map((p,i)=>p.toLowerCase().includes(query) && (!filter || p.split("/").includes(filter)) ? button("file:"+i,esc(p),"link") : "").join("")}
      ${!data.paths.length ? t("暂未读取到 Markdown 或文本文件。","No readable Markdown or text files found."):""}</section>`;
    find("#dpRecords").innerHTML = stats + (group || `<p class="card">${t("还没有符合条件的记录。","No matching records.")}</p>`) + paths;
  }
  function showError(e) {
    if (!alive()) return;
    find("#dpRecError").textContent=msg(e);
    find("#dpRecError").scrollIntoView({block:"nearest"});
  }
  function render() {
    if (!alive()) return;
    const title = cost?t("开发成本","Development costs"):t("模块资料库","Module library");
    const subtitle = cost?t("本项目的手工支出记录。按币种分别合计，不计入客户报告。","Manual expenses by currency. Excluded from customer reports."):
      t("按模块归档说明和经验。保存时保留历史版本，项目原文保持只读。","Keep versioned notes by module. Project documents stay read-only.");
    host.innerHTML = `<section class="dpRecords stack">${heading(title,subtitle,button("new",cost?t("＋ 记一笔","＋ Add expense"):t("＋ 新建资料","＋ Add document"),"primary"))}
      ${draft ? editor(draft) : ""}
      <div id="dpRecError" role="alert"></div>
      <div class="group wrap">
       <input type="search" id="dpSearch" value="${esc(query)}" placeholder="${t("搜索记录","Search")}">
       <select id="dpFilter" aria-label="${t("筛选","Filter")}"><option value="">${cost?t("全部分类","All categories"):t("全部模块","All modules")}</option>
       ${list(current().map(i=>i[key]))}</select>
       ${cost?`<input type="month" aria-label="${t("月份","Month")}" id="dpMonth" value="${month}">`:""}
      </div><div class="stack" id="dpRecords"></div></section>`;
    find("#dpFilter").value=filter;
    find("#dpFilter").onchange=e=>{filter=e.target.value;rows();};
    find("#dpSearch").oninput=e=>{query=e.target.value.trim().toLowerCase();rows();};
    if (cost) find("#dpMonth").oninput=e=>{month=e.target.value;rows();};
    if (draft) find("#dpEditRecord").onsubmit=e=>{
      e.preventDefault();
      e.stopPropagation();
      const item=Object.fromEntries(new FormData(e.target));
      if (!cost) item.source=draft.source || "";
      write("save",{id:draft.id||"",data:item});
    };
    rows();
  }
  async function write(action,extra) {
    if (waiting || !alive()) return;
    waiting=true;
    try {
      data=await request(action,{expected:data.expected,...extra});
      draft=null;filter=month=query="";
      render();
    } catch(e){showError(e);}
    finally{waiting=false;}
  }
  host.onclick=async e=>{
    const target=e.target.closest("[data-rec]");
    if (!target || waiting || !alive()) return;
    const [action,id]=target.dataset.rec.split(":");
    const item=data.items.find(i=>i.id===id);
    if (action==="cancel") draft=null;
    else if (draft && !confirm(t("放弃未保存的编辑？","Discard unsaved changes?"))) return;
    if (action==="delete") {
      if (confirm(t("删除此记录及全部历史版本？","Delete this record and all versions?"))) await write("delete",{id});
      return;
    }
    if (action==="new") {
      const today=new Date();
      draft=cost?{category:filter || common[0],currency:"CNY",date:new Date(today-today.getTimezoneOffset()*60000).toISOString().slice(0,10)}:{module:filter};
    }
    if (action==="edit") draft=item;
    if (action==="file") {
      const path=data.paths[Number(id)];
      try {
        const doc=await request("file",{path});
        if (!alive()) return;
        popup(esc(path),`<div class="dpContent">${esc(doc.content)}</div>
          ${doc.content.length<=7500 ? button("copy",t("保存为全景台副本","Create a local copy"),"primary") : ""}`, true);
        const copy=dlg.querySelector('[data-rec="copy"]');
        if (copy) copy.onclick=()=>{
          if (!alive()) return;
          dlg.close();
          const parts=path.split("/");
          draft={source:path,title:parts.pop().slice(0,160),content:doc.content,module:parts.at(-1),type:"topic"};
          render();
        };
      } catch(e){showError(e);}
      return;
    }
    render();
    find("#dpEditRecord input")?.focus();
  };
  render();
}
