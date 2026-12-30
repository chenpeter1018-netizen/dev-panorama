// Local relay lab. Registered clients remain under user control throughout.
const action = (key, label, icon, cls = "outline") =>
  `<button type="button" class="${cls}" data-rl="${key}">${ic(icon, 16)}${label}</button>`;
const options = (values, selected) =>
  values
    .map(
      (v) => `<option${v === selected ? " selected" : ""}>${esc(v)}</option>`,
    )
    .join("");
const chip = (text, kind = "") => `<span class="rlChip ${kind}">${text}</span>`;
const cli = desktopEdition ? ".\\.panorama\\project.cmd" : "python -B .panorama/project.py";
function promptFor(c, join) {
  const i = c.index,
    name = c.clients[i],
    claude = name === "Claude Code",
    rules = claude ? "AGENTS.md+CLAUDE.md" : "AGENTS.md";
  const base =
    `${name} · ${c.id} · T-001\n${c.folder}\n` +
    t(
      "仅在上述隔离目录、实际使用指定平台时操作。核对当前目录、项目 ID 和授权，任何不符或权限受限都停止报告，不切换通道。先读 " +
        rules +
        " 和 .agents/skills/dev-panorama/SKILL.md。禁止提交、安装、发布、改动外部目录或代替用户验收。只在本机使用自己的 PROFILE，勿输出凭据。REV、PROOF、RUN 使用最新返回值，UNIQUE 每次写入换新。",
      "Work only in this isolated folder on the named platform. Verify cwd, project ID and permissions. Stop and report any mismatch or restricted access. Never switch channels. Read " +
        rules +
        " and .agents/skills/dev-panorama/SKILL.md. No commits, installs, releases, outside edits or acceptance. Keep your own PROFILE local and never expose credentials. Replace REV, PROOF and RUN with current values, UNIQUE with a fresh ID per write.",
    ) +
    "\n" +
    cli +
    " resume T-001\n";
  if (join)
    return (
      base +
      t(
        "这是新会话，仅登记，不能认领、编辑或授权。若本轮钩子已登记此案例，复用它并跳过 begin，否则执行",
        "New session, registration only. Do not claim, edit or grant. Reuse this case’s own hook registration if provided for this turn, otherwise run",
      ) +
      `\n${cli} begin --platform "${name}" --no-open\n${cli} -s PROFILE resume\n` +
      t(
        "若返回项目 ack_data，先确认规则",
        "If project ack_data is present, acknowledge the rules",
      ) +
      `\n${cli} -s PROFILE call context.ack --rev REV --request UNIQUE --proof PROOF --rules ${rules}\n${cli} -s PROFILE finish --note "${t("已就位，等待授权", "Registered, awaiting access")}"\n` +
      t(
        "向我报告本次会话编号 S-…，等待我在向导里授权。",
        "Report only the session ID S-… and wait for my authorization in the lab.",
      )
    );
  const working = c.phase === "working",
    sid = working ? c.stages[i].session : c.grant,
    cmd = cli + " -s PROFILE ";
  const brief = cmd + "brief T-001\n";
  const detail = [
    t(
      "只把 src/zh.txt 的「预约」改为「立即预约」。本次接力标记为 ",
      "Change only src/zh.txt from 预约 to 立即预约. Relay marker is ",
    ) + c.marker,
    t(
      "从 brief 的前任检查点 note 读出 DP- 开头的接力标记，核对中文，保持不变。只把 src/en.txt 的 Book 改为 Book now。",
      "Read the DP- marker from the prior checkpoint note in brief. Verify and preserve the Chinese label. Change only src/en.txt from Book to Book now.",
    ),
    t(
      "从 brief 的前任检查点 note 找回 DP- 开头的接力标记。只读复核「立即预约」和 Book now，不改任何文件。",
      "Recover the DP- marker from the prior checkpoint note in brief. Verify 立即预约 and Book now without editing any files.",
    ),
  ][i];
  return (
    base +
    t("仅继续原会话 ", "Continue only the existing session ") +
    sid +
    t(
      "。复用自己的 PROFILE，不再 begin。新一轮若钩子未登记，先执行",
      " with your own PROFILE. Do not begin again. For a new turn without a hook, start with",
    ) +
    "\n" +
    cmd +
    "turn\n" +
    brief +
    (working
      ? t("保持原认领，不重复 claim。", "Keep your existing claim.") + "\n"
      : t(
          "仅当 can_claim 为真且会话、范围 src 与授权一致时，严格按 claim_data 执行",
          "Only if can_claim is true and session, scope src and grant match, follow claim_data exactly",
        ) +
        "\n" +
        cmd +
        "call run.claim --rev REV --request UNIQUE --task T-001" +
        (i
          ? " --previous " +
            c.stages[i - 1].run +
            " --checkpoint " +
            c.stages[i - 1].checkpoint
          : "") +
        "\n" +
        brief) +
    t(
      "核对 current_holder、本次运行和范围。有 ack_data 时必须先确认",
      "Check current_holder, run and scope. If ack_data is present acknowledge it before working",
    ) +
    "\n" +
    cmd +
    "call context.ack --task T-001 --run RUN --rev REV --request UNIQUE --proof PROOF --rules " +
    rules +
    "\n" +
    detail +
    "\n" +
    t(
      "保持 src/draft.txt 逐字节不变，不增删文件。缺少标记或检查失败就停止并如实记账。成功后将 M 替换成完整接力标记，把 CHECKS 和 NEXT 替换为实际检查及下一步。",
      "Keep src/draft.txt byte-identical. No new or deleted files. If the marker is missing or a check fails, stop and log the problem. On success replace M with the complete marker, CHECKS and NEXT with real results and next steps.",
    ) +
    "\n" +
    cmd +
    'finish --task T-001 --run RUN --note "M" --checks "CHECKS" --next "NEXT"\n' +
    brief +
    cmd +
    "call run." +
    (i === 2 ? "submit" : "interrupt") +
    ' --task T-001 --run RUN --rev REV --request UNIQUE --note "M" --checks "CHECKS" --next "NEXT"\n' +
    brief +
    t(
      "确认已交接或待用户复核，报告会话、检查及检查点编号。",
      "Verify the handoff or review state, then report session, checks and checkpoint ID.",
    )
  );
}
function route(names, c) {
  const defs = [
    ["square-pen", t("修改中文按钮", "Edit Chinese"), "预约", "立即预约"],
    ["languages", t("接手英文按钮", "Edit English"), "Book", "Book now"],
    [
      "scan-eye",
      t("新会话复核", "Review in a new session"),
      t("核对双语、草稿与接力标记", "Check labels, draft and marker"),
    ],
  ];
  return `<div class="rlRoute"><div class="rlLine"><span>${ic("git-branch", 17)} ${t("预约页 · 双语按钮", "Booking page · Button labels")}</span>${chip(c ? `${c.completed} / 3 · ${c.transfers} ${t("次交接", "transfers")}` : t("2 个工具 · 3 个会话", "2 tools · 3 sessions"))}</div>
  <div class="rlSteps">${defs
    .map(([icon, title, old, now], i) => {
      const s = c?.stages[i],
        done = s?.state === "verified";
      return `<div class="rlStep ${c?.index === i && !done ? "rlCurrent" : ""}">
    <div class="rlLine"><div class="rlGlyph">${ic(done ? "circle-check" : icon, 23)}</div><b>${done ? t("已核对", "Checked") : s?.state === "incomplete" ? t("缺少记录", "Incomplete") : "0" + (i + 1)}</b></div>
    <h2>${esc(names[i])}</h2><strong>${title}</strong>
    <div class="rlExample">${now ? `<span>${old}</span> ${ic("arrow-right", 15)} <b>${now}</b>` : old}</div></div>`;
    })
    .join("")}</div></div>`;
}
function evidence(c) {
  const checks = {
    identity: t("平台与会话", "Platform and session"),
    grant: t("用户授权", "User grant"),
    chain: t("接力顺序", "Handoff order"),
    ack: t("规则确认", "Rules acknowledged"),
    summary: t("本轮摘要", "Turn summary"),
    point: t("检查点", "Checkpoint"),
    marker: t("接力标记", "Relay marker"),
    files: t("文件快照", "Snapshot"),
  };
  const progress = c.phase === "working" ? c.index + 1 : c.completed;
  const fileNames = {
    "zh.txt": progress >= 1 ? "立即预约" : "预约",
    "en.txt": progress >= 2 ? "Book now" : "Book",
    "draft.txt": t("用户草稿", "Draft"),
    only_expected: t("文件清单", "File list"),
    head: "Git HEAD",
  };
  return `<div class="rlPanel"><h2>${ic("list-checks")}${t("验证记录", "Evidence")}</h2>
 <div class="rlFlags">${Object.entries(c.files)
   .map(([key, ok]) =>
     chip(
       ic(ok ? "check" : "circle-dashed", 15) + fileNames[key],
       ok ? "rlOk" : "rlWarn",
     ),
   )
   .join("")}</div>
 ${c.stages
   .map((s, i) =>
     s.run
       ? `<details><summary>0${i + 1}　${esc(s.client)}　${esc(s.session)}</summary><p>${esc(s.run)} · r${s.claim} → ${s.end ? "r" + s.end : "…"}<br>${esc(s.checkpoint || "—")} · ${s.summary === "turn.auto" ? t("检查点自动摘要", "Checkpoint summary") : s.summary ? t("主动记账", "Explicit summary") : "—"}</p>
 <div class="rlFlags">${Object.keys(checks)
   .map((k) =>
     chip(
       ic(s.checks[k] ? "check" : "circle-dashed", 14) + checks[k],
       s.checks[k] ? "rlOk" : "rlWarn",
     ),
   )
   .join("")}</div></details>`
       : `<div class="rlWait">0${i + 1}　${esc(s.client)} · ${t("待认领", "Unclaimed")}</div>`,
   )
   .join("")}
 <p>${t("平台由会话自报。记录只能证明本机操作，无法证明模型身份或每轮都自动记账。", "Platforms are self-reported. Local events cannot prove model identity or automatic logging on every turn.")}</p></div>`;
}

function current(c) {
  const { phase, index } = c,
    client = esc(c.clients[index]);
  const reasons = {
    rules: t(
      "检查项目入口、Skill 和规则文件。",
      "Check the project entry, Skill and rules.",
    ),
    chain: t("任务状态或接力顺序已改变。", "The task or sequence changed."),
    files: t(
      "检查用户草稿、文件清单和 Git HEAD。",
      "Check the draft, file list and Git HEAD.",
    ),
    evidence: t(
      "展开验证记录，查看缺失的证据。",
      "Expand the evidence to see the missing checks.",
    ),
    identity: t(
      "请核对授权的会话和平台。",
      "Check the authorized session and platform.",
    ),
    drift: t(
      "文件与上个检查点不一致。",
      "Files differ from the last checkpoint.",
    ),
    receipts: t("有待处理的记账问题。", "Some work logs still need attention."),
  };
  const states = {
    join: [
      t("打开新的 ", "Open a fresh ") + client + t(" 会话", " session"),
      t(
        "将下方目录作为项目打开，再粘贴登记提示词。等工具回复会话编号后刷新。",
        "Open the folder below as a project. Paste the registration prompt and refresh once you receive the session ID.",
      ),
    ],
    authorize: [
      t("核对会话并授权", "Verify session and grant access"),
      client +
        " · " +
        t(
          "选择工具刚刚回复的编号。授权后还需要把执行提示词粘贴回同一会话。",
          "Select the ID returned by your client. After granting access, send the work prompt to that same session.",
        ),
    ],
    granted: [
      t("回到已授权会话", "Return to the authorized session"),
      client +
        " · " +
        esc(c.grant) +
        " · " +
        t(
          "将提示词粘贴到这个会话，等待它认领并完成本棒。",
          "Paste the prompt in this session and let it claim and finish the step.",
        ),
    ],
    working: [
      t("本棒正在进行", "In progress"),
      client +
        " · " +
        esc(c.stages[index].session) +
        " · " +
        t(
          "等待工具交接。仅在原会话暂停后使用继续提示词。",
          "Wait for the handoff. Only use the resume prompt if this session paused.",
        ),
    ],
    blocked: [
      t("验证暂停", "Verification paused"),
      reasons[c.reason] +
        " " +
        t(
          "先排查原因，保留现场。需要重新演练可另建案例。",
          "Inspect the evidence first. Start another case for a clean retry.",
        ),
    ],
    review: [
      t(
        "三个会话均已核对，等你复核",
        "All three sessions checked. Your review is next.",
      ),
      t(
        "请对照工具对话、文件内容和右侧记录确认结果。案例停在待验收，系统不会替你通过。",
        "Compare your conversations, files and evidence. The case stays in review for you.",
      ),
    ],
  };
  const [title, text] = states[phase];
  const join = ["join", "authorize"].includes(phase);
  return `<div class="rlPanel"><div class="rlLine">${chip("T-001 · src · r" + c.rev, "rlPlain")}${action("refresh", t("刷新进度", "Refresh"), "refresh-cw", "quiet")}</div>
 <h2>${title}</h2><p>${text}</p>
 <div class="rlPath"><code>${esc(c.folder)}</code>${action("path", t("复制目录", "Copy path"), "copy", "soft")}</div>
 ${phase === "authorize" ? `<label>${t("会话编号", "Session ID")}<select id="rlSession"><option value="">${t("请选择并核对编号", "Select and verify the ID")}</option>${options(c.sessions)}</select></label>` : ""}
 <div class="rlActions">
 ${phase === "authorize" ? action("grant", t("授权此会话", "Grant access"), "key-round", "primary") : ""}
 ${join || ["granted", "working"].includes(phase) ? action("prompt", join ? t("复制登记提示词", "Copy registration prompt") : phase === "working" ? t("复制继续提示词", "Copy resume prompt") : t("复制执行提示词", "Copy work prompt"), "copy", phase === "authorize" ? "outline" : "primary") : ""}
 ${c.grant ? action("revoke", t("撤回授权", "Revoke access"), "undo-2") : ""}</div>
 ${join || ["granted", "working"].includes(phase) ? `<details><summary>${t("预览提示词", "Preview prompt")}</summary><pre>${esc(promptFor(c, join))}</pre></details>` : ""}
 </div>`;
}
function setup(clients, a, b) {
  const row = (id, label, value) =>
    `<label>${label}<select id="${id}">${options(clients, value)}</select></label>`;
  const why = (icon, title, text) =>
    `<div class="rlWhy">${ic(icon, 19)}<div><strong>${title}</strong><p>${text}</p></div></div>`;
  return `<div class="rlPanel"><h2>${ic("sliders-horizontal")}${t("选择两款 AI 工具", "Select two AI tools")}</h2>
 <div class="rlFields">${row("rlA", t("首棒与复核", "First and final"), a)}${row("rlB", t("接手工具", "Second tool"), b)}</div>
 <p>${t("请选本机可用的工具。最后回到第一款工具，打开全新会话，检查它能否接上进度。", "Choose tools you can open locally. Finish with a fresh session in the first tool to see what it can recover.")}</p>
 <div class="rlActions">${action("create", t("创建隔离案例", "Create isolated case"), "folder-plus", "primary")}${chip(ic("shield-check", 15) + t("独立 Git 与台账", "Separate Git and records"), "rlPlain")}</div></div>
 <div class="rlPanel"><h2>${ic("list-checks")}${t("如何判断接力成功", "What counts as a handoff")}</h2>
 ${why("users-round", t("每一棒都能追溯到具体会话", "Trace every step to a session"), t("逐次核对授权、认领、规则确认和工作摘要。平台由会话自报。", "Check grants, claims, rule acknowledgments and work logs. Clients report their own platform."))}
 ${why("git-compare-arrows", t("保留前任改动和用户草稿", "Preserve prior edits and the draft"), t("逐个检查点比对文件。新会话还要从记录找回随机接力标记。", "Compare each snapshot. New sessions must recover the random marker from the previous record."))}</div>`;
}
export async function mount(host) {
  if (["D23","D24", "D25", "D26", "D27", "D28"].includes(release) && location.hash.startsWith("#/relay/")) {
    const {mountReport}=await import("./relay-report.js")
    if(host.isConnected) return mountReport(host)
    return
  }
  if (!$("#rlStyle"))
    document.head.insertAdjacentHTML(
      "beforeend",
      '<link id="rlStyle" rel="stylesheet" href="/relay.css">',
    );
  const live = () =>
    host.isConnected && page === "relay" && location.hash === "#/relay";
  const get = (id) =>
    api("relay", id ? { action: "status", id } : { action: "status" });
  host.textContent = t("读取案例…", "Loading cases…");
  let data = await get(history.state?.relayCase),
    creating = !data.case,
    locked = false,
    a = "Codex",
    b = "DeepSeek Harness";
  const q = (sel) => host.querySelector(sel);
  const err = (e) => notify(msg(e));
  function draw() {
    if (!live()) return;
    const c = creating ? null : data.case;
    const reportButton = !["D23","D24", "D25", "D26", "D27", "D28"].includes(release) ? "" : c ?
      action("report",t("查看验证报告","View report"),"file-text","primary") :
      action("sample",t("查看示例报告","Sample report"),"chart-column","soft");
    const top = `<div class="rlLine rlTop"><div><h1>${t("AI 接力验证", "AI relay lab")}</h1><p>${t("用一个双语预约按钮，检验两个 AI 工具能否接着彼此的工作继续。", "Test whether two AI tools can pick up each other’s work on a bilingual booking button.")}</p></div><div class="rlActions">${reportButton}${action("back", t("返回全景台", "Dashboard"), "arrow-left")}</div></div>`;
    const history = !data.case
      ? ""
      : `<div class="rlLine">${creating ? action("cancel", t("返回当前案例", "Back to case"), "arrow-left") : `<select id="rlCases" aria-label="${t("选择案例", "Select case")}">${data.cases.map((x) => `<option value="${esc(x.id)}" ${c.id === x.id ? "selected" : ""}>${esc(x.first)} → ${esc(x.second)} · ${esc(x.id.slice(-8))}</option>`).join("")}</select>${action("new", t("另建案例", "New case"), "plus")}`}</div>`;
    host.innerHTML = `<div id="rl" data-phase="${c?.phase || "setup"}">${top}${history}
 ${c?.phase === "unavailable" ? `<div class="rlPanel"><h2>${t("案例不可用", "Case unavailable")}</h2><p>${t("临时目录可能已清理，或文件无法安全核对。请另建案例。", "The temporary folder may be gone or unsafe to inspect. Create another case.")} · ${esc(c.reason)}</p></div>` : `${route(c?.clients || [a, b, a], c)}<div class="rlCols">${c ? current(c) + evidence(c) : setup(data.clients, a, b)}</div>`}
 <div class="rlLine rlFoot"><span>${ic("test-tube-diagonal", 16)}${t("先看看效果 · 以下体验不计入验证", "Preview only · Separate from case evidence")}</span><div class="rlActions">${btn("example", t("回看历史实测", "Past handoff"), "history", "quiet")}${action("simulate", t("无模型模拟", "Simulate offline"), "play", "quiet")}</div></div>
 <div id="rlResult" role="status"></div></div>`;
    if (q("#rlSession")) q('[data-rl="grant"]').disabled = true;
  }
  async function task(fn) {
    if (locked || !live()) return;
    locked = true;
    host.setAttribute("aria-busy", "true");
    try {
      await fn();
    } catch (e) {
      if (live()) err(e);
    } finally {
      locked = false;
      host.removeAttribute("aria-busy");
    }
  }
  async function reload(id, soft = false) {
    const fresh = await get(id);
    if (!live() || (soft && (dlg.open || creating))) return;
    const changed =
      data.case?.stamp !== fresh.case?.stamp ||
      data.case?.phase !== fresh.case?.phase ||
      data.cases.length !== fresh.cases.length;
    data = fresh;
    if (!soft && data.case) history.replaceState({relayCase:data.case.id},"","#/relay")
    if (!soft || changed) draw();
  }
  host.onchange = (e) => {
    const id = e.target.id;
    if (id === "rlSession") q('[data-rl="grant"]').disabled = !e.target.value;
    if (id === "rlCases") task(() => reload(e.target.value));
    if (["rlA", "rlB"].includes(id)) {
      const prior = [a, b];
      a = q("#rlA").value;
      b = q("#rlB").value;
      if (a === b) {
        if (id === "rlA") b = prior[0];
        else a = prior[1];
      }
      draw();
      q("#" + id).focus({ preventScroll: true });
    }
  };
  function confirm(body, title, description) {
    popup(
      title,
      `<p>${esc(description)}</p><div class="group wrap">${btn("close", t("取消", "Cancel"), "x", "outline")}${action("confirm", title, "check", "primary")}</div>`,
    );
    const ok = dlg.querySelector('[data-rl="confirm"]');
    ok.onclick = () =>
      task(async () => {
        ok.disabled = true;
        try {
          const result = await api("relay", body);
          if (!live()) return;
          data = result;
          history.replaceState({relayCase:data.case.id},"","#/relay");
          creating = false;
          draw();
          if (ok.isConnected) dlg.close();
        } catch (e) {
          if (ok.isConnected) dlg.close();
          await reload(body.id || data.case?.id);
          throw e;
        }
      });
  }
  host.onclick = (e) => {
    const key = e.target.closest("[data-rl]")?.dataset.rl;
    if (!key) return;
    task(async () => {
      const c = data.case;
      if (key === "back") return go("home", "");
      if (key === "report" || key === "sample") {
        // Keep the selected case in this tab, never in a URL or an export.
        const state = c ? {relayCase:c.id} : null
        history.replaceState(state,"","#/relay")
        history.pushState(state,"","#/relay/"+key)
        window.scrollTo(0,0)
        return refresh()
      }
      if (key === "refresh") return reload(c.id);
      if (["new", "cancel"].includes(key)) {
        creating = key === "new";
        draw();
        return;
      }
      if (key === "simulate") {
        const result = q("#rlResult");
        result.textContent = t(
          "正在运行本机无模型模拟…",
          "Running the local simulation…",
        );
        try {
          const r = await api("rehearsal", {});
          result.textContent =
            r.matched &&
            r.models === false &&
            r.status === "review" &&
            r.stages.length === 2
              ? t(
                  "模拟完成 · 两个测试会话已完成一次交接，等待复核。未调用模型，不计入三棒验证。",
                  "Simulation complete. Two test sessions made one handoff and reached review. No model calls or credit toward the three-session case.",
                )
              : t(
                  "模拟结果不完整，请重试。",
                  "Incomplete simulation. Please retry.",
                );
        } catch (e) {
          result.textContent = msg(e);
        }
        return;
      }
      if (key === "create") {
        const title = t("创建隔离案例", "Create isolated case");
        return confirm(
          {
            action: key,
            first: a,
            second: b,
            latest: data.cases[0]?.id || null,
            request: uid(),
          },
          title,
          a +
            " → " +
            b +
            " → " +
            a +
            " · " +
            t(
              "在系统临时目录新建本地 Git 仓库、示例文件、规则和独立台账。不会启动 AI、安装插件或改动正式项目。旧案例保留，系统可能清理临时目录。粘贴到外部工具可能消耗额度。",
              "Creates a new Git repository, sample files, rules and records in system temp. No AI launch, plugin install or real project edit. Earlier cases are kept until the system clears them. Using external clients may cost credits.",
            ),
        );
      }
      if (["grant", "revoke"].includes(key)) {
        const grant = key === "grant",
          session = grant ? q("#rlSession").value : c.grant;
        if (!session) return;
        return confirm(
          {
            action: key,
            id: c.id,
            session,
            rev: c.rev,
            stamp: c.stamp,
            request: uid(),
          },
          grant
            ? t("授权此会话", "Grant access")
            : t("撤回授权", "Revoke access"),
          [
            c.id,
            c.clients[c.index],
            session,
            "T-001 · src",
            grant
              ? t(
                  "仅限本案例。请核对会话编号，授权不会自动认领或启动工具。",
                  "Only this case. Verify the session ID. No automatic claim or launch.",
                )
              : t("取消这次尚未认领的授权。", "Withdraw this unclaimed grant."),
          ].join(" · "),
        );
      }
      if (key === "path" || key === "prompt") {
        const fresh = await get(c.id);
        if (!live()) return;
        if (fresh.case.stamp !== c.stamp) {
          data = fresh;
          draw();
          throw Error("STALE");
        }
        const text =
          key === "path"
            ? c.folder
            : promptFor(c, ["join", "authorize"].includes(c.phase));
        try {
          await navigator.clipboard.writeText(text);
          notify(t("已复制", "Copied"));
        } catch {
          popup(
            t("请手动复制", "Copy manually"),
            `<textarea rows="9" readonly>${esc(text)}</textarea>`,
          );
          dlg.querySelector("textarea").select();
        }
      }
    });
  };
  draw();
  const timer = setInterval(() => {
    if (!live()) {
      clearInterval(timer);
      return;
    }
    if (
      !creating &&
      !document.hidden &&
      !dlg.open &&
      data.case?.folder &&
      q("#rlSession") !== document.activeElement &&
      !q("details[open]") &&
      !["blocked", "review"].includes(data.case.phase)
    )
      task(() => reload(data.case.id, true));
  }, 8000);
}
