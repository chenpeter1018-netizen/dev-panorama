// A disposable exercise. No server, workspace, clipboard or browser storage.
const PanoramaTour = (() => {
  const fresh = () => ({
    step: 0,
    idea: null,
    returned: false,
    install: false,
    list: -1,
  });
  let demo = fresh();
  const clear = () => {
    demo = fresh();
  };
  const esc = (value) =>
    String(value)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  function mount(root, english, hasProjects = false) {
    const offline = root.id === "offlineTour";
    const t = (zh, en) => (english ? en : zh);
    const act = (key, text, style = "primary") =>
      `<button type="button" class="${style}" data-tour="${key}">${text}</button>`;
    const plan = () =>
      offline
        ? act("setup", t("启动完整程序", "Start the full app"))
        : `<button type="button" class="primary" data-a="${hasProjects ? "new" : "planNew"}">${t("创建我的项目", "Start my project")}</button>`;
    const exit = () =>
      `<button type="button" data-a="exitTour" class="quiet">← ${hasProjects ? t("返回我的项目", "Back to project") : t("返回开始页", "Back to start")}</button>`;
    function setup() {
      return `<div class="dtSetup">
        <h1>${t("启动本机全景台", "Start the local dashboard")}</h1>
        <p>${t("先完整解压到固定目录。Windows x64 桌面版自带运行环境。源码版需要 Python 3.12 或更高版本。", "Extract all files to a permanent, writable folder. Windows x64 includes its runtime. The source edition requires Python 3.12+.")}</p>
        <div class="dtGrid">
          <div class="dtBox"><h2>Windows</h2><p>${t("桌面版双击 Dev Panorama.exe。使用源码版时，双击以下文件。", "Double-click Dev Panorama.exe. For the source edition use the following file.")}</p><code>start-D28.cmd</code></div>
          <div class="dtBox"><h2>macOS / Linux</h2><p>${t("在解压目录打开终端，运行以下命令。", "Open a terminal in the extracted folder and run this command.")}</p><code>sh start-D28.sh</code></div>
        </div>
        <div class="dtBox">
          <h2>${t("第一次使用", "First run")}</h2><p>${t("桌面版从托盘菜单退出。源码版请保留终端窗口。在自动打开的页面选择「从一句话开始立项」或「选择文件夹并启用」。未自动打开时，请使用终端显示的本机地址。按 Ctrl+C 停止服务。", "Quit the desktop app from the tray. For source builds, keep the terminal open. Choose Plan from one idea or Enable a project folder. If the browser does not open, use the local URL shown in the terminal. Stop with Ctrl+C.")}</p>
          <p>${t("桌面版独立保存数据。源码版记录保存在程序目录的 .panorama/local。换目录前请保留旧应用和数据。启用项目文件夹会写入协作规则和文档。Git 用于代码交接。", "The desktop app stores data separately. Source builds use .panorama/local in the app folder. Keep your old folder and data when upgrading. Enabling a folder writes collaboration rules and docs. Code handoff requires Git.")}</p>
          <div class="dtActions">${act("sample", t("返回示例", "Back to sample"), "soft")}<a href="./D28.md">${t("查看使用指南", "Read the guide")} ↗</a></div>
        </div></div>`;
    }

    function view() {
      const n = demo.step;
      const suggestion = t(
        "预约成功后，一键添加到日历",
        "Add confirmed bookings to the calendar",
      );
      const idea = demo.idea === null ? suggestion : esc(demo.idea);
      const stages = [
        t("记录想法", "Capture"),
        t("任务排队", "Queue"),
        t("跨工具接手", "Handoff"),
        t("用户验收", "Review"),
      ];
      const status = [
        t("待记录", "Draft"),
        t("想法收件箱", "Idea inbox"),
        t("排队中", "Queued"),
        t("已交接", "Handed off"),
        t("待验收", "In review"),
        t("已验收", "Accepted"),
      ][n];
      const title = [
        t("把灵感放进收件箱", "Save a spark of inspiration"),
        t("决定什么时候做", "Decide when to start"),
        t("把任务交给 Codex", "Assign the task to Codex"),
        t("让 DeepSeek Harness 接手", "Switch to DeepSeek Harness"),
        t("先核对结果，再做决定", "Review the delivery"),
        t("这项任务已完成", "Task complete"),
      ][n];
      const hint = [
        t(
          "改写下面的示例，或直接试用。请勿输入真实项目资料。",
          "Edit the sample or keep it as is. Use fictional details only.",
        ),
        t(
          "想法已经保存。确认值得做，再把它加入任务队列。",
          "The idea is in your inbox. Queue it when you are ready to plan the work.",
        ),
        t(
          "排队不会启动 Agent。演示中，你将授权 Codex 制作方案、记录检查并交接。",
          "Queueing never starts an agent. Simulate a grant, a Codex draft and a saved checkpoint.",
        ),
        t(
          "核对上一位执行者留下的检查点，再模拟授权新会话接手。",
          "Check the previous session’s checkpoint before simulating the next grant.",
        ),
        t(
          "提交仍需用户决定。可以退回一次，看看意见如何保留。",
          "Submission still needs your decision. Try a return to see how feedback travels.",
        ),
        t(
          "从想法到验收，两个工具的执行记录与用户决定都保留在时间线上。",
          "The timeline connects the original idea to both tools and the owner’s decision.",
        ),
      ][n];
      const index = Math.min(n > 2 ? n - 1 : n, 3);
      const steps = stages
        .map(
          (label, i) =>
            `<div class="${i < index || n === 5 ? "dtDone" : i === index ? "dtOn" : ""}" ${i === index && n < 5 ? 'aria-current="step"' : ""}><span>${i < index || n === 5 ? "✓" : i + 1}</span>${label}</div>`,
        )
        .join("");
      const logs = [
        [t("托特控制台","Thoth Console"), t("已载入演示数据", "Loaded sample data")],
        [t("用户", "Owner"), t("记录想法", "Saved the idea")],
        [t("用户", "Owner"), t("加入队列 · T-009", "Queued T-009")],
        [
          "Codex",
          t(
            "获授权后认领，已保存检查点",
            "Claimed after grant and saved checkpoint",
          ),
        ],
        ["DeepSeek Harness", t("接手并提交验收", "Took over and submitted")],
      ].slice(0, demo.returned ? 5 : Math.min(n + 1, 5));
      if (demo.returned)
        logs.push([
          t("用户", "Owner"),
          t("退回，补充失败场景", "Returned for failure cases"),
        ]);
      if (demo.returned && n >= 4)
        logs.push([
          "DeepSeek Harness",
          t("补充异常处理，再次提交", "Added error handling and resubmitted"),
        ]);
      if (n === 5)
        logs.push([t("用户", "Owner"), t("验收通过", "Accepted delivery")]);
      const review = demo.returned && n === 3;
      const groups = [
        [
          t("按采光推荐摄影棚", "Suggest studios by daylight"),
          t("分享场地图", "Share the studio map"),
        ],
        [
          t("日落时段筛选", "Filter by sunset hours"),
          t("预约邮件提醒", "Email reminders"),
          t("预约改期", "Rescheduling"),
        ],
        [
          t("时段选择", "Time slots"),
          t("场地详情", "Studio details"),
          t("套餐选择", "Package selection"),
          t("预约信息校验", "Booking validation"),
        ],
      ];
      const current = [-1, 0, 1, -1, -1, 2][n];
      if (current >= 0) groups[current].unshift(idea);
      const metrics = [
        t("想法", "Ideas"),
        t("排队", "Queued"),
        t("已完成", "Done"),
      ]
        .map(
          (key, i) =>
            `<button type="button" aria-expanded="${demo.list === i}" data-tour="list${i}"><strong>${groups[i].length}</strong>${key}</button>`,
        )
        .join("");
      const entries =
        demo.list < 0
          ? ""
          : `<ul class="dtEntries">${groups[demo.list].map((item, i) => `<li class="${i === 0 && demo.list === current ? "dtCurrent" : ""}">${item}</li>`).join("")}</ul>`;
      const events = logs
        .slice()
        .reverse()
        .map(
          ([who, what]) =>
            `<li><span></span><div><b>${who}</b><p>${what}</p></div></li>`,
        )
        .join("");
      const deliverable =
        n < 3
          ? ""
          : `<div class="dtBrief">
        <b>${review ? t("用户退回意见", "Owner feedback") : n === 3 ? t("Codex · 交接检查点", "Codex · Checkpoint") : t("DeepSeek Harness · 交付摘要", "DeepSeek Harness · Delivery")}</b>
        <p>${review ? t("请说明操作失败时，用户怎样重试。", "Show how people can retry a failed action.") : n === 3 ? t("已整理预约确认页交互方案，核对了入口。下一步检查手机端并提交预览。", "Outlined the booking confirmation interaction and checked its entry point. Next, check the mobile view and submit a preview.") : demo.returned ? t("已补充失败提示和重试入口，复核了手机和桌面布局。", "Added a failure message and retry option. Rechecked mobile and desktop layouts.") : t("确认页交互方案已提交，手机与桌面布局已检查。", "Submitted the confirmation flow and checked mobile and desktop layouts.")}</p></div>`;
      const controls = [
        act("capture", t("保存想法", "Save idea")),
        act("queue", t("加入任务队列", "Add to queue")),
        act("begin", t("模拟授权与交接", "Simulate grant and handoff")),
        act(
          "submit",
          review
            ? t("模拟原会话修改并提交", "Simulate revision")
            : t("模拟接手并提交", "Simulate takeover"),
        ),
        act("accept", t("模拟验收", "Simulate acceptance")) +
          (!demo.returned
            ? act("return", t("退回修改", "Request changes"), "soft")
            : ""),
        plan(),
      ][n];
      return `<section class="dtHero">
        <div class="dpPill">${t("示例项目", "Sample project")}　/　LUMA</div>
        <h1>${t("光屿预约", "Luma Booking")}</h1>
        <p>${t("让摄影师找到合适的摄影棚，选好时段，一次约定。", "Find the right studio, choose a time and confirm your shoot.")}</p>
      </section>
      <div class="dtSteps">${steps}</div>
      <div class="dtGrid">
        <section class="dtBox dtWork">
          <div class="dtLabel"><b>${n < 2 ? t("想法", "IDEA") : "T-009"}</b><span>${status}</span></div>
          <h2 tabindex="-1" id="dtFocus">${review ? t("修改后再次提交", "Revise and resubmit") : title}</h2>
          <p>${review ? t("原会话需要核对用户反馈并重新提交。", "The previous session reviews the feedback and submits again.") : hint}</p>
          ${n === 0 ? `<label>${t("试写一个想法", "Sample idea")}<input id="dtIdea" maxlength="100" autocomplete="off" value="${idea}" /></label>` : `<div class="dtIdea">${idea}</div>`}
          ${deliverable}
          <div class="dtActions">${controls}</div>
        </section>
        <section class="dtBox dtLog">
          <div class="dtLabel"><b>${t("项目动态", "Project activity")}</b><small>${t("最近的操作在前", "Newest first")}</small></div>
          <div class="dtMetrics">${metrics}</div>${entries}
          <ol>${events}</ol>
        </section>
      </div>`;
    }

    function render() {
      const brand = `<div class="dtLogo"><img src="./panorama/web/brand.svg" alt="">${t("托特控制台","Thoth Console")} <small>D28</small></div>`;
      if (offline) document.documentElement.lang = english ? "en" : "zh-CN";
      root.innerHTML = `<div class="dpTour">
        <div class="dtTop">${offline ? brand : exit()}<div class="dtActions">
        ${!demo.install ? act("reset", t("重置示例", "Reset sample"), "quiet") : ""}
        ${offline ? act("language", english ? "中文" : "English", "quiet") : ""}
        ${!demo.install && demo.step !== 5 ? plan() : ""}</div></div>
        ${demo.install && offline ? setup() : `<p class="dtInfo">${t("互动演示 · 所有操作均为模拟，不调用 AI，不写入项目。刷新或退出后清空。", "Interactive sample · All activity is simulated. No AI calls or project changes. Refresh or leave to reset.")}</p>${view()}`}
      </div>`;
      const input = root.querySelector("#dtIdea");
      if (input) {
        const button = root.querySelector('[data-tour="capture"]');
        button.disabled = !input.value.trim();
        input.oninput = () => {
          demo.idea = input.value;
          button.disabled = !input.value.trim();
        };
        input.onkeydown = (e) => {
          if (e.key === "Enter" && !e.isComposing) button.click();
        };
      }
    }
    root.onclick = (e) => {
      const button = e.target.closest("[data-tour]");
      if (!button || !root.contains(button)) return;
      const key = button.dataset.tour;
      if (/^list[0-2]$/.test(key)) {
        const choice = Number(key.at(-1));
        demo.list = demo.list === choice ? -1 : choice;
        render();
        root
          .querySelector(`[data-tour="${key}"]`)
          .focus({ preventScroll: true });
        return;
      }
      demo.list = -1;
      if (key === "reset") clear();
      else if (key === "language") english = !english;
      else if (key === "setup" || key === "sample")
        demo.install = key === "setup";
      else if (key === "return" && demo.step === 4 && !demo.returned) {
        demo.returned = true;
        demo.step = 3;
      } else if (
        ["capture", "queue", "begin", "submit", "accept"][demo.step] === key
      ) {
        if (key === "capture" && demo.idea !== null) {
          if (!demo.idea.trim()) return;
          demo.idea = demo.idea.trim();
        }
        demo.step++;
      } else return;
      render();
      const focus = root.querySelector("#dtFocus");
      if (key === "setup" || key === "sample" || key === "reset")
        window.scrollTo(0, 0);
      else if (focus && key !== "language")
        focus.focus({ preventScroll: true });
    };
    render();
  }
  return { mount, clear };
})();
const offlineTour = document.getElementById("offlineTour");
if (offlineTour)
  PanoramaTour.mount(offlineTour, !/^zh/i.test(navigator.language));
