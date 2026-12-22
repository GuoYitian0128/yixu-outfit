"""AI 个性化穿搭助手 —— 前端交互原型（Streamlit）

课程项目：基于大语言模型的场景驱动型个性化穿搭推荐智能体
当前阶段（接入算法 V4.0「衣序」）：
    1. 左侧聊天交互区：欢迎语、多轮对话、快捷需求标签，聊天记录保存在 st.session_state 中
    2. 右侧穿搭推荐区：
       - 造型方案：按用户需求检索排序后生成三套造型（单品图片、清单与推荐理由）
       - 服装画册：按匹配度重排的 1000 件单品画册
       - 我的衣橱：上传单品照片 → Qwen-VL 识别 → 确认修改 → 互补单品 / 整套方案
    3. 左侧需求解析接入 Qwen Plus（V4 受控词表），右侧造型由算法 V4.0 的
       jiuxu 评分与角色组合生成

视觉方向：
    - 手账拼贴风 + 低饱和配色（浅灰蓝丹宁细纹背景 + 碎花拼布点缀）
    - 服装图片是核心视觉：统一 3:4 竖版比例，图片完整展示不裁切、不叠加彩色滤镜

后续扩展入口（均集中在下方对应函数内，替换函数实现即可，无需改动页面布局）：
    - 大模型调用：见 modules/requirement_parser.py 与 generate_ai_result()，
      接口凭证只从环境变量或项目根目录 .env 读取，代码中不保存真实 API Key
    - 服装数据：衣序穿搭数据库（data/衣序_穿搭数据库_v2.sqlite），
      加载逻辑见 modules/catalog.py，展示逻辑见 scrapbook.render_catalog()
    - 个性化推荐：算法 V4.0（jiuxu 包），造型组合逻辑见 modules/outfit_builder.py，
      衣橱能力见 modules/wardrobe.py

环境变量（项目根目录 .env）：
    DASHSCOPE_API_KEY        必填，Qwen Plus / Qwen-VL 调用凭证
    DASHSCOPE_BASE_URL       可选，默认百炼 OpenAI 兼容地址
    QWEN_VISION_MODEL        可选，默认 qwen-vl-max

运行方式（在项目根目录 outfit_agent 下执行）：
    python -m streamlit run app.py
"""

import os
import time
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

import streamlit as st


def _bridge_streamlit_secrets() -> None:
    """把 Streamlit 平台 secrets 注入环境变量，供 jiuxu 与需求解析模块读取。"""
    try:
        secrets = dict(st.secrets)
    except Exception:
        return
    for key in ("DASHSCOPE_API_KEY", "DASHSCOPE_BASE_URL", "QWEN_TEXT_MODEL", "QWEN_VISION_MODEL"):
        value = secrets.get(key)
        if value and not os.environ.get(key):
            os.environ[key] = str(value)


_bridge_streamlit_secrets()

from modules.outfit_builder import OutfitError, build_looks
from modules.requirement_parser import (
    RequirementParserError,
    format_requirements,
    parse_requirements,
)

# ============================================================================
# 1. 基础配置与占位文案
# ============================================================================

APP_TITLE = "AI 个性化穿搭助手"
APP_SUBTITLE = "基于场景理解的智能穿搭推荐"

# 项目根目录（app.py 所在文件夹），用于解析数据库与图片缓存路径
PROJECT_ROOT = Path(__file__).resolve().parent

ROLE_USER = "user"
ROLE_ASSISTANT = "assistant"

# 首次打开页面时，AI 助手主动展示的欢迎语
WELCOME_MESSAGE = (
    "你好，我是你的 **AI 穿搭助手**。\n\n"
    "告诉我你的出行场景、目的地与天气、身材特点或风格偏好，"
    "例如：“下周去三亚旅游，微胖梨形身材，想推荐三套适合拍照的穿搭。”\n\n"
    "> 我会通过 **Qwen Plus** 理解你的需求，再用算法 V4.0 从数据库 1000 件单品中"
    "为你生成三套造型方案（含单品图片与推荐理由）。\n"
    "> 也可以在右侧「**我的衣橱**」上传自己的衣服照片，识别确认后获得互补单品与整套搭配。"
)

# 大模型调用失败时的说明模板（原因来自接口层，不会包含任何密钥）
LLM_ERROR_TEMPLATE = (
    "**大模型调用失败，暂未生成解析结果**\n\n"
    "原因：{reason}\n\n"
    "请确认项目根目录 `.env` 中已配置有效的 `DASHSCOPE_API_KEY`"
    "（可参考 `.env.example`，不要把真实 Key 写入代码），并检查网络后重试。"
)

# 输入框提示文字
INPUT_PLACEHOLDER = "请输入你的穿搭需求，例如：下周去三亚旅游，梨形身材，推荐适合拍照的穿搭。"

# 快捷灵感：(标签文字, 点击后填入输入框的完整示例，用户可继续编辑)
QUICK_PROMPTS: list[tuple[str, str]] = [
    ("三亚度假拍照", "下周去三亚旅游，微胖梨形身材，希望推荐三套适合拍照的穿搭。"),
    ("日常通勤", "我是小个子，想要三套适合日常通勤、简约得体的穿搭。"),
    ("周末看展", "周末去看展，想要有设计感但不夸张的穿搭，推荐三套。"),
    ("雨天出行", "明天下雨降温，想要三套兼顾防雨与保暖的通勤穿搭。"),
    ("约会晚餐", "周末晚上去餐厅约会，想要三套温柔得体、拍照好看的穿搭。"),
]

# AI 回复后的快捷追问：(按钮文案, 携带上一轮上下文的追加指令)
FOLLOWUP_PROMPTS: list[tuple[str, str]] = [
    ("换一套", "换一套不同的搭配，尽量避开上一轮已展示的单品"),
    ("更正式一点", "在上一轮基础上整体更正式一点，适合正式场合"),
    ("更休闲一点", "在上一轮基础上整体更休闲一点，更轻松随意"),
    ("换一双鞋", "换一双鞋搭配；若目录没有鞋类单品，请给出更适合换鞋搭配的服装组合"),
    ("预算低一点", "预算低一点，优先选择更平价的搭配"),
    ("解释一下理由", "解释一下上一轮三套造型的推荐理由"),
]

# 追问按钮 → 现有结构化需求字段的前端适配映射（不新增后端字段）
FOLLOWUP_CONSTRAINTS: dict[str, dict[str, Any]] = {
    "换一套": {"text": "换一套不同的搭配组合，尽量避开上一轮已展示的单品"},
    "更正式一点": {"text": "整体更正式一点，适合正式场合", "styles": ["正式"]},
    "更休闲一点": {"text": "整体更休闲一点，更轻松随意", "styles": ["休闲"]},
    "换一双鞋": {"text": "便于换一双鞋搭配，调整下装与整体风格；当前目录不含鞋类单品"},
    "预算低一点": {"text": "预算低一点，优先选择更平价的搭配"},
    "解释一下理由": {"text": "解释上一轮三套造型的推荐理由"},
}

# 补充条件 → 现有需求字段的适配映射
WEATHER_FIELD_MAP: dict[str, tuple[str | None, list[str]]] = {
    "炎热": ("夏季", ["轻薄透气"]),
    "凉爽": ("春秋", ["适中厚度"]),
    "寒冷": ("冬季", ["保暖"]),
    "下雨": (None, ["防雨"]),
}
EXCLUDE_CATEGORY_MAP: dict[str, list[str]] = {
    "不要短裙": ["短裤", "半身裙"],
}

# 页面样式：主要通过 CSS 调整视觉，不改变 Streamlit 组件本身的行为。
# 配色全部来自统一的莫兰迪中性色体系，避免大面积彩色、渐变与阴影。
CUSTOM_CSS = """:root{--bg:#f4f1ec;--card:#fffdfa;--muted-bg:#f0ede7;--line:#e6dfd5;--ink:#252923;--text-2:#827d73;--accent:#9a765d}
.block-container{max-width:1480px;padding:2rem 3rem 3rem!important}[data-testid="stHeader"]{background:transparent}[data-testid="stToolbar"]{visibility:hidden}#MainMenu,footer{visibility:hidden}
.stApp,.stApp p,.stApp input,.stApp button{font-family:"Inter","PingFang SC","Microsoft YaHei UI","Microsoft YaHei",sans-serif}.stApp{background:radial-gradient(ellipse at 84% 2%,#e8dfd2 0,transparent 31%),var(--bg);color:var(--ink)}
.hero{position:relative;padding:1.35rem 1.6rem 1.45rem;margin:0 0 1.65rem;background:#fbf9f5;border:1px solid var(--line);border-radius:4px}.hero:after{content:"STYLE / 01";position:absolute;right:1.6rem;bottom:1.5rem;font-family:Georgia,serif;font-size:.68rem;letter-spacing:.22em;color:#a58f7b}.hero-kicker{font:.68rem Georgia,serif;letter-spacing:.22em;color:var(--accent);margin-bottom:.7rem}.hero-title{font-family:"Noto Serif SC","Songti SC",serif;font-size:2.2rem;font-weight:500;letter-spacing:.08em;line-height:1.35;margin:0 0 .25rem}.hero-subtitle{font-size:.87rem;color:var(--text-2);letter-spacing:.14em}
.panel-head{display:flex;align-items:baseline;gap:.65rem;margin:.2rem 0 .95rem;padding-bottom:.75rem;border-bottom:1px solid var(--line)}.panel-title{font-size:1.02rem;font-weight:650;letter-spacing:.08em}.panel-en{font:italic .8rem Georgia,serif;color:var(--accent)}
.st-key-chat_history{background:#fbf9f5;border:1px solid var(--line);border-radius:5px;padding:1rem 1.05rem}.stChatMessage{padding:.7rem .15rem;gap:.7rem}.stChatMessage:has([data-testid="stChatMessageAvatarUser"]){background:#eee8df!important;border:1px solid #e7ded3;padding:.8rem 1rem;width:fit-content;max-width:100%;border-radius:4px}.stChatMessage [data-testid="stChatMessageAvatarUser"],.stChatMessage [data-testid="stChatMessageAvatarAssistant"]{background:#e8dfd2!important;color:#755d49!important}.stChatMessage [data-testid="stChatMessageContent"] .stMarkdown{max-width:36rem}.stChatMessage [data-testid="stChatMessageContent"] p{font-size:.9rem;line-height:1.85;color:var(--ink)}.stChatMessage blockquote{border-left:2px solid #cbb8a4;background:#f3efe9;padding:.45rem .75rem;margin-top:.6rem}.stChatMessage blockquote p{font-size:.78rem!important;color:var(--text-2)!important}
.quick-label{font-size:.72rem;letter-spacing:.14em;color:var(--text-2);margin:.3rem 0}.st-key-quick_prompt_bar button{background:#fbf9f5;border:1px solid var(--line);border-radius:2rem;color:#62594f;font-size:.75rem;min-height:2rem}.st-key-quick_prompt_bar button:hover{background:#e9dfd3;border-color:#c9b8a6;color:#342d26}
[data-testid="stTextInput"] [data-baseweb="input"]{background:#fffdfa!important;border:1px solid #d9cfc2;border-radius:3px;box-shadow:none}[data-testid="stTextInput"] [data-baseweb="input"]:focus-within{border-color:#9a765d;box-shadow:0 0 0 2px #9a765d20}[data-testid="stTextInput"] input{background:transparent!important;color:var(--ink)!important;font-size:.86rem;padding:.65rem .8rem}[data-testid="stFormSubmitButton"] button{background:#292d27;border:1px solid #292d27;border-radius:3px;min-height:2.35rem;font-size:.82rem;letter-spacing:.08em}[data-testid="stFormSubmitButton"] button:hover{background:#51473c;border-color:#51473c}[data-testid="stCaptionContainer"]{color:var(--text-2);font-size:.74rem}
[data-testid="stAlert"],[data-testid="stAlertContainer"]{background:#f0ede7!important;border:1px solid var(--line)!important;border-radius:3px!important;color:#5c564e!important}
[class*="st-key-rec_card_"]{background:#fbf9f5!important;border:1px solid var(--line)!important;border-radius:3px!important;padding:.65rem!important;box-shadow:0 8px 24px #3a30220b!important;transition:transform .2s ease,box-shadow .2s ease}[class*="st-key-rec_card_"]:hover{transform:translateY(-4px);box-shadow:0 14px 30px #3a30221a!important}[class*="st-key-rec_card_"] img{display:block;width:100%;aspect-ratio:3/4;object-fit:cover;border-radius:2px}
.image-placeholder{position:relative;width:100%;aspect-ratio:3/4;border:1px solid #e1d8cc;border-radius:2px;background:linear-gradient(145deg,#ece6dc,#dcd2c5 54%,#eee9e1);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.5rem;text-align:center;padding:.75rem;overflow:hidden}.image-placeholder:before{content:"";position:absolute;width:58%;height:72%;border:1px solid #b7a69270;border-radius:48% 48% 3px 3px;top:11%;left:21%;background:linear-gradient(160deg,#f3eee7a8,#c8b8a570);box-shadow:0 0 0 9px #f5f0e94c}.image-placeholder:after{content:"";position:absolute;inset:8%;border:1px solid #ffffff55;pointer-events:none}.image-placeholder .ph-mark,.image-placeholder .ph-title,.image-placeholder .ph-note{position:relative;z-index:1;text-shadow:0 1px #eee8}.image-placeholder .ph-mark{font:.63rem Georgia,serif;letter-spacing:.25em;color:#8e7258;margin-top:auto}.image-placeholder .ph-title{font:500 .88rem "Noto Serif SC","Songti SC",serif;letter-spacing:.12em;color:#4b433a}.image-placeholder .ph-note{font-size:.68rem;color:#766d62;margin-bottom:auto}
.rec-info{padding:.45rem .18rem .2rem}.rec-index{font:.69rem Georgia,serif;letter-spacing:.2em;color:var(--accent)}.rec-title{margin-top:.3rem;font-family:"Noto Serif SC","Songti SC",serif;font-size:1rem;font-weight:600;letter-spacing:.04em;color:var(--ink)}.rec-style{margin-top:.35rem;font-size:.72rem;line-height:1.6;color:var(--text-2)}.rec-reason{margin-top:.6rem;padding-top:.55rem;border-top:1px solid var(--line);font-size:.78rem;line-height:1.72;color:#514b42}
@media(max-width:1280px){.block-container{padding-left:1.8rem!important;padding-right:1.8rem!important}}@media(max-width:1024px){[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-chat_history){flex-wrap:wrap!important}[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-chat_history)>[data-testid="stColumn"]{flex:1 1 100%!important;width:100%!important;max-width:100%!important}}@media(max-width:900px){.block-container{padding:1.2rem 1rem 1.8rem!important}.hero-title{font-size:1.65rem}.hero{padding:1.2rem}.hero:after{display:none}}@media(max-width:640px){[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-rec_card_1){flex-wrap:wrap!important}[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-rec_card_1)>[data-testid="stColumn"]{flex:1 1 100%!important;width:100%!important;max-width:100%!important}}
</style>"""


# ============================================================================
# 2. 聊天记录相关函数
# ============================================================================

def init_chat_history() -> None:
    """初始化聊天记录。

    仅在当前会话第一次运行时写入欢迎语；之后页面因交互重新运行时，
    st.session_state.messages 已存在，历史消息不会被重置或丢失。
    """
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {"role": ROLE_ASSISTANT, "content": WELCOME_MESSAGE},
        ]


def _now_hm() -> str:
    return datetime.now().strftime("%H:%M")


def _shorten(text: Any, limit: int = 86) -> str:
    cleaned = " ".join(str(text or "").split())
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def _note_meta_html(message: dict[str, Any]) -> str:
    chips = []
    for value in message.get("conditions") or []:
        chips.append(f'<span class="journal-chip">{escape(str(value), quote=True)}</span>')
    for ref in message.get("refs") or []:
        chips.append(
            f'<span class="journal-chip-alt">{escape(str(ref.get("id", "")), quote=True)}</span>'
        )
    if not chips:
        return ""
    return f'<div class="journal-note-meta">{"".join(chips)}</div>'


def render_chat_history() -> None:
    """左侧手账笔记流：欢迎语、用户需求便签、AI 回复摘要便签，支持滚动。"""
    for idx, message in enumerate(st.session_state.messages):
        kind = message.get("kind")
        if not kind:
            kind = "welcome" if idx == 0 else "user" if message["role"] == ROLE_USER else "ai"
        head = {
            "welcome": "✿ 穿搭手账 · 欢迎",
            "user": "✎ 我的需求",
            "ai": "✿ AI 回复摘要",
        }.get(kind, "✿ 穿搭手账")
        with st.container(key=f"note_{kind}_{idx}", border=False):
            st.markdown(
                f'<div class="journal-note-head"><span>{head}</span>'
                f'<span>{escape(str(message.get("time", "")), quote=True)}</span></div>',
                unsafe_allow_html=True,
            )
            st.markdown(message["content"])
            meta_html = _note_meta_html(message)
            if meta_html:
                st.markdown(meta_html, unsafe_allow_html=True)


def _append_unique(target: dict[str, Any], key: str, values: list[str]) -> None:
    """向结构化需求的现有数组字段追加内容，字段类型异常时安全跳过。"""
    if not values:
        return
    try:
        current = target.get(key)
        if not isinstance(current, list):
            current = []
        for value in values:
            text = str(value).strip()
            if text and text not in current:
                current.append(text)
        target[key] = current
    except Exception:
        pass


def _temperature_hints(temperature: int | None) -> tuple[str | None, list[str]]:
    """把温度滑杆值映射到现有 season / functional_requirements 字段。"""
    if temperature is None:
        return None, []
    if temperature <= 5:
        return "冬季", ["保暖"]
    if temperature <= 15:
        return "春秋", ["保暖", "适中厚度"]
    if temperature <= 24:
        return "春秋", ["适中厚度"]
    if temperature <= 30:
        return "夏季", ["轻薄透气"]
    return "夏季", ["轻薄透气", "防晒"]


def _compose_request_text(
    user_input: str,
    conditions: dict[str, list[str]] | None = None,
    reference_items: list[dict[str, Any]] | None = None,
    followup: str | None = None,
    context: dict[str, Any] | None = None,
    temperature: int | None = None,
    locks: list[dict[str, Any]] | None = None,
    extra_constraints: list[str] | None = None,
) -> str:
    """把补充条件、温度、参考单品、锁定单品、追问与上下文序列化进现有 Qwen Plus 请求文本。"""
    parts = [str(user_input or "").strip()]
    cond_lines = [
        f"{group}：{'、'.join(values)}"
        for group, values in (conditions or {}).items()
        if values
    ]
    if temperature is not None:
        from scrapbook import temperature_label

        cond_lines.insert(0, f"温度：{temperature_label(temperature)}")
    if cond_lines:
        parts.append("【补充条件】" + "；".join(cond_lines))

    refs_text = "；".join(
        f"{ref.get('id', '')}（{str(ref.get('description', '')).strip()}）"
        for ref in (reference_items or [])
        if ref.get("id")
    )
    if refs_text:
        parts.append(f"【已选参考单品，请围绕这些单品搭配或作为约束】{refs_text}")

    locks_text = "；".join(
        f"{lock.get('id', '')}（{_shorten(lock.get('description', ''), 80)}）"
        for lock in (locks or [])
        if lock.get("id")
    )
    if locks_text:
        parts.append(f"【锁定单品，本轮必须保留不可替换】{locks_text}")

    if extra_constraints:
        clean = [str(c).strip() for c in extra_constraints if str(c).strip()]
        if clean:
            parts.append("【方案调整约束】" + "；".join(clean[-6:]))

    if followup and context:
        prev_query = _shorten(context.get("query", ""), 120)
        prev_titles = " / ".join(
            str(look.get("title", "")) for look in (context.get("looks") or [])[:3]
        )
        ctx_line = f"【上一轮上下文】原始需求：{prev_query}"
        if prev_titles:
            ctx_line += f"；上一轮造型：{prev_titles}"
        parts.append(ctx_line)
        parts.append(f"【本轮调整：{followup}】{FOLLOWUP_PROMPTS_MAP.get(followup, followup)}")

    return "\n\n".join(p for p in parts if p)


FOLLOWUP_PROMPTS_MAP = {label: instruction for label, instruction in FOLLOWUP_PROMPTS}


def _adapt_retrieval_requirements(
    requirements: dict[str, Any],
    conditions: dict[str, list[str]] | None = None,
    reference_items: list[dict[str, Any]] | None = None,
    followup: str | None = None,
    temperature: int | None = None,
    locks: list[dict[str, Any]] | None = None,
    extra_reasons: list[str] | None = None,
) -> dict[str, Any]:
    """前端适配层：把温度 / 补充条件 / 参考单品 / 锁定单品 / 反馈原因映射到检索算法已有字段。"""
    ctx = dict(requirements or {})
    conds = conditions or {}

    season, funcs = _temperature_hints(temperature)
    if season and not ctx.get("season"):
        ctx["season"] = season
    _append_unique(ctx, "functional_requirements", funcs)

    for weather in conds.get("天气/温度") or []:
        season, funcs = WEATHER_FIELD_MAP.get(weather, (None, []))
        if season and not ctx.get("season"):
            ctx["season"] = season
        _append_unique(ctx, "functional_requirements", funcs)

    _append_unique(ctx, "occasion", list(conds.get("场合") or []))
    _append_unique(ctx, "style_preferences", list(conds.get("风格偏好") or []))

    exclude_list = list(conds.get("排除项") or [])
    negatives = [
        f"排除：{item}" if item.startswith("不要") else f"排除：不要{item}"
        for item in exclude_list
    ]
    _append_unique(ctx, "inferred_requirements", negatives)
    for word, categories in EXCLUDE_CATEGORY_MAP.items():
        if word in exclude_list:
            _append_unique(ctx, "excluded_categories", categories)

    ref_lines = [
        f"与已选参考单品 {ref.get('id', '')} 搭配协调：{str(ref.get('description', '')).strip()}"
        for ref in (reference_items or [])
        if ref.get("id")
    ]
    _append_unique(ctx, "inferred_requirements", ref_lines)

    if locks:
        _append_unique(
            ctx,
            "inferred_requirements",
            [
                f"锁定单品必须保留：{lock.get('id', '')} {_shorten(lock.get('description', ''), 80)}"
                for lock in locks
                if lock.get("id")
            ],
        )
    if extra_reasons:
        _append_unique(
            ctx,
            "inferred_requirements",
            [str(reason).strip() for reason in extra_reasons if str(reason).strip()],
        )

    constraint = FOLLOWUP_CONSTRAINTS.get(followup or "")
    if constraint:
        _append_unique(ctx, "explicit_requirements", [constraint["text"]])
        if constraint.get("styles"):
            _append_unique(ctx, "style_preferences", constraint["styles"])
        if constraint.get("occasions"):
            _append_unique(ctx, "occasion", constraint["occasions"])
    return ctx


def _build_looks_excluding(
    requirements: dict[str, Any],
    exclude_ids: set[str] | None = None,
    count: int = 3,
) -> list[dict[str, Any]]:
    """前端适配层：复用现有 build_looks，仅在检索结果上排除上一轮已用单品。"""
    if not exclude_ids:
        return build_looks(requirements, count=count)
    import modules.outfit_builder as builder

    original_recommend = builder.recommend

    def _filtered_recommend(req, features, top_k=100):
        result = original_recommend(req, features, top_k=top_k)
        if isinstance(result, dict):
            result = dict(result)
            result["recommendations"] = [
                rec for rec in (result.get("recommendations") or [])
                if str(rec.get("id")) not in exclude_ids
            ]
        return result

    builder.recommend = _filtered_recommend
    try:
        return builder.build_looks(requirements, count=count)
    finally:
        builder.recommend = original_recommend


def _summarize_ai_reply(
    requirements: dict[str, Any] | None,
    looks: list[dict[str, Any]] | None,
    raw_reply: str,
    followup: str | None = None,
) -> str:
    """把大模型解析结果压成左侧手账便签里的简短摘要（完整方案在右侧）。"""
    if requirements is None:
        return "**本次未能完成解析**\n\n" + _shorten(raw_reply, 180)

    chips: list[str] = []
    for key in ("destination", "season"):
        value = requirements.get(key)
        if isinstance(value, str) and value.strip():
            chips.append(value.strip())
    for key in ("occasion", "style_preferences", "functional_requirements"):
        values = requirements.get(key) or []
        if isinstance(values, list):
            chips.extend(str(v).strip() for v in values if str(v).strip())
    chips = list(dict.fromkeys(chips))[:6]

    lines = []
    if followup:
        lines.append(f"已结合上一轮上下文完成「{followup}」调整。")
    lines.append("**Qwen Plus 已解析需求，右侧画册与 3 套造型已更新。**")
    if chips:
        lines.append("关键词：" + " · ".join(chips))
    if looks:
        limit = 92 if followup == "解释一下理由" else 52
        lines.append(
            "\n".join(
                f"- LOOK {i:02d} {look.get('title', '')}：{_shorten(look.get('reason', ''), limit)}"
                for i, look in enumerate(looks[:3], 1)
            )
        )
    return "\n\n".join(lines)


def handle_user_input(raw_input: str, followup: str | None = None) -> tuple[bool, str]:
    """处理一次咨询提交，统一联动左侧笔记流与右侧画册 / 造型方案。"""
    from scrapbook import (
        apply_locks_to_looks,
        locked_item_list,
        selected_condition_labels,
        selected_conditions,
        selected_temperature,
        sort_catalog_by_requirement,
    )

    conditions = selected_conditions()
    temperature = selected_temperature()
    condition_labels = selected_condition_labels()
    reference_items = list(st.session_state.get("selected_reference_items") or [])
    locks = locked_item_list()
    extra_constraints = list(st.session_state.get("look_extra_constraints") or [])
    context = st.session_state.get("consult_last_context") if followup else None

    if followup:
        user_input = FOLLOWUP_PROMPTS_MAP.get(followup, followup)
    else:
        user_input = str(raw_input or "").strip()
        if not user_input and (reference_items or condition_labels):
            parts = ["以已选参考单品为核心，结合补充条件推荐三套穿搭"]
            if reference_items:
                parts.append("参考单品：" + "、".join(str(r.get("id", "")) for r in reference_items))
            user_input = "；".join(parts)
        if not user_input:
            return False, "请先输入你的穿搭需求，或选择参考单品 / 补充条件后再发送。"

    # 1) 记录用户手账便签
    st.session_state.messages.append(
        {
            "role": ROLE_USER,
            "kind": "user",
            "content": user_input,
            "conditions": condition_labels,
            "refs": reference_items,
            "time": _now_hm(),
        }
    )

    # 2) 解析需求 -> 检索排序 -> 组合三套造型（带入条件、参考单品、追问上下文）
    exclude_ids: set[str] = set()
    if followup in ("换一套", "换一双鞋") and context:
        for look in context.get("looks") or []:
            for item in look.get("items") or []:
                if item.get("id"):
                    exclude_ids.add(str(item["id"]))

    with st.spinner("正在按需求重排画册…"):
        raw_reply, requirements, looks, retrieval_requirements = generate_ai_result(
            user_input,
            reference_items=reference_items,
            conditions=conditions,
            followup=followup,
            context=context,
            exclude_ids=exclude_ids,
            temperature=temperature,
            locks=locks,
            extra_constraints=extra_constraints,
            extra_reasons=[f"延续上一轮方案约束：{c}" for c in extra_constraints[-3:]],
        )

    # 「解释一下理由」保留上一轮已展示的方案，仅补充解释与画册状态更新
    if followup == "解释一下理由" and context and context.get("looks"):
        looks = context["looks"]
    elif looks:
        looks = apply_locks_to_looks(looks, locks)

    summary = _summarize_ai_reply(requirements, looks, raw_reply, followup)
    st.session_state.messages.append(
        {"role": ROLE_ASSISTANT, "kind": "ai", "content": summary, "time": _now_hm()}
    )

    # 3) 推荐成功时更新右侧三套造型；失败时保留上一次结果（或原画册）
    if looks and requirements is not None:
        st.session_state["looks"] = looks
        st.session_state["looks_requirements"] = retrieval_requirements
        st.session_state["look_extra_constraints"] = []

    # 4) 需求解析成功后，按检索排序结果重排右侧服装画册并回到第 1 页；成功生成方案时自动切到「造型方案」
    if requirements is not None:
        catalog_query = (
            f"{followup}：{context.get('query', followup)}" if followup else user_input
        )
        sort_catalog_by_requirement(catalog_query, retrieval_requirements)
        st.session_state["right_view"] = "looks" if looks else "catalog"

    st.session_state["consult_last_context"] = {
        "query": user_input,
        "requirements": requirements,
        "retrieval_requirements": retrieval_requirements,
        "looks": looks or st.session_state.get("looks"),
        "reply": summary,
    }
    return True, ""


def queue_followup(label: str, prompt: str) -> None:
    """点击快捷追问：携带标签与指令进入统一的生成流程。"""
    st.session_state["consult_pending"] = {"text": prompt, "followup": label}
    st.session_state["consult_generating"] = True


def render_quick_prompts(disabled: bool = False) -> None:
    """展示快捷灵感胶囊；点击后填入输入框，不直接发送，保持可编辑。"""
    for row_start in range(0, len(QUICK_PROMPTS), 3):
        row = QUICK_PROMPTS[row_start : row_start + 3]
        cols = st.columns(len(row), gap="small")
        for offset, (label, prompt) in enumerate(row):
            with cols[offset]:
                if st.button(
                    label,
                    key=f"quick_prompt_{row_start + offset}",
                    disabled=disabled,
                    help="填入输入框后可继续编辑",
                    width="stretch",
                ):
                    st.session_state["consult_draft"] = prompt
                    st.rerun()


# ============================================================================
# 3. AI 回复与造型生成（Qwen Plus 需求解析 + 成员 B 检索排序）
# ============================================================================

def _with_reference_context(
    requirements: dict[str, Any],
    reference_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """兼容旧调用：仅把已选参考单品并入检索需求。"""
    return _adapt_retrieval_requirements(requirements, reference_items=reference_items)


def generate_ai_result(
    user_input: str,
    reference_items: list[dict[str, Any]] | None = None,
    conditions: dict[str, list[str]] | None = None,
    followup: str | None = None,
    context: dict[str, Any] | None = None,
    exclude_ids: set[str] | None = None,
    temperature: int | None = None,
    locks: list[dict[str, Any]] | None = None,
    extra_constraints: list[str] | None = None,
    extra_reasons: list[str] | None = None,
) -> tuple[str, dict[str, Any] | None, list[dict[str, Any]] | None, dict[str, Any] | None]:
    """完成一次完整推理：需求解析 → 检索排序 → 组合三套造型。

    温度、补充条件、参考单品、锁定单品、方案调整约束、追问与上下文全部序列化进现有
    ``parse_requirements(user_input)`` 文本，以及现有结构化需求字段；不发明任何后端字段。
    """
    parse_input = _compose_request_text(
        user_input,
        conditions,
        reference_items,
        followup,
        context,
        temperature,
        locks=locks,
        extra_constraints=extra_constraints,
    )
    try:
        requirements = parse_requirements(parse_input)
    except RequirementParserError as exc:
        return LLM_ERROR_TEMPLATE.format(reason=exc), None, None, None
    except Exception as exc:  # 兜底：避免未预期异常中断整页交互
        return (
            LLM_ERROR_TEMPLATE.format(reason=f"调用过程中发生未预期错误（{type(exc).__name__}）"),
            None,
            None,
            None,
        )

    reply = format_requirements(requirements)
    retrieval_requirements = _adapt_retrieval_requirements(
        requirements,
        conditions,
        reference_items,
        followup,
        temperature,
        locks=locks,
        extra_reasons=extra_reasons,
    )

    try:
        looks = _build_looks_excluding(retrieval_requirements, exclude_ids=exclude_ids, count=3)
    except OutfitError as exc:
        reply += f"\n\n> 造型推荐暂未生成：{exc}"
        looks = None
    except Exception as exc:  # 兜底：造型生成异常不影响左侧解析结果展示
        reply += f"\n\n> 造型推荐暂未生成（{type(exc).__name__}）。"
        looks = None

    return reply, requirements, looks, retrieval_requirements


# ============================================================================
# 3.5 造型方案局部交互适配层（换一个 / 锁定 / 再生成 / 反馈原因）
#     所有新增约束仍通过现有 Qwen Plus 解析与检索排序字段传递，不改动后端契约
# ============================================================================

def _append_look_constraint(text: str) -> None:
    """把局部操作写进左侧下一轮请求的共享约束（最多保留 6 条）。"""
    constraints = list(st.session_state.get("look_extra_constraints") or [])
    clean = str(text or "").strip()
    if clean and clean not in constraints:
        constraints.append(clean)
    st.session_state["look_extra_constraints"] = constraints[-6:]


def _set_plan_notice(look_idx: int, text: str | None) -> None:
    notices = dict(st.session_state.get("look_plan_notice") or {})
    if text:
        notices[int(look_idx)] = text
    else:
        notices.pop(int(look_idx), None)
    st.session_state["look_plan_notice"] = notices


def _look_action_context() -> dict[str, Any]:
    from scrapbook import locked_item_list, selected_conditions, selected_temperature

    ctx = st.session_state.get("consult_last_context") or {}
    return {
        "query": ctx.get("query")
        or (st.session_state.get("catalog_sort") or {}).get("query")
        or "",
        "requirements": st.session_state.get("looks_requirements")
        or ctx.get("retrieval_requirements")
        or {},
        "conditions": selected_conditions(),
        "temperature": selected_temperature(),
        "reference_items": list(st.session_state.get("selected_reference_items") or []),
        "locks": locked_item_list(),
        "last_context": ctx,
    }


def _look_item_ids(look: dict[str, Any]) -> set[str]:
    return {str(it.get("id", "")) for it in (look.get("items") or []) if it.get("id")}


def _pick_similar_item(look: dict[str, Any], slot_idx: int, exclude_extra=None) -> dict[str, Any] | None:
    """前端兜底：从当前排序画册中选择同角色、匹配分最高的未使用单品。"""
    from modules.outfit_builder import ROLE_LABELS, classify_role
    from scrapbook import _catalog_index, _enrich_item_ref, _feature_meta

    items = list(look.get("items") or [])
    if not 0 <= slot_idx < len(items):
        return None
    current = items[slot_idx]
    by_id, base_items = _catalog_index()
    meta = _feature_meta()
    sort_info = st.session_state.get("catalog_sort") or {}
    ranked = sort_info.get("items") or base_items
    current_id = str(current.get("id", ""))
    blocked = _look_item_ids(look) | set(exclude_extra or [])
    for lock in (st.session_state.get("look_locks") or {}).values():
        if isinstance(lock, dict) and lock.get("id"):
            blocked.add(str(lock["id"]))
    cur_meta = meta.get(current_id) or {}
    target_role = (
        classify_role(cur_meta.get("categories") or [])
        if cur_meta.get("categories")
        else None
    )
    if not target_role:
        target_role = current.get("role") or None
    scored = []
    for rank, raw in enumerate(ranked):
        cid = str(raw.get("id", ""))
        if not cid or cid in blocked:
            continue
        m = meta.get(cid) or {}
        role = classify_role(m.get("categories") or []) if m.get("categories") else None
        try:
            score = float(raw.get("matchScore") or 0.0)
        except (TypeError, ValueError):
            score = 0.0
        role_bonus = 2.0 if (target_role and role == target_role) else 0.0
        scored.append((role_bonus, score, -rank, raw, m, role))
    if not scored:
        return None
    scored.sort(key=lambda row: (row[0], row[1], row[2]), reverse=True)
    _, score, _, raw, m, role = scored[0]
    candidate = _enrich_item_ref(raw, by_id, m)
    if role:
        candidate["role"] = role
        candidate["role_label"] = ROLE_LABELS.get(role, candidate.get("role_label", ""))
    candidate["category_text"] = " / ".join(str(c) for c in (m.get("categories") or []))
    candidate["score"] = score or float(candidate.get("score") or 0.0)
    return candidate


def swap_look_item(look_idx, slot_idx, start=False) -> None:
    """单品级「换一个」：只替换该槽位，前端兜底选相近单品，不整页转圈。"""
    from scrapbook import look_lock_key

    look_idx, slot_idx = int(look_idx), int(slot_idx)
    if start:
        st.session_state["look_swap_loading"] = (look_idx, slot_idx)
        st.session_state["look_swap_loading_at"] = time.monotonic()
        st.rerun()
        return
    st.session_state.pop("look_swap_loading", None)
    st.session_state.pop("look_swap_loading_at", None)
    looks = list(st.session_state.get("looks") or [])
    if not 1 <= look_idx <= len(looks):
        return
    look = dict(looks[look_idx - 1])
    items = list(look.get("items") or [])
    if not 0 <= slot_idx < len(items):
        return
    slot_key = look_lock_key(look_idx, slot_idx)
    if slot_key in (st.session_state.get("look_locks") or {}):
        _set_plan_notice(look_idx, "该单品已锁定，请先解锁再替换")
        return
    candidate = _pick_similar_item(look, slot_idx)
    if not candidate:
        _set_plan_notice(look_idx, "排序画册中暂无可替换的相近单品")
        return
    old = items[slot_idx]
    items[slot_idx] = candidate
    look["items"] = items
    scores = [
        float(it.get("score", 0.0))
        for it in items
        if isinstance(it.get("score"), (int, float))
    ]
    if scores:
        look["score"] = round(sum(scores) / len(scores), 1)
    looks[look_idx - 1] = look
    st.session_state["looks"] = looks
    slot_notices = dict(st.session_state.get("look_slot_notice") or {})
    slot_notices[slot_key] = f"前端兜底 · 已换为 {candidate.get('id', '')}"
    st.session_state["look_slot_notice"] = slot_notices
    _set_plan_notice(look_idx, "已局部替换该单品（前端兜底）")
    _append_look_constraint(
        f"LOOK {look_idx:02d} 第 {slot_idx + 1} 件由 {old.get('id', '')} 换为 "
        f"{candidate.get('id', '')}，保留该替换"
    )
    ctx = st.session_state.get("consult_last_context") or {}
    ctx["looks"] = looks
    st.session_state["consult_last_context"] = ctx


def lock_look_item(look_idx, slot_idx, item) -> None:
    """锁定/解锁单品；锁定 ID 与描述进入下一轮请求约束，并在整套再生成时保留。"""
    from scrapbook import look_lock_key, toggle_look_lock

    look_idx, slot_idx = int(look_idx), int(slot_idx)
    toggle_look_lock(look_idx, slot_idx, item)
    locked = look_lock_key(look_idx, slot_idx) in (st.session_state.get("look_locks") or {})
    _set_plan_notice(
        look_idx,
        f"已锁定 {item.get('id', '')}，整套再生成或换一套时将保留"
        if locked
        else f"已解锁 {item.get('id', '')}",
    )
    if locked:
        _append_look_constraint(
            f"锁定单品 {item.get('id', '')}（{_shorten(item.get('description', ''), 80)}），下一轮必须保留"
        )


def _generate_looks_for_action(
    extra_text: str,
    extra_reasons: list[str] | None = None,
    exclude_ids: set[str] | None = None,
    count: int = 1,
) -> list[dict[str, Any]]:
    """方案局部操作统一复用现有 Qwen Plus 解析 + 检索排序链路。"""
    from scrapbook import normalize_looks

    ctx = _look_action_context()
    request_text = _compose_request_text(
        extra_text,
        conditions=ctx["conditions"],
        reference_items=ctx["reference_items"],
        followup="方案局部调整" if ctx["last_context"] else None,
        context=ctx["last_context"] or None,
        temperature=ctx["temperature"],
        locks=ctx["locks"],
        extra_constraints=list(st.session_state.get("look_extra_constraints") or []),
    )
    try:
        requirements = parse_requirements(request_text)
    except Exception:
        requirements = ctx["requirements"] or None
    if not requirements:
        return []
    retrieval_req = _adapt_retrieval_requirements(
        requirements,
        ctx["conditions"],
        ctx["reference_items"],
        temperature=ctx["temperature"],
        locks=ctx["locks"],
        extra_reasons=extra_reasons,
    )
    try:
        return normalize_looks(
            _build_looks_excluding(retrieval_req, exclude_ids=exclude_ids, count=count)
        )
    except Exception:
        return []


def _fallback_local_look(look_idx: int, current_look: dict[str, Any] | None) -> list[dict[str, Any]]:
    """前端兜底：从当前排序画册按相近角色组合一套不同单品。"""
    base = list((current_look or {}).get("items") or [])
    if not base:
        base = [{"role": "top", "id": ""}, {"role": "bottom", "id": ""}]
    new_items = []
    used = set()
    for slot_idx, old in enumerate(base):
        candidate = _pick_similar_item({"items": new_items + [old]}, slot_idx, exclude_extra=used)
        if candidate:
            new_items.append(candidate)
            used.add(str(candidate.get("id", "")))
    if not new_items:
        return []
    title = str((current_look or {}).get("title") or "造型方案").split(" · ")[0]
    return [
        {
            "title": f"{title} · 换一套",
            "tags": (current_look or {}).get("tags") or [],
            "score": round(
                sum(float(it.get("score", 0.0)) for it in new_items) / len(new_items), 1
            ),
            "reason": "前端兜底：从当前排序画册中按相近品类与匹配度重新组合；已保留锁定单品与当前需求约束。",
            "items": new_items,
            "_fallback": True,
        }
    ]


def _perform_regenerate(
    look_idx: int,
    action: str = "regenerate",
    extra_text: str | None = None,
    extra_reasons: list[str] | None = None,
) -> None:
    from scrapbook import apply_locks_to_looks, look_lock_key

    look_idx = int(look_idx)
    looks = list(st.session_state.get("looks") or [])
    locks = st.session_state.get("look_locks") or {}
    current_look = looks[look_idx - 1] if 1 <= look_idx <= len(looks) else None
    exclude: set[str] = set()
    if current_look:
        for slot_idx, item in enumerate(current_look.get("items") or []):
            if look_lock_key(look_idx, slot_idx) not in locks and item.get("id"):
                exclude.add(str(item["id"]))
    else:
        for look in looks:
            exclude |= _look_item_ids(look)

    request_text = extra_text or "在当前需求下重新生成一套与已有搭配不同的造型"
    if current_look:
        item_desc = "、".join(
            f"{it.get('id', '')} {_shorten(it.get('description', ''), 36)}"
            for it in current_look.get("items") or []
        )
        request_text += (
            f"；当前这套为「{current_look.get('title', '')}」（{item_desc}），"
            "请保留锁定单品并换一个不同的组合"
        )
    generated = _generate_looks_for_action(
        request_text,
        extra_reasons=extra_reasons or [],
        exclude_ids=exclude,
        count=1,
    )
    if generated and current_look and _look_item_ids(generated[0]) == _look_item_ids(current_look):
        generated = []
    if generated:
        padded = [{"items": []} for _ in range(look_idx - 1)] + [dict(generated[0])]
        new_look = apply_locks_to_looks(padded, locks)[-1]
    else:
        generated = _fallback_local_look(look_idx, current_look)
        if not generated:
            _set_plan_notice(look_idx, "暂时未能生成新搭配，请稍后重试")
            return
        padded = [{"items": []} for _ in range(look_idx - 1)] + [dict(generated[0])]
        new_look = apply_locks_to_looks(padded, locks)[-1]

    if action == "more" and len(looks) < 3:
        looks.append(new_look)
        _set_plan_notice(
            look_idx,
            "前端兜底 · 已补一套" if new_look.get("_fallback") else "已补充一套",
        )
    elif 1 <= look_idx <= len(looks):
        looks[look_idx - 1] = new_look
        _set_plan_notice(
            look_idx,
            "前端兜底 · 已按约束调整" if new_look.get("_fallback") else "已按约束重新生成",
        )
    else:
        return
    st.session_state["looks"] = looks
    ctx = st.session_state.get("consult_last_context") or {}
    ctx["looks"] = looks
    st.session_state["consult_last_context"] = ctx


def regenerate_look(
    look_idx,
    start: bool = True,
    action: str = "regenerate",
    extra_text: str | None = None,
    extra_reasons: list[str] | None = None,
) -> None:
    """方案级「再生成一套」：先展示该卡局部 loading，再重新请求。"""
    if not start:
        _perform_regenerate(
            look_idx, action=action, extra_text=extra_text, extra_reasons=extra_reasons
        )
        return
    loading = dict(st.session_state.get("look_plan_loading") or {})
    loading[int(look_idx)] = {
        "at": time.monotonic(),
        "action": action,
        "extra_text": extra_text,
        "extra_reasons": extra_reasons or [],
    }
    st.session_state["look_plan_loading"] = loading
    _set_plan_notice(look_idx, None)
    st.rerun()


def finish_regenerate_look(look_idx, action: str | None = None) -> None:
    """局部 loading 结束后完成重新请求，并清除该卡 loading 状态。"""
    loading = dict(st.session_state.get("look_plan_loading") or {})
    info = loading.pop(int(look_idx), None) or {}
    st.session_state["look_plan_loading"] = loading
    _perform_regenerate(
        look_idx,
        action=info.get("action") or action or "regenerate",
        extra_text=info.get("extra_text"),
        extra_reasons=info.get("extra_reasons") or [],
    )


def submit_look_feedback(look_idx, vote: str, reason: str | None = None) -> None:
    """👍 / 👎 反馈；点踩后展开原因标签，选择原因自动按该原因调整再生成。"""
    look_idx = int(look_idx)
    feedback = dict(st.session_state.get("look_feedback") or {})
    open_set = set(st.session_state.get("look_down_open") or [])
    reasons = dict(st.session_state.get("look_down_reasons") or {})
    if vote == "up":
        feedback[look_idx] = "up"
        open_set.discard(look_idx)
        reasons.pop(look_idx, None)
        st.session_state["look_feedback"] = feedback
        st.session_state["look_down_open"] = open_set
        st.session_state["look_down_reasons"] = reasons
        _set_plan_notice(look_idx, "已点赞，下一轮会参考这条偏好")
        return
    feedback[look_idx] = "down"
    st.session_state["look_feedback"] = feedback
    if not reason:
        open_set.add(look_idx)
        st.session_state["look_down_open"] = open_set
        return
    open_set.discard(look_idx)
    reasons[look_idx] = reason
    st.session_state["look_down_open"] = open_set
    st.session_state["look_down_reasons"] = reasons
    _append_look_constraint(f"LOOK {look_idx:02d} 反馈「{reason}」，请按此原因调整该套造型")
    regenerate_look(
        look_idx,
        start=True,
        action="feedback",
        extra_text=f"LOOK {look_idx:02d} 点踩原因：{reason}；请针对性调整该套造型，保留已锁定单品",
        extra_reasons=[f"造型反馈调整：避免{reason}，按此原因重新组合"],
    )


LOOK_HANDLERS = {
    "swap": lambda *a, **kw: swap_look_item(*a, **kw),
    "finish_swap": lambda *a, **kw: swap_look_item(*a, **kw),
    "lock": lambda *a, **kw: lock_look_item(*a, **kw),
    "regenerate": lambda idx, **kw: regenerate_look(idx, start=True, **kw),
    "finish_regenerate": lambda *a, **kw: finish_regenerate_look(*a, **kw),
    "feedback": lambda *a, **kw: submit_look_feedback(*a, **kw),
    "more": lambda idx, **kw: regenerate_look(idx, start=True, action="more", **kw),
}


# ============================================================================
# 4. 穿搭推荐展示相关函数
# ============================================================================

def get_recommendations() -> list[dict[str, Any]]:
    """返回右侧要展示的穿搭推荐列表（当前为占位数据）。

    说明：
        - 这里的字典结构只是本页面的内部占位约定，并不代表成员 A 数据集的字段格式；
          后续接入真实数据时，在数据适配层把成员 A 的数据转换成本函数返回的结构即可。
        - 每条推荐包含：title（方案名称）、style（风格/适用场景）、
          reason（推荐理由）、image_path（相对项目根目录或绝对路径的图片路径，可为 None）。
        - 当前没有真实数据，因此不填写任何虚构的商品信息。
    """
    return [
        {
            "title": "推荐方案一",
            "style": "穿搭风格 / 适用场景：等待接入",
            "reason": "推荐理由占位：接入真实服装数据与大模型推荐结果后，这里将显示这套搭配的推荐理由。",
            "image_path": None,
        },
        {
            "title": "推荐方案二",
            "style": "穿搭风格 / 适用场景：等待接入",
            "reason": "推荐理由占位：接入真实服装数据与大模型推荐结果后，这里将显示这套搭配的推荐理由。",
            "image_path": None,
        },
        {
            "title": "推荐方案三",
            "style": "穿搭风格 / 适用场景：等待接入",
            "reason": "推荐理由占位：接入真实服装数据与大模型推荐结果后，这里将显示这套搭配的推荐理由。",
            "image_path": None,
        },
    ]


def render_image_placeholder() -> None:
    """渲染 3:4 竖版图片占位区（暂无真实服装图片时使用）。"""
    st.markdown(
        """
        <div class="image-placeholder">
            <div class="ph-mark">IMAGE</div>
            <div class="ph-title">图片占位区</div>
            <div class="ph-note">等待接入服装数据</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_recommendation_image(recommendation: dict[str, Any]) -> None:
    """展示单套推荐的服装图片；图片文件不存在时回退到占位区。

    真实图片由 CSS 统一裁切为 3:4 竖版（object-fit: cover），只裁切不拉伸，
    保证同一组卡片比例统一、图片不变形。
    """
    image_path = recommendation.get("image_path")
    if image_path:
        path = Path(image_path)
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        if path.is_file():
            st.image(str(path), width="stretch")
            return
    render_image_placeholder()


def render_image_card(recommendation: dict[str, Any], index: int) -> None:
    """渲染单张竖版推荐卡片：上方 3:4 服装图片区，下方方案信息。

    文字内容经 html.escape 转义，避免后续接入外部数据时破坏页面结构。

    Args:
        recommendation: 单条推荐数据，字段见 get_recommendations()。
        index: 卡片序号（从 1 开始），用于生成唯一的组件 key。
    """
    title = escape(str(recommendation["title"]))
    style = escape(str(recommendation["style"]))
    reason = escape(str(recommendation["reason"]))

    with st.container(border=True, key=f"rec_card_{index}"):
        # 图片区（页面视觉主体）
        render_recommendation_image(recommendation)

        # 图片下方：序号、方案名称、风格/场景、推荐理由
        st.markdown(
            f"""
            <div class="rec-info">
                <div class="rec-index">{index:02d}</div>
                <div class="rec-title">{title}</div>
                <div class="rec-style">{style}</div>
                <div class="rec-reason">{reason}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_recommendations(recommendations: list[dict[str, Any]]) -> None:
    """以竖版画册卡片展示推荐方案（三列并排，方便横向比较）。"""
    if not recommendations:
        st.caption("暂无可展示的推荐方案。")
        return

    card_cols = st.columns(len(recommendations), gap="medium")
    for index, (col, recommendation) in enumerate(zip(card_cols, recommendations), start=1):
        with col:
            render_image_card(recommendation, index)


# ============================================================================
# 5. 页面主流程
# ============================================================================

def inject_custom_css() -> None:
    """把自定义样式写入页面。"""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def main() -> None:
    """页面入口：设置页面配置，渲染标题区和左右两栏。"""
    # 注意：st.set_page_config 必须是第一个 Streamlit 命令
    st.set_page_config(
        page_title=APP_TITLE,
        page_icon="👗",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    inject_custom_css()
    init_chat_history()

    # 顶部标题区
    st.markdown(
        f"""
        <div class="hero">
            <div class="hero-kicker">OUTFIT AGENT · SCENARIO-DRIVEN STYLING</div>
            <div class="hero-title">{APP_TITLE}</div>
            <div class="hero-subtitle">{APP_SUBTITLE}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # 左右分栏：右侧略宽，把更大的空间让给服装图片；窄屏下 Streamlit 会自动堆叠
    left_col, right_col = st.columns([0.84, 1.16], gap="large")

    # ---------------------------- 左侧：聊天交互区 ----------------------------
    with left_col:
        st.markdown(
            '<div class="panel-head"><span class="panel-title">穿搭咨询</span>'
            '<span class="panel-en">Consultation</span></div>',
            unsafe_allow_html=True,
        )

        # 聊天记录：无外框卡片，可滚动，新消息到达时自动滚动到底部
        with st.container(height=400, border=False, autoscroll=True, key="chat_history"):
            render_chat_history()

        # 快捷需求标签：低饱和灰，点击即发送
        with st.container(key="quick_prompt_bar", gap="small"):
            st.markdown('<div class="quick-label">快捷需求</div>', unsafe_allow_html=True)
            render_quick_prompts()

        # 输入表单：输入框占满整行，下方是提示文字和“发送”按钮；提交后自动清空
        with st.form("chat_form", clear_on_submit=True, border=False):
            user_input = st.text_input(
                "穿搭需求",
                placeholder=INPUT_PLACEHOLDER,
                label_visibility="collapsed",
            )
            hint_col, button_col = st.columns([3.2, 1], gap="small", vertical_alignment="center")
            with hint_col:
                st.caption("同一页面会话内，聊天记录会自动保留。")
            with button_col:
                submitted = st.form_submit_button("发送", type="primary", width="stretch")

        # 只有点击“发送”或按回车提交时才处理输入
        if submitted:
            success, tip = handle_user_input(user_input)
            if success:
                st.rerun()  # 重新运行页面，让聊天区域立即显示新消息
            else:
                st.warning(tip)  # 空输入等情况的友好提示

    # ---------------------------- 右侧：推荐展示区 ----------------------------
    with right_col:
        st.markdown(
            '<div class="panel-head"><span class="panel-title">穿搭推荐方案</span>'
            '<span class="panel-en">Lookbook</span></div>',
            unsafe_allow_html=True,
        )
        st.caption("EDITORIAL SELECTION  /  LOOKS FOR YOUR NEXT MOMENT")
        render_recommendations(get_recommendations())


BOARD_CSS = """
<style>
.stApp {
  background-color:#f2f3fb;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='150' viewBox='0 0 180 150'%3E%3Cg fill='none' stroke='%23b8b5d9' stroke-width='1.3' opacity='.38' stroke-linejoin='round'%3E%3Cpath d='M25 24l13-7 9 8 9-8 13 7 12 18-13 8-7-11v31H33V39l-7 11-13-8z'/%3E%3Cpath d='M120 91q-5-12 3-14 10-2 10 6 0 4-6 8v5l23 13H104l23-13'/%3E%3C/g%3E%3C/svg%3E");
}
.block-container{max-width:1500px;padding:2rem 3rem 3rem!important}
.hero{background:linear-gradient(115deg,#e4dafa 0%,#dcecff 65%,#f9e2ec 100%);border:1px solid #d9d3ec;border-radius:22px;padding:1.6rem 2rem;margin-bottom:1.7rem;overflow:hidden}
.hero:after{content:"✦  STYLE BOARD";color:#625498;font:600 .75rem system-ui;letter-spacing:.16em}
.hero-title{font-family:"Microsoft YaHei UI",sans-serif;color:#292344;font-weight:750;letter-spacing:.02em;font-size:2.2rem}
.hero-kicker,.hero-subtitle{color:#635889;letter-spacing:.06em}
.panel-head{border:0;padding:0;margin:.3rem 0 .6rem}
.panel-title{font-size:1.25rem;font-weight:700;color:#30294c;letter-spacing:.02em}
.panel-en{color:#7364a0}
.st-key-chat_history{background:#f5f0ff;border:1px solid #ddd3f3;border-radius:18px;padding:1rem}
.stChatMessage [data-testid="stChatMessageAvatarAssistant"],.stChatMessage [data-testid="stChatMessageAvatarUser"]{background:#ded2fa!important;color:#514080!important}
.stChatMessage:has([data-testid="stChatMessageAvatarUser"]){background:#e0eafa!important;border-radius:14px}
.st-key-quick_prompt_bar button{background:#e9e0fc;border:1px solid #d2c2ed;border-radius:30px;color:#514080;min-height:2.2rem}
.st-key-quick_prompt_bar button:hover{background:#dcd0f7}
[data-testid="stFormSubmitButton"] button{background:#6553a5!important;border-color:#6553a5!important;border-radius:12px;color:white}
[data-testid="stTextInput"] [data-baseweb="input"]{border-radius:12px;border-color:#cfc5e5;background:white!important}
[class*="st-key-rec_card_"]{background:#fff!important;border:1px solid #ded8ef!important;border-radius:20px!important;padding:.65rem!important;box-shadow:0 8px 22px #51477c16!important}
.look-art{border-radius:14px;overflow:hidden;line-height:0}
.look-art svg{width:100%;height:auto;display:block}
.look-meta{padding:.35rem .2rem;color:#30294c}
.look-number{font:600 .68rem system-ui;letter-spacing:.16em;color:#7563a8}
.look-name{font-size:1.15rem;font-weight:750;margin:.25rem 0 .55rem}
.look-tags{display:flex;gap:.3rem;flex-wrap:wrap;margin-bottom:.7rem}
.look-tag{font-size:.72rem;padding:.22rem .55rem;border-radius:20px;background:#eee3ff;color:#60418e}
.look-tag:nth-child(2){background:#e0edff;color:#345f93}
.look-tag:nth-child(3){background:#fce3ed;color:#914765}
.look-label{font-size:.72rem;color:#726889;font-weight:650;margin:.65rem 0 .3rem}
.swatch-row{display:flex;align-items:center;gap:.38rem;flex-wrap:wrap}
.swatch{width:19px;height:19px;border:1px solid #0002;border-radius:50%;display:inline-block}
.look-items,.look-reason{font-size:.8rem;line-height:1.65;color:#514962}
.look-reason{border-top:1px solid #ece7f4;padding-top:.6rem;margin-top:.65rem}
@media(max-width:900px){.block-container{padding:1.2rem 1rem!important}.hero:after{display:none}}
</style>
"""


def board_looks():
    return [
        dict(title="奶油法式", tags=["法式", "周末约会", "春夏"],
             colors=["#f5e6ce", "#a75b45", "#713442"],
             items="短款针织衫 · 高腰半裙 · 玛丽珍鞋",
             reason="高腰线条拉长比例，奶油色与酒红点缀带来柔和层次。",
             bg="#f7e5dc", ink="#a75b45", bottom="#713442", kind="skirt"),
        dict(title="都市简约", tags=["极简", "日常通勤", "四季"],
             colors=["#e7e8ef", "#647b9e", "#303b50"],
             items="宽松衬衫 · 直筒西裤 · 乐福鞋",
             reason="利落直线廓形搭配冷色系，适合办公与日常出行。",
             bg="#dceaff", ink="#e7e8ef", bottom="#303b50", kind="pants"),
        dict(title="复古学院", tags=["复古", "周末看展", "秋冬"],
             colors=["#c69a67", "#f2dfb8", "#694536"],
             items="格纹外套 · 百褶裙 · 长袜 · 短靴",
             reason="暖棕外套与百褶裙形成丰富层次，适合有设计感的日常造型。",
             bg="#eae0fa", ink="#c69a67", bottom="#694536", kind="skirt"),
    ]


def outfit_art(look):
    # Local vector illustrations for the demonstration board.
    bottom = ('<path d="M82 145h76l22 76H60z" fill="BOTTOM"/>'
              '<path d="M95 150l-12 65m35-65v67m25-67 12 65" stroke="#fff" opacity=".32"/>'
              if look["kind"] == "skirt" else
              '<path d="M82 143h76l-4 85h-31l-4-55-5 55H83z" fill="BOTTOM"/>')
    svg = '''<svg viewBox="0 0 240 292" xmlns="http://www.w3.org/2000/svg">
    <rect width="240" height="292" fill="BG"/>
    <circle cx="120" cy="112" r="88" fill="#fff" opacity=".32"/>
    <path d="M92 55l28 12 28-12 32 15 23 48-23 13-17-33v45H77V98l-17 33-23-13 23-48z" fill="INK" stroke="#594b53" stroke-opacity=".28" stroke-width="1.5"/>
    <path d="M92 55q28 35 56 0M77 136h86" fill="none" stroke="#594b53" stroke-opacity=".35" stroke-width="2"/>
    BOTTOMSHAPE
    <path d="M80 235q-12 1-16 14l-7 7q-3 8 9 9l32-3q8-2 6-10l-10-14z M145 238q-8 8-10 15-3 9 6 10l33 3q13 0 10-9l-10-10q-6-10-14-10z" fill="BOTTOM" stroke="#594b53" stroke-opacity=".35"/>
    <text x="14" y="20" font-size="9" font-family="Georgia" letter-spacing="2" fill="#655571">STYLE STUDY</text>
    </svg>'''
    return svg.replace("BOTTOMSHAPE", bottom).replace("BG", look["bg"]).replace("INK", look["ink"]).replace("BOTTOM", look["bottom"])


def render_board_card(look, index):
    e = lambda value: escape(str(value), quote=True)
    tags = "".join(f'<span class="look-tag">{e(t)}</span>' for t in look["tags"])
    colors = "".join(f'<span class="swatch" style="background:{e(c)}"></span>' for c in look["colors"])
    with st.container(key=f"rec_card_{index}", border=True):
        st.markdown(f'''
        <div class="look-art">{outfit_art(look)}</div>
        <div class="look-meta">
          <div class="look-number">LOOK {index:02d}</div>
          <div class="look-name">{e(look["title"])}</div>
          <div class="look-tags">{tags}</div>
          <div class="look-label">搭配配色</div>
          <div class="swatch-row">{colors}</div>
          <div class="look-label">单品清单</div>
          <div class="look-items">{e(look["items"])}</div>
          <div class="look-reason">{e(look["reason"])}</div>
        </div>''', unsafe_allow_html=True)


def render_recommendations(recommendations):
    cols = st.columns(len(recommendations), gap="medium")
    for index, (col, look) in enumerate(zip(cols, recommendations), 1):
        with col:
            render_board_card(look, index)


if __name__ == "__main__":
    import importlib
    import hero_depth
    import scrapbook
    importlib.reload(hero_depth)
    importlib.reload(scrapbook)
    render_page = scrapbook.render_page

    render_page(
        init_chat_history,
        render_chat_history,
        render_quick_prompts,
        handle_user_input,
        followup_prompts=FOLLOWUP_PROMPTS,
        followup_handler=queue_followup,
        look_handlers=LOOK_HANDLERS,
    )
