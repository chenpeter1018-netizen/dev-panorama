import {reviewPrompt} from "./models.js";

export function spokenSummary(value) {
  // Only prose sentences are eligible. Never read code blocks or the full response.
  const text = value.replace(/```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`[^`\n]*`/g, " ");
  return text.split(/[\r\n]+|(?<=[。！？])|(?<=[.!?])\s+/)
    .map(s=>s.replace(/^[#*>\s•-]+/,"").replace(/\*\*/g,"").trim())
    .filter(s=>s && !/(?:https?:|www\.|[\\\/{}<>=;`$]|\w+\.\w+|--\w|^\s*(?:git|cd|pip|npm|node|python|curl|import|export|const|function|def|SELECT)\b|\w+\s*\(|\b[A-Za-z0-9_-]{18,}\b)/i.test(s))
    .slice(0,2).join(" ").slice(0,140);
}
export function keeper(host,project,alive,counts) {
  const find = sel => host.querySelector(sel);
  const question = find("#dpQuestion"), status = find("#dpVoiceStatus");
  const language = en ? "en-US" : "zh-CN";
  const lang = en ? "en":"zh";
  const synth = window.speechSynthesis;
  const Mic = window.SpeechRecognition || window.webkitSpeechRecognition;
  let recognition, speaking, reading, latest = "";
  const brief = t("本项目有 "+counts.total+" 项任务，已完成 "+(counts.accepted+counts.manual)+" 项，进行中 "+counts.running+" 项，待验收 "+counts.review+" 项。",
    "There are "+counts.total+" tasks. "+(counts.accepted+counts.manual)+" complete, "+counts.running+" in progress and "+counts.review+" awaiting review.");
  const speak = () => {
    if (!synth || !window.SpeechSynthesisUtterance) return status.textContent=t("浏览器未提供朗读功能。","Speech output unavailable.");
    if (speaking) {synth.cancel();speaking=null;return;}
    const text = spokenSummary(latest) || brief;
    speaking = new SpeechSynthesisUtterance(text);
    speaking.lang=language;
    speaking.onend=speaking.onerror=()=>{speaking=null;};
    status.textContent=t("简报 · ","Brief · ")+text;
    synth.speak(speaking);
  };
  find("#dpSpeak").onclick=speak;
  find("#dpMic").onclick=()=>{
    if (recognition) return recognition.stop();
    if (!Mic) return status.textContent=t("浏览器不支持语音输入，可使用系统听写。","Use system dictation in this browser.");
    if (localStorage.getItem("dp.mic")!=="yes") return status.textContent=t("请在「模型与工具」开启语音输入。","Enable dictation in Models & tools.");
    if (speaking) synth.cancel();
    const mic=recognition=new Mic();
    mic.lang=language;
    mic.onresult=e=>{
      if (alive()) {
        question.value=(question.value+" "+e.results[0][0].transcript).trim().slice(0,400);
        status.textContent=t("已转成文字，请核对后再发送。","Review the transcript before sending.");
      }
    };
    mic.onstart=()=>{status.textContent=t("正在听，再点一次停止。","Listening. Press again to stop.");};
    mic.onerror=()=>{status.textContent=t("识别未完成，请检查浏览器支持和麦克风权限。","Check browser support and microphone access.");};
    mic.onend=()=>{recognition=null;};
    try {mic.start();}
    catch {recognition=null;mic.onerror();}
  };
  const observer=new MutationObserver(()=>{
    if (!alive()) {
      recognition?.abort();
      if (speaking) synth?.cancel();
      observer.disconnect();
    }
  });
  observer.observe(document.querySelector("main"),{childList:true});
  const labels={idea:t("想法","Idea"),task:t("排队任务","Queue task"),cost:t("成本","Cost"),resource:t("资源导航","Resource")};
  const pending=find("#dpPending");
  let rev=state.rev;
  function describe({kind,data}) {
    if (kind==="resource") return [data.name,data.location].join(" · ");
    if (kind==="cost") return [data.title,data.currency+" "+data.amount,data.vendor,data.category,data.date].filter(Boolean).join(" · ");
    return data.title;
  }
  function preview(out) {
    if (!alive()) return;
    const list = out.suggestions;
    question.value="";
    pending.innerHTML=list.map((item,i)=>`<div class="dpProposal">
      <b>${labels[item.kind]}</b> <span>${esc(describe(item))}</span>
      <div class="group"><button class="soft" type="button" data-save-row="${i}">${t("确认记录","Confirm")}</button>
        <button class="quiet" type="button" data-drop>${t("忽略","Dismiss")}</button></div></div>`).join("");
    pending.onclick=async e=>{
      const row=e.target.closest(".dpProposal");
      if (!row || reading || !alive()) return;
      if (e.target.hasAttribute("data-drop")) return row.remove();
      if (!e.target.hasAttribute("data-save-row")) return;
      const item=list[Number(e.target.dataset.saveRow)];
      reading=true;
      const key=row.dataset.key ||= uid();
      try {
        if (item.kind==="cost") {
          const data=await api("records",{action:"list",kind:"costs",project});
          if (!alive()) return;
          await api("records",{action:"save",kind:"costs",project,id:"",data:item.data,expected:data.expected});
        } else {
          const op={idea:"idea.capture",task:"task.queue",resource:"resource.add"}[item.kind];
          const result=await api("command",{project,command:{op,request:key,expected_rev:rev,data:item.data}});
          rev=result.rev;
        }
        row.remove();
        status.textContent=t("已保存。更新快照后可核对，未授权执行。","Saved. Refresh to review. No execution was granted.");
      } catch(err) {status.textContent=msg(err);}
      finally {reading=false;}
    };
  }
  find("#dpNote").onclick=()=>{
    if (reading) return;
    const message=question.value.trim();
    if (!message) return question.focus();
    if (pending.childElementCount && !confirm(t("替换待确认的记录？","Replace pending records?"))) return;
    const date = new Date();
    const today=new Date(date-date.getTimezoneOffset()*60000).toISOString().slice(0,10);
    reviewPrompt("steward",{project,lang,message,today},preview);
  };
  return value=>{
    latest=value;
    if (localStorage.getItem("dp.speak")==="yes") speak();
  };
}
