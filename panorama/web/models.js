// A reviewed prompt is bound to its original inputs by the local API.
const read = () => modelSettings();
export function settings() {
  const config = read();
  popup(t("模型与工具", "Models & tools"), `<div class="dpModel stack">
    <p>${t("新建项目时，AI 可以帮你填草稿。项目进度问答只读。发送前可检查内容。", "AI can fill a new project draft. Progress questions are read-only. Review each prompt before sending.")}</p>
    <label>${t("界面主题","Appearance")}<select id="dpTheme"><option value="dark">${t("深色","Dark")}</option><option value="light">${t("浅色 · 暖白","Light · warm white")}</option></select></label>
    <label>${t("使用方式", "Connection")}<select id="dpMode">
      <option value="copy">${t("复制到外部工具 · DeepSeek Harness / Codex / Claude", "Copy to DeepSeek Harness / Codex / Claude")}</option>
      <option value="local" ${config.model && !config.claude ? "selected":""}>${t("连接本机模型", "Connect a local model")}</option>
      <option value="claude" ${config.claude ? "selected":""}>Claude API · Anthropic</option>
    </select></label>
    <div id="dpLocal" class="stack">
      <label id="dpPortField">${t("本机端口", "Port")}<input type="number" id="dpPort" min="1024" max="65535" value="${config.port || 11434}"></label>
      <label>${t("服务中的模型名称", "Served model name")}<input id="dpModel" maxlength="100" autocomplete="off" placeholder="model-name" value="${esc(config.model)}"></label>
      <code id="dpAddress"></code>
      <small id="dpCloudInfo">${t("Claude API 使用本机环境变量 ANTHROPIC_API_KEY。发送的文本会离开本机，测试与提问可能产生 API 费用。请填入账户可用的 Claude 模型 ID。","Uses ANTHROPIC_API_KEY from the server environment. Reviewed text is sent to Anthropic. Tests and questions may incur API charges. Enter an available Claude model ID.")}</small>
      <small id="dpLocalInfo">${t("需先运行兼容服务。只保存本机端口和模型名，请勿填写密钥。仅连接你信任的服务。", "Start a compatible server first. Only the port and model name are saved. Never enter credentials. Use a trusted service.")}</small>
      <button type="button" class="soft" id="dpTest">${t("测试连接", "Test connection")}</button>
    </div>
    <small id="dpExternal">${t("无需配置密钥。复制预览内容给常用 AI，把完整回复粘贴回全景台。全景台不会自动调用外部工具。", "Copy the reviewed prompt to your AI tool and paste back its complete reply. No API key or automatic tool access.")}</small>
    <div class="dpSpeech stack tight">
      <b>${t("项目管家 · 语音","Project steward · Speech")}</b>
      <label><input type="checkbox" id="dpMicPref" ${localStorage.getItem("dp.mic")==="yes"?"checked":""}>${t("允许点按语音转文字","Enable push-to-talk dictation")}</label>
      <label><input type="checkbox" id="dpSpeakPref" ${localStorage.getItem("dp.speak")==="yes"?"checked":""}>${t("收到回答后朗读简报","Read a short brief after each answer")}</label>
      <small>${t("使用浏览器语音服务，可能联网处理。仅点按语音输入时请求麦克风。简报跳过代码块和网址。","Browser speech services may use the network. The microphone is requested only on tap. Briefs skip code blocks and URLs.")}</small>
    </div>
    <div role="status" id="dpResult"></div>
    <button type="button" class="primary" id="dpSave">${t("保存设置", "Save settings")}</button>
    ${pid ? btn("go:connect", t("配置开发工具接入 · MCP", "Developer tools · MCP"), "cable","quiet") : ""}
  </div>`);
  const local = $("#dpLocal"), mode = $("#dpMode"), name = $("#dpModel"),
    port = $("#dpPort"), result = $("#dpResult"), save = $("#dpSave"), test = $("#dpTest");
  $("#dpTheme").value = document.documentElement.dataset.theme;
  $("#dpTheme").onchange = e => applyTheme(e.target.value);
  const sync = () => {
    local.hidden = mode.value === "copy";
    const cloud = mode.value === "claude";
    $("#dpCloudInfo").hidden = !cloud;
    $("#dpLocalInfo").hidden = $("#dpPortField").hidden = cloud;
    $("#dpExternal").hidden = !local.hidden;
    $("#dpAddress").textContent = cloud ? "https://api.anthropic.com/v1/messages" : "http://127.0.0.1:" + port.value + "/v1/chat/completions";
    result.textContent = "";
  };
  mode.onchange = name.oninput = port.oninput = sync;
  sync();
  save.onclick = test.onclick = async e => {
    const testing = e.target === test;
    const choice = mode.value === "claude" ? {claude:true,model:name.value.trim()} : local.hidden ? {port:11434,model:""} : {port:Number(port.value),model:name.value.trim()};
    if (!local.hidden && (!choice.model || (!choice.claude && (!Number.isInteger(choice.port) || !port.checkValidity())))) {
      result.textContent = t("请填写端口和模型名称。","Enter a port and model name.");
      return;
    }
    const controls = [test, save, name, port, mode];
    controls.forEach(el => el.disabled = true);
    try {
      if (!local.hidden) {
        result.textContent = testing ? t("正在发送一条测试消息…","Sending a test message…") : "";
        await api("model-config", {...choice, test:testing});
        if (!dlg.open || !result.isConnected) return;
        if (testing) {
          result.textContent = t("已收到模型回复。","Model responded.");
          return;
        }
      }
      localStorage.setItem("dp.mic",$("#dpMicPref").checked?"yes":"no");
      localStorage.setItem("dp.speak",$("#dpSpeakPref").checked?"yes":"no");
      localStorage.setItem("dp.model", JSON.stringify(choice));
      $("#dpModelLabel").textContent = modelLabel();
      document.dispatchEvent(new CustomEvent("dp-model", {detail:choice}));
      dlg.close();
      notify(t("本机设置已保存", "Settings saved locally"));
    } catch (err) {
      result.textContent = msg(err);
    } finally { controls.forEach(el => el.disabled = false); }
  };
}

export async function reviewPrompt(path, payload, apply) {
  const planning = path === "advisor", writing=path==="steward";
  const config = read();
  const local = !!config.model;
  const route = location.hash;
  popup(writing ? t("帮我记 · 核对内容","Draft records · Review") : planning ? t("AI 帮我填", "Draft with AI") : t("只读问答", "Read-only question"),
    `<div class="dpModel stack" id="dpReview" role="status">${t("正在整理要发送的内容…", "Preparing a preview…")}</div>`);
  const box = $("#dpReview");
  const alive = () => dlg.open && box.isConnected && location.hash === route;
  let reviewed;
  try {
    reviewed = await api(path, {...payload,action:"prompt"});
  } catch(e) {
    if (alive()) box.textContent = msg(e);
    return;
  }
  if (!alive()) return;
  box.innerHTML = `<b>${esc(modelLabel())}</b>
    <small>${writing ? t("只整理这段文字。请移除密钥和私人网址，草稿逐条确认后才保存。","Only this message is used. Remove credentials and private URLs. Confirm each item to save.") : planning ? t("AI 会建议谁来用、怎么用和第一版先做什么。回填后仍可编辑，不会创建项目。","Get an audience, user flow and first features. The draft stays editable and no project is created.") : t("只发送下面的摘要。回答不会执行操作，也不会写入报告。","Only this summary is sent. Answers cannot perform actions or write reports.")}</small>
    <label>${t("核对发送内容", "Review the prompt")}<textarea id="dpPrompt" rows="6" readonly>${esc(reviewed.prompt)}</textarea></label>
    ${local ? `<button class="primary" id="dpSend">${config.claude ? t("确认发送给 Claude API · 可能收费","Send to Claude API · may incur charges") : t("确认发送给本机模型", "Send to local model")}</button>` : ""}
    <details ${local ? "" : "open"}><summary>${t("用 DeepSeek Harness、Codex 等工具", "Use DeepSeek Harness, Codex or another tool")}</summary>
    <div class="stack">
      <button class="soft" id="dpCopy">${ic("copy")}${t("复制提示词", "Copy prompt")}</button>
      <label>${t("粘贴 AI 的完整回复", "Paste the full reply")}<textarea rows="4" id="dpRaw" maxlength="12000"></textarea></label>
      <button class="primary" id="dpImport">${writing ? t("预览记录","Review records") : planning ? t("填入草稿", "Fill draft") : t("查看回复", "View reply")}</button>
    </div></details>
    <small id="dpWait" aria-live="polite"></small>
    ${btn("models", t("调整模型设置", "Change model settings"),"settings","link")}
  `;
  const status = $("#dpWait");
  $("#dpCopy").onclick = async () => {
    try {
      await navigator.clipboard.writeText(reviewed.prompt);
      status.textContent = t("已复制。发给 AI 后，把回复贴回上方。","Copied. Ask your AI and paste its reply above.");
    } catch {
      box.querySelector("#dpPrompt").select();
      status.textContent = t("请手动复制选中的提示词。","Copy the selected text manually.");
    }
  };
  async function run(direct) {
    const request = {...payload, action:direct ? "model" : "import", reviewed:reviewed.reviewed};
    if (direct) {
      request.model = config.model;
      if (config.claude) request.action="claude";
      else request.port=config.port;
    }
    else request.reply = $("#dpRaw").value.trim();
    const controls = box.querySelectorAll("button,textarea");
    controls.forEach(el => el.disabled = true);
    status.textContent = t("正在等待回复…", "Waiting for a response…");
    try {
      const out = await api(path, request);
      if (!alive()) return;
      apply(out, direct ? config.model : t("外部 AI · 手动导入","External AI · pasted"));
      dlg.close();
    } catch(e) { status.textContent = msg(e); }
    finally { controls.forEach(el => el.disabled = false); }
  }
  if (local) $("#dpSend").onclick = () => run(true);
  $("#dpImport").onclick = () => run(false);
}
