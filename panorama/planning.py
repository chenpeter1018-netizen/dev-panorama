"""Local, deterministic project proposals. No filesystem or model access during preview."""

import json
import re
from contextlib import closing

from .store import OWNER, digest, field, now, pack, require, slug

KINDS = ("web", "mini", "saas", "app", "skill", "cli")
OPTIONS = ("data", "accounts", "files", "payment", "notify", "ai")
DELIVERY = {
    "customKind": ("具体形式", "Delivery format"),
    "customLaunch": ("交付说明", "Delivery goal"),
    "customMarket": ("目标地区", "Target region"),
}
CUSTOM = {*DELIVERY, "customOptions"}
FIELDS = {
    *CUSTOM,
    "idea",
    "lang",
    "id",
    "name",
    "kind",
    "audience",
    "vision",
    "flow",
    "launch",
    "market",
    "options",
    "accent",
    "focus",
}


def choose(spec, key, default, values):
    value = spec.get(key, default)
    require(isinstance(value, str) and value in values, "INVALID_FIELD", key)
    return value


def text(spec, key, limit, default=""):
    value = field(spec, key, limit) if key in spec else default
    require(
        not re.search(
            r"(?i)://|(?:[a-z]:[\\/]|\\\\)|(?:^|\s)/(?:home|users|root)/", value
        ),
        "PRIVATE_PLAN",
        key,
    )
    return " ".join(value.split())


def infer(idea, t):
    """Only propose defaults. People can change all of the decisions in the wizard."""

    def has(pattern):
        return bool(re.search(pattern, idea, re.IGNORECASE | re.ASCII))

    kind = next(
        (
            key
            for key, pattern in (
                ("mini", r"小程序|mini[ -]?program"),
                ("skill", r"技能|插件|\bskill\b|plugin"),
                ("cli", r"命令行|\bcli\b"),
                ("saas", r"saas|订阅制|多租户"),
                ("app", r"手机应用|移动应用|桌面|安卓|iOS|\bapp\b|desktop"),
            )
            if has(pattern)
        ),
        "web",
    )
    pet = has(r"宠物|猫咪|狗狗|\bpets?\b")
    if has(r"预约|预订|排班|booking|reservations?|appointment"):
        title = t("宠物预约", "Pet bookings") if pet else t("在线预约", "Booking desk")
        audience = (
            t("宠物主人与门店员工", "Pet owners and shop staff")
            if pet
            else t("顾客与服务人员", "Customers and service staff")
        )
        return (
            kind,
            "booking",
            title,
            audience,
            t(
                "让顾客看清可约时段，让门店减少重复预约。",
                "Help customers find a free slot and staff prevent double bookings.",
            ),
            [
                t("选择服务", "Choose service"),
                t("查看可约时段", "Find an open slot"),
                t("确认预约", "Confirm booking"),
                t("查看或取消", "Review or cancel"),
            ],
        )
    if has(r"商城|网店|电商|商店|购物|订单|shop|ecommerce|storefront"):
        return (
            kind,
            "store",
            t("商品与订单", "Storefront"),
            t("顾客与商家", "Shoppers and sellers"),
            t(
                "让顾客从找到商品到跟踪订单都清楚下一步。",
                "Give shoppers a clear path from discovery to order tracking.",
            ),
            [
                t("浏览商品", "Browse products"),
                t("选择规格", "Pick a variant"),
                t("提交订单", "Place order"),
                t("查看订单", "Track order"),
            ],
        )
    if kind not in ("skill", "cli") and has(
        r"博客|官网|文档|作品集|展示|blog|portfolio|landing page|docs site"
    ):
        return (
            kind,
            "content",
            t("内容展示", "Content site"),
            t("首次访问的读者", "First-time visitors"),
            t(
                "让访客迅速找到有价值的内容和下一步入口。",
                "Help visitors find relevant content and a clear next step.",
            ),
            [
                t("进入首页", "Open home"),
                t("浏览分类", "Browse topics"),
                t("查看详情", "Read details"),
                t("联系或分享", "Contact or share"),
            ],
        )
    if has(r"记账|待办|看板|管理|追踪|记录|tracker|tasks?|inventory|manage"):
        return (
            kind,
            "tracker",
            t("记录助手", "Record keeper"),
            t("记录者与协作者", "Contributors and collaborators"),
            t(
                "让每条记录都有清晰的状态，方便随时找回。",
                "Keep each entry easy to find and its status clear.",
            ),
            [
                t("添加记录", "Add entry"),
                t("查看列表", "List entries"),
                t("筛选与修改", "Filter and edit"),
                t("汇总变化", "Summarize changes"),
            ],
        )
    if kind in ("skill", "cli"):
        title = (
            t("工作流助手", "Workflow assistant")
            if kind == "skill"
            else t("批处理工具", "Batch utility")
        )
        return (
            kind,
            "tool",
            title,
            t("需要重复处理相同工作的用户", "People repeating the same workflow"),
            t(
                "把重复操作整理为一次可预览、可复核的调用。",
                "Turn a repetitive task into one reviewable action.",
            ),
            [
                t("选择输入", "Select input"),
                t("检查参数", "Validate options"),
                t("预览结果", "Preview output"),
                t("确认并导出", "Confirm and export"),
            ],
        )
    topic = re.sub(
        r"^(?:我想|我要|帮我|准备|做|开发|创建|一个|一款|搭建|设计|个|\s|i want to |build |create |a |an )+",
        "",
        idea,
        flags=re.IGNORECASE,
    ).strip("。.!！ ")
    topic = topic[:32] or t("我的新项目", "My project")
    return (
        kind,
        "custom",
        topic,
        t("有这项需求的首批用户", "Early users with this need"),
        t(
            "帮助首批用户完成「" + topic + "」的核心操作，拿到可核对的结果。",
            "Help early users complete the main action in "
            + topic
            + " and check the result.",
        ),
        [
            t("提供输入", "Provide input"),
            t("确认参数", "Check options"),
            t("执行主要操作", "Run action"),
            t("核对结果", "Verify result"),
        ],
    )


def normalize(spec):
    require(isinstance(spec, dict) and spec.keys() <= FIELDS, "BAD_COMMAND")
    lang = choose(spec, "lang", "zh", ("zh", "en"))
    t = lambda z, e: z if lang == "zh" else e
    idea = text(spec, "idea", 400)
    require(len(idea) >= 2, "INVALID_FIELD", "idea")
    guess, profile, title, audience, vision, flow = infer(idea, t)
    kind = choose(spec, "kind", guess, KINDS)
    defaults = {
        "data": profile in ("booking", "store", "tracker")
        or kind == "saas"
        or bool(re.search("数据|保存|database|save", idea, re.IGNORECASE)),
        "accounts": kind == "saas"
        or bool(re.search("登录|账号|会员|login|accounts?", idea, re.IGNORECASE)),
        "files": bool(
            re.search("文件|上传|照片|图片|upload|files?|photos?", idea, re.IGNORECASE)
        ),
        "payment": bool(
            re.search(
                "支付|付费|收款|付款|订阅|payments?|subscription|checkout",
                idea,
                re.IGNORECASE,
            )
        ),
        "notify": bool(
            re.search(
                "通知|短信|邮件|提醒|reminder|notification|sms|e-?mail",
                idea,
                re.IGNORECASE,
            )
        ),
        "ai": bool(
            re.search(r"(?a:\bAI\b|\bLLM\b)|模型|智能体|人工智能", idea, re.IGNORECASE)
        ),
    }
    for option, words in [
        ("data", "数据库|保存|存储"),
        ("accounts", "登录|账号|会员"),
        ("payment", "支付|付费|付款"),
        ("files", "上传|文件"),
        ("notify", "通知|短信"),
        ("ai", "AI|模型"),
    ]:
        if re.search(
            r"(?:无需|不要|不需要|不用|不含|不支持|不做|无)\s*(?:在线)?(?:"
            + words
            + ")",
            idea,
            re.IGNORECASE,
        ):
            defaults[option] = False
    opts = spec.get("options", [k for k, v in defaults.items() if v])
    require(
        isinstance(opts, list)
        and len(opts) <= len(OPTIONS)
        and all(isinstance(v, str) and v in OPTIONS for v in opts)
        and len(opts) == len(set(opts)),
        "INVALID_FIELD",
        "options",
    )
    raw = spec.get("flow", flow)
    require(isinstance(raw, list) and 2 <= len(raw) <= 6, "INVALID_FIELD", "flow")
    steps = [text({"step": v}, "step", 64) for v in raw]
    launch = (
        "public"
        if re.search(
            "公开上线|对外发布|公开发布|public launch|go live", idea, re.IGNORECASE
        )
        else "prototype"
    )
    if re.search("仅内部|内部使用|internal only", idea, re.IGNORECASE):
        launch = "team"
    additions = {key: text(spec, key, 64) for key in DELIVERY if key in spec}
    custom = spec.get("customOptions", [])
    require(isinstance(custom, list) and len(custom) <= 12, "CUSTOM_OPTIONS")
    if custom:
        items = [text({"item": v}, "item", 64) for v in custom]
        require(len({v.casefold() for v in items}) == len(items), "CUSTOM_OPTIONS")
        additions["customOptions"] = items
    if "accent" in spec:
        color = spec["accent"]
        require(
            isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", color),
            "INVALID_FIELD",
        )
        additions["accent"] = color.lower()
    if "focus" in spec:
        focus = spec["focus"]
        require(
            isinstance(focus, dict) and set(focus) == {"title", "accept"},
            "INVALID_FIELD",
        )
        additions["focus"] = {
            "title": text(focus, "title", 120),
            "accept": text(focus, "accept", 500),
        }
    return {
        **additions,
        "idea": idea,
        "lang": lang,
        "kind": kind,
        "name": text(spec, "name", 80, title),
        "id": slug(
            field(spec, "id", 48) if "id" in spec else profile + "-" + digest(idea)[:7]
        ),
        "audience": text(spec, "audience", 120, audience),
        "vision": text(spec, "vision", 300, vision),
        "flow": steps,
        "options": [k for k in OPTIONS if k in opts],
        "launch": choose(spec, "launch", launch, ("prototype", "team", "public")),
        "market": choose(spec, "market", "unsure", ("unsure", "cn", "global")),
    }, profile


def proposal(spec):
    s, profile = normalize(spec)
    t = lambda z, e: z if s["lang"] == "zh" else e
    kind, launch, market, opts = s["kind"], s["launch"], s["market"], s["options"]
    live = launch != "prototype"
    online = kind in ("web", "saas", "mini") or bool(
        {"accounts", "payment", "notify", "ai"} & set(opts)
    )
    client = {
        "web": t(
            "浏览器 · HTML / CSS / JavaScript", "Browser · HTML / CSS / JavaScript"
        ),
        "mini": t(
            "小程序 · 平台原生框架 + TypeScript",
            "Mini program · platform SDK + TypeScript",
        ),
        "saas": t(
            "多用户工作台 · Vue + TypeScript", "Multi-user workspace · Vue + TypeScript"
        ),
        "app": t("客户端 · Flutter / Dart", "Application · Flutter / Dart"),
        "skill": t(
            "宿主工具 · SKILL.md + 可选脚本", "Host tool · SKILL.md + optional scripts"
        ),
        "cli": t("命令行 · Python + argparse", "Terminal · Python + argparse"),
    }[kind]
    parts = [[t("用户入口", "Entry"), client]]
    service = bool({"accounts", "payment", "notify", "ai"} & set(opts)) or (
        online and ("data" in opts or "files" in opts)
    )
    if live and service:
        backend = t(
            "Python / FastAPI 服务，校验输入和访问权限",
            "Python / FastAPI service with input and access checks",
        )
    elif not live and service:
        backend = t(
            "本机模拟接口，先用样例验证流程", "Local mock API with synthetic examples"
        )
    elif kind == "web" and live and not opts:
        backend = t(
            "静态站点，先不单独搭建后端", "Static hosting without a separate API"
        )
    else:
        backend = t(
            "本地处理，按功能拆分输入、处理和输出",
            "Local processing with separate input, action and result modules",
        )
    parts.append([t("业务处理", "Logic"), backend])
    if "data" in opts:
        storage = (
            t(
                "PostgreSQL，规划备份与恢复",
                "PostgreSQL with backup and restore planning",
            )
            if live and service
            else t(
                "本地 SQLite 或平台本地存储，使用样例数据起步",
                "Local SQLite or platform storage with sample data",
            )
        )
    else:
        storage = t(
            "仅保留当前会话数据，暂不建业务数据库",
            "Session state only. No application database planned yet.",
        )
    parts.append([t("数据存放", "Data"), storage])
    if "files" in opts:
        parts.append(
            [
                t("附件", "Files"),
                t(
                    "私有对象存储，按用户限制访问",
                    "Private object storage with per-user access",
                )
                if live and online
                else t(
                    "本地样例目录，限制大小和格式",
                    "Local sample folder with file type and size checks",
                ),
            ]
        )
    checklist = []

    def add(a, b, c, d):
        checklist.append([t(a, b), t(c, d)])

    if not live:
        add(
            "原型环境",
            "Prototype",
            "用样例走通主流程，先不购买域名、服务器或接入真实支付。",
            "Test with sample data. Defer domain, hosting and live payments.",
        )
    elif launch == "team":
        add(
            "内部试用",
            "Internal pilot",
            "列出试用成员、访问边界、测试数据和撤销访问的方法。",
            "List testers, access boundaries, test data and how to revoke access.",
        )
    else:
        add(
            "公开发布",
            "Public release",
            "确认发布主体、支持入口、隐私说明和版本回退方案。",
            "Identify the publisher, support contact, privacy notice and rollback steps.",
        )
    if kind in ("web", "saas") or (kind in ("mini", "app") and service):
        add(
            "域名与托管",
            "Domain and hosting",
            "确认域名归属、HTTPS、托管位置和部署预算。静态站点可先评估静态托管。"
            if live
            else "如果后续上线，再确认域名、HTTPS 与托管方式。",
            "Check domain ownership, HTTPS, hosting location and costs. Consider static hosting for static sites."
            if live
            else "If you go live later, check the domain, HTTPS and hosting options.",
        )
    if kind == "mini":
        add(
            "小程序平台",
            "Mini-program platform",
            "确定目标平台，核对开发者账号、主体、类目、测试工具及接口域名设置。",
            "Choose the platform. Verify publisher account, entity, category, developer tools and request domains.",
        )
    if kind in ("app", "cli", "skill"):
        add(
            "安装与分发",
            "Distribution",
            "列出目标宿主或操作系统，核对所需权限、版本兼容、安装和卸载路径。",
            "List supported hosts or operating systems. Check permissions, versions, install and uninstall paths.",
        )
    if market == "cn" and (online or kind == "app"):
        add(
            "大陆发布前核对",
            "Mainland release checks",
            "向平台和服务商核对网站或应用备案、资质及隐私要求是否适用，记录核对结果。",
            "Check with the platform and host which filing, eligibility and privacy requirements apply before launch.",
        )
    elif market == "global":
        add(
            "海外用户",
            "International users",
            "确定首发国家或地区，核对语言、时区、隐私、数据位置与服务可用性。",
            "Choose initial markets and check language, time zones, privacy, data location and service availability.",
        )
    elif market == "unsure" and (online or live):
        add(
            "发布地区待定",
            "Market undecided",
            "先确定用户地区与托管地区，再向平台核对适用的备案和隐私条件。",
            "Choose user and hosting regions, then verify applicable filing and privacy conditions with the platform.",
        )
    details = {
        "data": (
            "数据与备份",
            "Data and backups",
            "列出必要字段、保留期限和恢复样例。",
            "List essential fields, retention and a recovery example.",
        ),
        "accounts": (
            "账户权限",
            "Accounts",
            "列出访客、成员和管理员可见范围，验证越权操作被拒绝。",
            "Define guest, member and admin access. Check denied actions.",
        ),
        "files": (
            "文件与容量",
            "File capacity",
            "核对文件类型、大小上限、删除与下载权限。",
            "Check types, size limits, deletion and download permissions.",
        ),
        "payment": (
            "支付沙箱",
            "Payment sandbox",
            "核对商户资格、币种、退款与重复回调。先使用模拟订单。",
            "Check merchant eligibility, currencies, refunds and duplicate callbacks with test orders.",
        ),
        "notify": (
            "通知服务",
            "Notifications",
            "选通道与模板，验证授权、退订、限额和失败重试。",
            "Choose channels and templates. Verify consent, opt-out, quotas and retries.",
        ),
        "ai": (
            "模型调用",
            "Model access",
            "确认模型可用区域、费用上限和数据边界。只记录密钥存放位置。",
            "Check model availability, spending limits and data boundaries. Record only the credential location.",
        ),
    }
    for opt in opts:
        add(*details[opt])
    if (
        live
        and "data" not in opts
        and (profile in ("booking", "store", "tracker") or "payment" in opts)
    ):
        add(
            "持久化待确认",
            "Persistence unresolved",
            "当前未选择数据存储。上线前确认业务记录由谁保存，避免刷新后丢失。",
            "Storage is off. Decide who retains business records before release.",
        )
    for key in DELIVERY:
        if key in s:
            checklist.append([t(*DELIVERY[key]), s[key]])
    if "customOptions" in s:
        checklist.append([t("自定义能力", "Custom features"), t("、", ", ").join(s["customOptions"])])
    return assemble(s, profile, t, parts, checklist)


def surfaces(s, t):
    flow = s["flow"]
    tool = s["kind"] in ("skill", "cli")
    first = (
        t(
            "给出示例调用、必填参数和允许的输入范围。",
            "Show an example call, required arguments and input limits.",
        )
        if tool
        else t(
            "展示首要动作和示例，为首次访问提供入口。",
            "Show the main action, an example and a first-visit entry.",
        )
    )
    last = (
        t(
            "返回可复核的输出位置与失败原因。",
            "Return an output location or an actionable error.",
        )
        if tool
        else t(
            "清楚呈现结果、失败原因和返回入口。",
            "Show the outcome, failure details and a way back.",
        )
    )
    specific = [
        (
            r"选择服务|choose service",
            t(
                "展示服务、时长和费用，选择后进入日历。",
                "List services, durations and prices, then open the calendar.",
            ),
        ),
        (
            r"时段|slot",
            t(
                "按日期查看剩余名额，禁用已满时段。",
                "Filter by date and disable unavailable slots.",
            ),
        ),
        (
            r"确认预约|confirm booking",
            t(
                "复核服务和联系方式，提交后显示预约编号。",
                "Review the service and contact details, then show a booking ID.",
            ),
        ),
        (
            r"取消|cancel",
            t(
                "查询预约状态，取消前二次确认并释放名额。",
                "Check status, confirm cancellation and free the slot.",
            ),
        ),
        (
            r"浏览商品|browse products",
            t(
                "展示库存和价格，支持按分类浏览。",
                "Show stock and prices with category filters.",
            ),
        ),
        (
            r"规格|variant",
            t(
                "切换规格并更新库存、单价与数量。",
                "Update stock, price and quantity on selection.",
            ),
        ),
        (
            r"提交订单|place order",
            t(
                "核对明细和金额，拦截重复提交。",
                "Review totals and prevent duplicate submissions.",
            ),
        ),
        (
            r"分类|topics",
            t(
                "提供分类筛选、空结果提示与重置操作。",
                "Filter topics and offer a reset when there are no results.",
            ),
        ),
        (
            r"详情|details",
            t(
                "分段展示正文，提供相关内容或后续入口。",
                "Organize details into sections and suggest a next step.",
            ),
        ),
        (
            r"列表|list entries",
            t(
                "展示状态和更新时间，提供搜索和空列表提示。",
                "Show status and last changes with search and an empty state.",
            ),
        ),
        (
            r"参数|options",
            t(
                "检查格式与必填字段，指出需要修正的输入。",
                "Check fields and formats, flagging invalid inputs.",
            ),
        ),
        (
            r"预览|preview",
            t(
                "展示将要产生的变化，允许无修改退出。",
                "Show proposed changes and allow exit without writing.",
            ),
        ),
    ]
    result = []
    for i, label in enumerate(flow):
        fallback = (
            first
            if i == 0
            else last
            if i == len(flow) - 1
            else t(
                "检查上一步结果，出错时保留输入，完成后进入「" + flow[i + 1] + "」。",
                "Validate previous input, retain it on error and continue to “"
                + flow[i + 1]
                + "”.",
            )
        )
        detail = next(
            (
                value
                for pattern, value in specific
                if re.search(pattern, label, re.IGNORECASE)
            ),
            fallback,
        )
        result.append([label, detail])
    return result


def assemble(s, profile, t, parts, checklist):
    flow = s["flow"]
    rule = t(
        "真实数据、付费服务和对外发布分别确认。",
        "Confirm use of real data, paid services and release separately.",
    )
    rules = [
        t(
            "每次开发先核对范围，获得任务授权并认领后再修改。",
            "Check scope and claim an authorized task before editing.",
        ),
        t(
            "每轮记录执行平台、变更、验证、风险和下一步。",
            "Log platform, changes, checks, risks and next steps each turn.",
        ),
        rule,
    ]
    edge = {
        "booking": t(
            "两个用户同时预约同一时段时，至多一个成功。取消后可重新预约。",
            "Only one user can reserve a given slot. Cancelling frees the slot.",
        ),
        "store": t(
            "重复提交同一订单不重复扣减库存。",
            "Submitting the same order twice does not deduct stock twice.",
        ),
        "tracker": t(
            "修改一条记录后筛选结果与汇总同步更新。",
            "Filters and totals reflect an edited entry.",
        ),
        "content": t(
            "无效链接有返回入口，手机上正文可读。",
            "Broken links have a return path. Text is readable on mobile.",
        ),
        "tool": t(
            "输入不合法时说明原因并保留原文件。",
            "Invalid input reports the cause and leaves originals intact.",
        ),
        "custom": t(
            "输入不完整时指出缺什么，修正后能继续。",
            "Incomplete input shows what is missing and can be corrected.",
        ),
    }[profile]
    phases = [
        t("确定范围", "Scope"),
        t("打通主流程", "Build"),
        t("验证与交付", "Verify"),
    ]

    def task(phase, title, accept):
        return {"phase": phase, "title": title, "accept": accept}

    jobs = [
        task(
            0,
            t("确认首版范围与用户故事", "Define the first user story"),
            t(
                f"用一份示例说明「{s['audience']}」如何完成「{flow[-1]}」，并列出暂缓功能。",
                f"Show how {s['audience']} reach “{flow[-1]}” using one example. List what can wait.",
            ),
        ),
        task(
            0,
            t("核对开发与发布准备项", "Review prerequisites"),
            t(
                "逐项标记已具备、待准备或暂不适用，并注明影响哪一步。",
                "Mark each item ready, pending or inapplicable and explain its impact.",
            ),
        ),
        task(
            1,
            t("搭建入口", "Build entry") + " · " + flow[0],
            t("首次使用者能完成第一步并进入「", "A first-time user can continue to “")
            + flow[1]
            + t("」。", "”."),
        ),
        task(
            1,
            t("实现完整流程", "Connect the flow") + " · " + flow[-1],
            t("用一组样例依次完成", "Follow a sample through")
            + " · "
            + " → ".join(flow),
        ),
    ]
    if s["options"]:
        jobs.append(
            task(
                1,
                t("验证所选能力", "Check selected features")
                + " · "
                + t("、", ", ").join(
                    t(*pair) for k, pair in OPTION_NAMES.items() if k in s["options"]
                ),
                t(
                    "为每项能力各验证一个成功和失败场景，记录结果。",
                    "Record one successful and one failed case for each selected feature.",
                ),
            )
        )
    if s["options"]:
        jobs[-1]["aggregate"] = True
    for feature in s.get("customOptions", []):
        jobs.append(task(
            1,
            t("实现", "Build") + " · " + feature,
            t(f"演示「{feature}」的成功结果，再验证失败时有提示且能重试。",
              f"Demonstrate {feature}, then show the error and retry path."),
        ))
    if "focus" in s:
        focus = s["focus"]
        jobs.append(task(1, focus["title"], focus["accept"]))
    jobs.extend(
        [
            task(2, t("验证异常路径", "Test edge cases"), edge),
            task(
                2,
                {
                    "prototype": t("演示原型并收集反馈", "Demo and collect feedback"),
                    "team": t("组织内部试用", "Run an internal pilot"),
                    "public": t("准备上线评审", "Prepare a release review"),
                }[s["launch"]],
                t(
                    "记录可复现的演示步骤、检查结果与剩余风险，交用户决定。",
                    "Document reproducible demo steps, results and open risks for owner review.",
                ),
            ),
        ]
    )
    for job in jobs:
        field(job, "title", 500)
        field(job, "accept", 800)
    plan = {
        "spec": s,
        "surfaces": surfaces(s, t),
        "architecture": parts,
        "checklist": checklist,
        "rules": rules,
        "phases": phases,
        "tasks": jobs,
    }
    return {"plan": plan, "expected": digest(pack(plan))}


OPTION_NAMES = {
    "data": ("保存数据", "Storage"),
    "accounts": ("登录", "Accounts"),
    "files": ("文件", "Files"),
    "payment": ("支付", "Payments"),
    "notify": ("通知", "Notifications"),
    "ai": ("模型", "AI"),
}


def confirmed_plan(body):
    require(
        isinstance(body, dict) and set(body) == {"spec", "expected", "queue"},
        "BAD_COMMAND",
    )
    preview = proposal(body["spec"])
    require(body["expected"] == preview["expected"], "PLAN_STALE")
    plan = preview["plan"]
    queue = body["queue"]
    require(
        isinstance(queue, list)
        and len(queue) <= len(plan["tasks"])
        and all(type(i) is int and 0 <= i < len(plan["tasks"]) for i in queue)
        and queue == sorted(set(queue)),
        "BAD_COMMAND",
    )
    for n, index in enumerate(queue, 1):
        plan["tasks"][index]["task"] = f"T-{n:03}"
    return plan


def reference_links(urls):
    """Separate reference metadata from model input, plans, and generated documents."""
    from urllib.parse import urlsplit
    from .store import resource

    require(type(urls) is list and len(urls) <= 8, 'REFERENCE_ONLY')
    links = []
    for url in urls:
        require(type(url) is str and len(url) <= 400 and re.fullmatch(
            r'https://(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,63}(?:/[A-Za-z0-9._~/-]*)?', url
        ), 'REFERENCE_ONLY')
        host = urlsplit(url).hostname
        require(not host.endswith(('.internal', '.local', '.localhost', '.lan', '.home', '.corp'))
                and not any(p in ('.','..') for p in urlsplit(url).path.split('/')), 'REFERENCE_ONLY')
        item = dict(name=url[8:].rstrip('/')[:160], env='shared', kind='link', location=url)
        resource(item)
        if item not in links:
            links.append(item)
    return links


def confirm(store, body, source=OWNER):
    plan = confirmed_plan(body)
    return store.create(plan["spec"], source=source, plan=plan)


def seed(db, plan, actor):
    """Called inside the new project's attached-database transaction."""
    db.execute("CREATE TABLE work.plan(id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
    db.execute("INSERT INTO work.plan VALUES(1,?)", (pack(plan),))
    rev = 2

    def record(op, title, tid=None):
        db.execute(
            "INSERT INTO work.events(rev,op,actor,note,created,task) VALUES(?,?,?,?,?,?)",
            (rev, op, actor, title, now(), tid),
        )

    record("plan.confirm", plan["spec"]["name"])
    for job in plan["tasks"]:
        if tid := job.get("task"):
            rev += 1
            db.execute(
                "INSERT INTO work.tasks(id,title,status,position) VALUES(?,?,'queued',?)",
                (tid, job["title"], rev - 2),
            )
            record("task.queue", job["title"], tid)
    return rev


def saved(db):
    if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='plan'"
    ).fetchone():
        return json.loads(
            db.execute("SELECT body FROM plan ORDER BY id DESC LIMIT 1").fetchone()[0]
        )


def read(store, pid):
    store.project(pid)
    with closing(store.open(pid)) as db:
        return saved(db)


def criteria(db, tid=None):
    """The first confirmed criterion stays attached to the execution, even if later plans omit it."""
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='plan'"
    ).fetchone():
        return {}
    query = """
        SELECT json_extract(j.value,'$.task') AS task_id, json_extract(j.value,'$.accept') AS criterion
        FROM plan p, json_each(p.body,'$.tasks') j
        WHERE json_extract(j.value,'$.task') IS NOT NULL
    """
    values = ()
    if tid is not None:
        query += " AND json_extract(j.value,'$.task')=?"
        values = (tid,)
    found = {}
    for task, value in db.execute(query + " ORDER BY p.id", values):
        found.setdefault(task, value)
    return found


def acceptance(db, tid):
    return criteria(db, tid).get(tid)
