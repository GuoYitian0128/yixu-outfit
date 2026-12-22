import base64
from html import escape

import streamlit as st


CSS = """
<style>
.stApp{background:#f6f4ef;color:#24211f}
[data-testid="stHeader"]{background:transparent}
[data-testid="stToolbar"],footer,#MainMenu{visibility:hidden}
.block-container{max-width:1600px;padding:2rem 3.2rem 3rem!important}
.mast{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #292522;padding:0 0 .8rem}
.brand{font:700 1.65rem Georgia,serif;letter-spacing:-.07em;color:#25211f}
.issue,.eyebrow{font:600 .68rem system-ui,sans-serif;letter-spacing:.19em;color:#803c43}
.intro{padding:1.7rem 0 1.6rem;border-bottom:1px solid #d7d0c7;margin-bottom:1rem}
.intro h1{font-family:"Noto Serif SC","Songti SC","Microsoft YaHei",serif;font-size:clamp(2rem,4vw,3.5rem);font-weight:650;letter-spacing:.025em;line-height:1.25;margin:.45rem 0}
.intro p{color:#6e655e;font-size:.95rem;margin:.4rem 0 0}
.section-title{font:700 1.22rem "Microsoft YaHei",sans-serif;color:#292421;border-bottom:1px solid #cfc6bb;padding:0 0 .7rem;margin:.3rem 0 .6rem;display:flex;justify-content:space-between;align-items:baseline}
.section-title small{font:italic .85rem Georgia,serif;color:#843e46}
.st-key-chat_history{background:#fcfaf6;border:1px solid #ded6cb;border-radius:3px;padding:1rem}
.stChatMessage{background:transparent!important;padding:.5rem 0}
.stChatMessage:has([data-testid="stChatMessageAvatarUser"]){background:#eee8df!important;padding:.7rem;border-radius:4px}
.stChatMessage p{font-size:.88rem;line-height:1.75;color:#39332e}
.stChatMessage [data-testid="stChatMessageAvatarAssistant"],.stChatMessage [data-testid="stChatMessageAvatarUser"]{background:#e8d9d7!important;color:#78373e!important}
.st-key-quick_prompt_bar button{border:1px solid #cfc3b6;background:#f9f6f0;color:#59463d;border-radius:2px;font-size:.78rem;min-height:2.2rem}
.st-key-quick_prompt_bar button:hover{border-color:#803c43;color:#803c43}
[data-testid="stTextInput"] [data-baseweb="input"]{background:#fffdf9;border:1px solid #cfc4b7;border-radius:3px}
[data-testid="stFormSubmitButton"] button{background:#77343d!important;border:1px solid #77343d!important;color:white!important;border-radius:3px}
[class*="st-key-rec_card_"]{background:#fffdf9!important;border:1px solid #dcd4c9!important;border-radius:3px!important;padding:.55rem!important;box-shadow:0 3px 12px #3e29200b!important}
.fashion-art{line-height:0;overflow:hidden;background:#e9ded1}
.fashion-art img{width:100%;height:auto;display:block}
.details{padding:.4rem .25rem .25rem;color:#292421}
.look-no{font:600 .68rem system-ui;letter-spacing:.17em;color:#843e46}
.look-heading{font:650 1.15rem "Microsoft YaHei",sans-serif;margin:.3rem 0 .5rem}
.tags{display:flex;flex-wrap:wrap;gap:.3rem}
.tag{font-size:.7rem;color:#70353c;border:1px solid #d9c4c2;background:#f5eae6;padding:.15rem .4rem;border-radius:2px}
.detail-label{font-size:.7rem;font-weight:700;color:#786d62;margin:.7rem 0 .3rem;letter-spacing:.04em}
.palette{display:flex;gap:.3rem;align-items:center}
.dot{display:inline-block;width:19px;height:19px;border-radius:50%;border:1px solid #30231e28}
.items,.why{font-size:.8rem;line-height:1.65;color:#49413b}
.why{border-top:1px solid #e2d9cd;margin-top:.65rem;padding-top:.55rem}
.stCaptionContainer{color:#756b61}
@media(max-width:1000px){.block-container{padding:1.3rem 1.2rem!important}
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-chat_history){flex-wrap:wrap!important}
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-chat_history)>[data-testid="stColumn"]{flex:1 1 100%!important;width:100%!important;max-width:100%!important}}
@media(max-width:640px){[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-rec_card_1){flex-wrap:wrap!important}
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-rec_card_1)>[data-testid="stColumn"]{flex:1 1 100%!important;width:100%!important;max-width:100%!important}}
</style>
"""


LOOKS = [
    dict(name="奶油法式", tags=["法式", "周末约会", "春夏"], colors=["#f1dfc4", "#833d4a", "#644332"],
         items="短款针织衫 · 高腰半裙 · 玛丽珍鞋", reason="高腰半裙与短上衣勾勒腰线，酒红鞋为奶油色增添层次。",
         bg="#e9d9ca", top="#f4e6ce", bottom="#843d4b", kind=0),
    dict(name="都市通勤", tags=["极简", "通勤", "四季"], colors=["#e9e6df", "#566477", "#353437"],
         items="宽松衬衫 · 直筒西裤 · 乐福鞋", reason="挺括衬衫搭配直筒西裤，线条利落，适合办公室与日常出行。",
         bg="#d7d9d8", top="#efede6", bottom="#536274", kind=1),
    dict(name="复古学院", tags=["复古", "看展", "秋冬"], colors=["#b88b60", "#684839", "#e2c6a0"],
         items="格纹外套 · 百褶裙 · 短靴", reason="暖棕外套与百褶裙形成丰富层次，适合周末看展。",
         bg="#dfcfbc", top="#b38a62", bottom="#684839", kind=2),
]


def illustration(look):
    # A local fashion flat lay, with fabric texture, seams and accessories.
    skirt = look["kind"] != 1
    lower = ('<path d="M82 151h76l24 76q-62 12-124 0z" fill="url(#cloth)" stroke="#49352e" stroke-opacity=".4"/>'
             '<path d="M92 156l-16 70m31-70-7 73m20-73v75m15-75 8 73m7-73 17 70" stroke="#fff" stroke-opacity=".22" fill="none"/>'
             if skirt else
             '<path d="M82 145h76l-3 91h-31l-5-64-6 64H81z" fill="url(#cloth)" stroke="#49352e" stroke-opacity=".4"/>'
             '<path d="M97 152l-3 79m48-79 3 79" stroke="#fff" stroke-opacity=".3"/>')
    collar = ('<path d="M94 46l26 17 26-17-12 29-14-12-14 12z" fill="#fff" opacity=".65"/>'
              '<path d="M120 64v75" stroke="#766d61" stroke-opacity=".55"/>'
              if look["kind"] else
              '<path d="M94 46q26 36 52 0" fill="none" stroke="#a68a69" stroke-width="3"/>')
    pattern = ('<path d="M77 85h86m-86 14h86m-86 14h86m-86 14h86M91 65v70m16-70v70m27-70v70m16-70v70" stroke="#674834" stroke-opacity=".35" stroke-width="2"/>'
               if look["kind"] == 2 else "")
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 300">
    <defs>
      <linearGradient id="bg" x2="1" y2="1"><stop stop-color="{look['bg']}"/><stop offset="1" stop-color="#f3e9dc"/></linearGradient>
      <linearGradient id="cloth" x2="1" y2=".3"><stop stop-color="{look['bottom']}"/><stop offset=".45" stop-color="{look['bottom']}"/><stop offset="1" stop-color="#49352e"/></linearGradient>
      <linearGradient id="top" x2=".9" y2="1"><stop stop-color="{look['top']}"/><stop offset=".65" stop-color="{look['top']}"/><stop offset="1" stop-color="#b19a83"/></linearGradient>
      <filter id="shadow" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="3" dy="5" stdDeviation="4" flood-color="#49352e" flood-opacity=".23"/></filter>
      <pattern id="grain" width="4" height="4" patternUnits="userSpaceOnUse"><path d="M0 1h4" stroke="#fff" stroke-opacity=".2" stroke-width=".6"/></pattern>
    </defs>
    <rect width="240" height="300" fill="url(#bg)"/>
    <rect x="9" y="9" width="222" height="282" fill="none" stroke="#fff" stroke-opacity=".5"/>
    <g filter="url(#shadow)">
      {lower}
      <path d="M94 46l26 13 26-13 29 13 22 46-22 11-15-29v54q-40 5-80 0V87l-15 29-22-11 22-46z" fill="url(#top)" stroke="#76604c" stroke-opacity=".4"/>
      <path d="M94 46l26 13 26-13 29 13 22 46-22 11-15-29v54q-40 5-80 0V87l-15 29-22-11 22-46z" fill="url(#grain)"/>
      {collar}{pattern}
      <path d="M80 133q40 4 80 0M45 101l20 10m110 0 20-10" fill="none" stroke="#755b49" stroke-opacity=".35"/>
      <g transform="translate(55 248) rotate(-9)">
        <path d="M0 13Q3 0 17 0h17q9 1 13 12l8 8q2 7-9 9H8Q-5 27 0 13z" fill="{look['bottom']}"/>
        <path d="M10 7q12 7 26 0l4 7q-17 8-33 0z" fill="#c6aa89"/>
        <path d="M6 24h44" stroke="#30251e" stroke-opacity=".5"/>
      </g>
      <g transform="translate(135 251) rotate(9)">
        <path d="M0 12Q3 0 17 0h15q12 1 15 12l6 8q2 7-9 9H8Q-5 27 0 12z" fill="{look['bottom']}"/>
        <path d="M9 7q12 7 25 0l5 7q-17 8-32 0z" fill="#c6aa89"/>
      </g>
    </g>
    <text x="17" y="25" font-family="Georgia,serif" font-size="8" letter-spacing="2" fill="#70594c">ATELIER / LOOK</text>
    </svg>"""
    data = base64.b64encode(svg.encode()).decode()
    return f'<div class="fashion-art"><img alt="搭配单品插画" src="data:image/svg+xml;base64,{data}"></div>'


def card(look, index):
    e = lambda s: escape(str(s), quote=True)
    tags = "".join(f'<span class="tag">{e(t)}</span>' for t in look["tags"])
    dots = "".join(f'<span class="dot" style="background:{e(c)}"></span>' for c in look["colors"])
    with st.container(key=f"rec_card_{index}", border=True):
        st.markdown(f'''{illustration(look)}
        <div class="details"><div class="look-no">LOOK {index:02d}</div>
        <div class="look-heading">{e(look["name"])}</div>
        <div class="tags">{tags}</div><div class="detail-label">配色</div>
        <div class="palette">{dots}</div><div class="detail-label">单品清单</div>
        <div class="items">{e(look["items"])}</div>
        <div class="why">{e(look["reason"])}</div></div>''', unsafe_allow_html=True)


def render_page(init_history, render_history, quick_prompts, handle_input):
    st.set_page_config(page_title="AI 个性化穿搭助手", page_icon="👗", layout="wide", initial_sidebar_state="collapsed")
    st.markdown(CSS, unsafe_allow_html=True)
    init_history()
    st.markdown('''<div class="mast"><span class="brand">Style Edit.</span>
    <span class="issue">PERSONAL STYLING / 01</span></div>
    <div class="intro"><div class="eyebrow">THE OUTFIT LOOKBOOK</div>
    <h1>AI 个性化穿搭助手</h1><p>从场景与风格出发，发现适合你的搭配灵感。</p></div>''', unsafe_allow_html=True)
    chat, looks = st.columns([.9, 2.1], gap="large")
    with chat:
        st.markdown('<div class="section-title">穿搭咨询 <small>Styling desk</small></div>', unsafe_allow_html=True)
        with st.container(height=340, border=False, autoscroll=True, key="chat_history"):
            render_history()
        with st.container(key="quick_prompt_bar", gap="small"):
            st.caption("快捷需求")
            quick_prompts()
        with st.form("chat_form", clear_on_submit=True, border=False):
            value = st.text_input("穿搭需求", placeholder="描述场景、天气或风格偏好", label_visibility="collapsed")
            submitted = st.form_submit_button("发送需求 →", type="primary", width="stretch")
        if submitted:
            ok, tip = handle_input(value)
            if ok:
                st.rerun()
            else:
                st.warning(tip)
    with looks:
        st.markdown('<div class="section-title">穿搭画册 <small>Selected looks</small></div>', unsafe_allow_html=True)
        st.caption("搭配示例 · 服装插画与属性供界面演示")
        for i, (col, look) in enumerate(zip(st.columns(3, gap="medium"), LOOKS), 1):
            with col:
                card(look, i)
