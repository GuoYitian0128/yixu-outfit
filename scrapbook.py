import base64
import hashlib
import json
import re
import time
from html import escape
from math import ceil
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components
from denim import theme
from hero_depth import hero_depth

from modules.catalog import CatalogError, load_catalog

ITEMS_PER_PAGE = 6  # 右侧服装画册每页展示 6 件（3 列 × 2 行）
FEATURED_COUNT = 3  # 排序后首屏前 3 张加轻微胶带/贴纸高亮
FAVORITES_STORAGE_KEY = "outfit_catalog_favorites_v1"  # 旧单品 ID 列表（迁移/镜像兼容）
LOOK_FAVORITES_STORAGE_KEY = "outfit_look_favorites_v1"  # 旧方案 key 列表（迁移/镜像兼容）
LOCAL_FAVORITES_KEY = "outfit_local_favorites_v1"  # 本机收藏统一结构：type + id + snapshot + saved_at
LOOK_DOWN_REASONS = ["太正式", "太休闲", "颜色不喜欢", "不适合身材", "太贵", "场合不对"]
LOCAL_SWAP_DELAY = 0.28  # 单品替换局部 loading 的最短展示时长（秒）


def _image_path(item):
    """取单品图片的本地路径：优先已有路径，否则按需从数据库导出（首次约百毫秒）。"""
    if not isinstance(item, dict):
        return ""
    path = str(item.get("image_file") or "")
    if path and Path(path).is_file():
        return path
    try:
        from modules.catalog import image_for

        return image_for(str(item.get("id") or item.get("item_id") or ""))
    except Exception:
        return ""


def fabric():
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="480" height="180">
    <defs>
      <pattern id="blue" width="22" height="22" patternUnits="userSpaceOnUse">
        <rect width="22" height="22" fill="#b9cedd"/><path d="M0 5h22M0 16h22M5 0v22M16 0v22" stroke="#779bb5" stroke-width="5" opacity=".45"/>
        <path d="M0 0h22M0 0v22" stroke="#f1e8df" stroke-width="1"/>
      </pattern>
      <pattern id="pink" width="18" height="18" patternUnits="userSpaceOnUse">
        <rect width="18" height="18" fill="#f4d2d5"/><path d="M0 4.5h18M0 13.5h18M4.5 0v18M13.5 0v18" stroke="#d9909e" stroke-width="4.5" opacity=".45"/>
      </pattern>
      <pattern id="linen" width="4" height="4" patternUnits="userSpaceOnUse">
        <path d="M0 1h4M1 0v4" stroke="#fff" stroke-opacity=".22" stroke-width=".7"/>
      </pattern>
    </defs>
    <path d="M0 0h480v180H0z" fill="url(#blue)"/>
    <path d="M155 0h190l-19 180H136z" fill="url(#pink)"/>
    <path d="M345 0h135v180H326z" fill="#d6dfc6"/>
    <path d="M155 0l-19 180M345 0l-19 180" stroke="#fff4df" stroke-width="3" stroke-dasharray="5 4"/>
    <path d="M0 0h480v180H0z" fill="url(#linen)"/>
    <g transform="translate(391 53) rotate(12)" fill="#f2beca" stroke="#a66d80" stroke-width="1.5">
      <path d="M0 0C-42-40-48 10-9 14-42 43-12 54 0 19 12 54 42 43 9 14 48 10 42-40 0 0z"/>
      <ellipse cy="9" rx="5" ry="13" fill="#a66d80"/>
    </g>
    <g transform="translate(80 115)">
      <circle r="17" fill="#f2b9c5" stroke="#a96b80" stroke-width="2"/>
      <circle r="12" fill="none" stroke="#d18da1"/>
      <path d="M-5-5l10 10m0-10-10 10" stroke="#fff1e7" stroke-width="2"/>
    </g>
    </svg>"""
    return base64.b64encode(svg.encode()).decode()


def pink_plaid():
    """与 denim.py 一致的粉色格纹底纹，用于左侧手账操作区。"""
    svg = """<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">
    <rect width="40" height="40" fill="#f3d9e3"/>
    <path d="M10 0v40M30 0v40M0 10h40M0 30h40" stroke="#d797b3" stroke-width="8" opacity=".48"/>
    <path d="M0 0h40M0 0v40M20 0v40M0 20h40" stroke="#fff5f8" stroke-width="2"/>
    <path d="M5 0v40M0 5h40" stroke="#b7809a" stroke-width=".7"/>
    </svg>"""
    return base64.b64encode(svg.encode()).decode()


def styles():
    return """
    <style>
    .stApp{background:#f5efe6!important;background-image:radial-gradient(#cbbba733 1px,transparent 1px)!important;background-size:9px 9px!important;color:#44362f}
    .block-container{max-width:1500px;padding:2rem 3rem 3rem!important}
    [data-testid="stHeader"]{background:transparent}
    [data-testid="stToolbar"],footer,#MainMenu{visibility:hidden}
    .scrap-hero{position:relative;overflow:hidden;border:1px solid #d8bdac;border-radius:8px;background:#fff7e9;box-shadow:0 4px 12px #65432b16;margin-bottom:1rem}
    .fabric-strip{height:44px;background-image:url(data:image/svg+xml;base64,FABRIC);background-size:240px 90px;border-bottom:2px dashed #fff4df}
    .scrap-heading{padding:1.1rem 1.6rem 1.35rem;position:relative}
    .scrap-kicker{font:italic 600 .83rem Georgia,serif;letter-spacing:.12em;color:#956177}
    .scrap-heading h1{font-family:"Microsoft YaHei",serif;font-size:clamp(1.8rem,3.4vw,3rem);color:#4d3a34;line-height:1.25;margin:.35rem 0}
    .scrap-heading p{color:#77665d;margin:.3rem 0;font-size:.95rem}
    .scrap-stamp{position:absolute;right:2rem;top:1.4rem;transform:rotate(8deg);border:2px dashed #ab8190;color:#89556c;padding:.45rem .8rem;font:italic 1rem Georgia,serif;background:#f7dce0}
    .scrap-title{font:700 1.18rem "Microsoft YaHei",sans-serif;color:#554037;border-bottom:2px dashed #bba58d;padding:.25rem 0 .65rem;margin:.3rem 0 .7rem;display:flex;justify-content:space-between;align-items:baseline}
    .scrap-title small{font:italic .85rem Georgia,serif;color:#98677d}
    .st-key-chat_history{background:#fff8eb;border:1px dashed #bba58d;border-radius:8px;padding:1rem;box-shadow:2px 3px 0 #dfcfbd}
    .stChatMessage{background:transparent!important;padding:.5rem 0}
    .stChatMessage p{font-size:.88rem;line-height:1.75;color:#514139}
    .stChatMessage:has([data-testid="stChatMessageAvatarUser"]){background:#e3eaf0!important;padding:.7rem;border-radius:7px}
    .stChatMessage [data-testid="stChatMessageAvatarAssistant"],.stChatMessage [data-testid="stChatMessageAvatarUser"]{background:#f0cbd2!important;color:#79475e!important}
    .st-key-quick_prompt_bar button{background:#f5dce1;border:1px dashed #bb8997;border-radius:7px;color:#744858;font-size:.74rem;min-height:1.85rem;padding:.18rem .3rem}
    .st-key-quick_prompt_bar button:hover{background:#f0cbd3}
    [data-testid="stTextInput"] [data-baseweb="input"]{background:#fffafc;border:1px solid #d0b3c2;border-radius:7px}
    [data-testid="stFormSubmitButton"] button{background:#906178!important;color:white!important;border:1px solid #906178!important;border-radius:7px}
    [data-testid="stFormSubmitButton"] button:disabled{opacity:.55!important;cursor:not-allowed!important}
    /* ---- 左侧穿搭咨询：手账笔记流、补充条件与吸底输入区（粉色格纹底纹） ---- */
    .st-key-chat_history{background:transparent!important;border:0!important;padding:.05rem .1rem!important;box-shadow:none!important}
    [class*="st-key-note_"]{position:relative;background:#fff6f9;border:1px dashed #d4aabd;border-radius:5px;padding:.55rem .78rem .5rem;margin:.25rem .3rem .8rem;box-shadow:2px 3px 0 #e4c4d4}
    [class*="st-key-note_"]:before{content:"";position:absolute;top:-7px;left:20px;width:48px;height:13px;background:repeating-linear-gradient(45deg,#e6b4bfbb 0 4px,#f7d9dfcc 4px 8px);transform:rotate(-4deg);pointer-events:none}
    [class*="st-key-note_user_"]{background:#eef2f5;border-color:#a9bccb;box-shadow:2px 3px 0 #d3dde4}
    [class*="st-key-note_user_"]:before{background:repeating-linear-gradient(45deg,#b9ceddcc 0 4px,#dce9f0cc 4px 8px)}
    [class*="st-key-note_welcome"]{background:#fff6f9}
    [class*="st-key-note_"] .journal-note-head{display:flex;justify-content:space-between;align-items:center;font:italic .68rem Georgia,"Microsoft YaHei",serif;color:#956177;letter-spacing:.06em;margin-bottom:.3rem}
    [class*="st-key-note_"] p{font-size:.82rem;line-height:1.68;color:#514139;margin:.22rem 0}
    [class*="st-key-note_"] blockquote{border-left:2px solid #c997a7;background:#fbeef3;padding:.35rem .55rem;margin:.4rem 0}
    [class*="st-key-note_"] blockquote p{font-size:.76rem!important;color:#6b5344!important}
    [class*="st-key-note_"] ul{margin:.2rem 0;padding-left:1.1rem}
    [class*="st-key-note_"] li{font-size:.8rem;line-height:1.6;color:#514139}
    .journal-note-meta{display:flex;gap:.25rem;flex-wrap:wrap;margin-top:.42rem;padding-top:.38rem;border-top:1px dashed #e8cbd9}
    .journal-chip{font-size:.66rem;color:#825265;background:#f4dce2;border:1px dashed #c997a7;padding:.07rem .32rem;border-radius:3px}
    .journal-chip-alt{font:italic 600 .66rem Georgia,serif;color:#496477;background:#e1e9ed;border:1px dashed #9db0bd;padding:.07rem .32rem;border-radius:3px}
    [class*="st-key-note_generating"]{animation:notePulse 1.5s ease-in-out infinite}
    @keyframes notePulse{0%,100%{opacity:.86}50%{opacity:1}}
    [class*="st-key-consult_dock"]{position:sticky;bottom:0;z-index:20;background:#fdf2f6 url(data:image/svg+xml;base64,PINK_PLAID) repeat!important;background-size:40px 40px!important;background-blend-mode:soft-light;border:1px dashed #d4aabd;border-radius:8px;padding:.45rem .5rem .25rem!important;box-shadow:0 -6px 18px #e4c4d4aa}
    [data-testid="stExpander"]{border:1px dashed #d4aabd!important;border-radius:5px!important;background:#fff6f9!important;margin:.3rem 0!important}
    [data-testid="stExpander"] summary{font-size:.76rem!important;color:#6d5444!important}
    [data-testid="stExpanderDetails"]{max-height:320px!important;overflow-y:auto!important;padding-right:.25rem}
    [data-testid="stExpanderDetails"]::-webkit-scrollbar{width:5px}
    [data-testid="stExpanderDetails"]::-webkit-scrollbar-thumb{background:#d4aabd;border-radius:3px}
    .cond-group-label{font-size:.68rem;font-weight:700;color:#8c715f;letter-spacing:.06em;margin:.3rem 0 .18rem}
    .cond-marker{display:none}
    [class*="st-key-cond_temp_"] [data-testid="stSlider"] [data-orientation="horizontal"] > div[style*="touch-action"] > div:first-child{background:#e8cbd9!important;background-image:none!important;border-radius:3px!important}
    [class*="st-key-cond_temp_"] [data-testid="stSlider"] [style*="translate(-50%, -50%)"]{background:#b9738b!important;border:2px solid #fff6f9!important;box-shadow:0 1px 4px #a06b8433!important;width:14px!important;height:14px!important}
    [class*="st-key-cond_temp_"] [data-testid="stSliderThumbValue"] p{color:#7d3f58!important;font-size:.7rem!important}
    [class*="st-key-cond_temp_"] [data-testid="stSliderTickBar"] p{color:#956177!important;font-size:.62rem!important}
    [class*="st-key-cond_temp_reset_"] button{background:transparent!important;border:0!important;color:#956177!important;font-size:.66rem!important;min-height:1.2rem!important;padding:0!important}
    [class*="st-key-cond_on_"] button{background:#f4dce2!important;border:1px dashed #b9738b!important;color:#7d3f58!important;font-size:.69rem!important;min-height:1.65rem!important;padding:.1rem .18rem!important;border-radius:4px!important;font-weight:700}
    [class*="st-key-cond_off_"] button{background:#fffafc!important;border:1px dashed #d4aabd!important;color:#6d5444!important;font-size:.69rem!important;min-height:1.65rem!important;padding:.1rem .18rem!important;border-radius:4px!important}
    [class*="st-key-cond_clear_"] button{background:transparent!important;border:0!important;color:#956177!important;font-size:.68rem!important;min-height:1.4rem!important;padding:0!important}
    .cond-summary{display:flex;gap:.25rem;flex-wrap:wrap;align-items:center;margin:.15rem 0}
    .cond-summary-label{font-size:.68rem;color:#8c715f}
    .consult-section-label{font-size:.68rem;font-weight:700;color:#8c715f;letter-spacing:.08em;margin:.15rem 0 .2rem}
    [class*="st-key-followup_"] button{background:#fff6f9!important;border:1px dashed #d4aabd!important;color:#6d5444!important;font-size:.7rem!important;min-height:1.7rem!important;padding:.15rem .25rem!important;border-radius:4px!important}
    [class*="st-key-followup_"] button:hover{background:#fbeef3!important}
    [class*="st-key-rec_card_"]{position:relative;background:#fff9ee!important;border:1px dashed #c3aa91!important;border-radius:6px!important;padding:.65rem!important;box-shadow:3px 4px 0 #dacbb8!important}
    [class*="st-key-rec_card_"] .fashion-art{border:1px solid #cbb6a1;outline:3px solid #f1e3ce;outline-offset:-5px}
    [class*="st-key-rec_card_"]:before{content:"";position:absolute;z-index:2;top:-9px;left:34%;width:32%;height:19px;background:repeating-linear-gradient(45deg,#e6b4bfbb 0 5px,#f7d9dfcc 5px 10px);transform:rotate(-5deg);pointer-events:none}
    .details{padding:.4rem .2rem;color:#49382e}
    .look-no{font:italic 600 .76rem Georgia,serif;letter-spacing:.12em;color:#a0647b}
    .look-heading{font:700 1.15rem "Microsoft YaHei",sans-serif;margin:.3rem 0 .5rem}
    .tags,.palette{display:flex;gap:.35rem;flex-wrap:wrap;align-items:center}
    .tag{font-size:.7rem;background:#e1e9ed;color:#496477;border:1px dashed #9db0bd;padding:.18rem .4rem;border-radius:3px}
    .tag:nth-child(2){background:#f4dce2;color:#825265;border-color:#c997a7}
    .tag:nth-child(3){background:#e4e9d5;color:#586749;border-color:#a7b491}
    .detail-label{font-size:.72rem;color:#8c715f;font-weight:700;margin:.7rem 0 .25rem}
    .dot{width:19px;height:19px;border:1px solid #715a4938;border-radius:50%;display:inline-block}
    .items,.why{font-size:.8rem;line-height:1.65;color:#59473a}
    .why{border-top:1px dashed #ccb7a1;margin-top:.65rem;padding-top:.55rem}
    .stCaptionContainer{color:#78695d}
    .catalog-page{text-align:center;font-size:.78rem;color:#6f6072;letter-spacing:.04em;padding:.35rem 0}
    .st-key-catalog_prev button,.st-key-catalog_next button{background:#f8e6ee!important;border:1px dashed #c2a0b0!important;color:#5f4759!important;font-size:.76rem;font-weight:600;min-height:2rem;padding:.25rem .5rem;width:100%}
    .st-key-catalog_prev button:disabled,.st-key-catalog_next button:disabled{opacity:.42}
    [class*="st-key-rec_card_"] [data-testid="stImage"]{line-height:0;background:#f7f1ec;border:1px solid #cbb6a1;outline:3px solid #f1e3ce;outline-offset:-5px;overflow:hidden}
    [class*="st-key-rec_card_"] img{display:block;width:100%!important;height:auto!important;aspect-ratio:3/4;object-fit:contain}
    .item-desc{font-size:.8rem;line-height:1.62;color:#514139;margin-top:.3rem;overflow-wrap:anywhere}
    .look-summary{display:flex;flex-wrap:wrap;align-items:center;gap:.35rem;margin:.05rem 0 .85rem}
    .look-summary-label{font-size:.72rem;color:#8c715f;letter-spacing:.08em;margin-right:.15rem}
    .look-summary-chip{font-size:.72rem;background:#fff8eb;border:1px dashed #c3aa91;color:#60493c;padding:.14rem .45rem;border-radius:3px}
    .look-head{display:flex;justify-content:space-between;align-items:flex-start;gap:.6rem;margin-bottom:.4rem}
    .look-score{font:italic 600 .95rem Georgia,serif;color:#a0647b;white-space:nowrap;padding-top:.15rem}
    .look-score span{font:400 .64rem "Microsoft YaHei",sans-serif;letter-spacing:.08em;color:#8c715f;margin-right:.25rem}
    .look-item-tag{display:flex;justify-content:space-between;align-items:center;gap:.2rem;font:italic .66rem Georgia,serif;color:#8a6b5c;margin-top:.25rem;padding:0 .12rem}
    .look-item-tag span{font:600 .66rem "Microsoft YaHei",sans-serif;color:#496477;background:#e1e9ed;border:1px dashed #9db0bd;padding:.05rem .3rem;border-radius:3px;white-space:nowrap}
    .look-items-list{display:flex;flex-direction:column;gap:.45rem}
    .look-item-row{padding-bottom:.42rem;border-bottom:1px dashed #e1d2c2}
    .look-item-row:last-child{border-bottom:0;padding-bottom:0}
    .look-item-name{font-size:.8rem;font-weight:700;color:#49382e;display:flex;align-items:center;gap:.35rem;flex-wrap:wrap}
    .look-item-name small{font:italic 400 .68rem Georgia,serif;color:#98677d}
    .look-role-chip{font-size:.66rem;font-weight:600;background:#f4dce2;color:#825265;border:1px dashed #c997a7;padding:.05rem .32rem;border-radius:3px;white-space:nowrap}
    .look-desc{font-size:.72rem;line-height:1.55;color:#6b5a4d;margin-top:.2rem;overflow-wrap:anywhere}
    .look-why{border-top:1px dashed #ccb7a1;margin-top:.6rem;padding-top:.5rem;font-size:.76rem;line-height:1.68;color:#59473a;overflow-wrap:anywhere}
    .look-why b{display:block;font-size:.68rem;letter-spacing:.12em;color:#8c715f;margin-bottom:.2rem}
    .st-key-show_catalog_btn button,.st-key-show_looks_btn button{background:#fff8eb!important;border:1px dashed #c3aa91!important;color:#6d5444!important;font-size:.74rem;min-height:1.9rem;padding:.2rem .5rem;width:100%}
    .st-key-show_catalog_btn button:hover,.st-key-show_looks_btn button:hover{background:#f7ead6!important}
    /* ---- 服装画册：排序状态、卡片互动与手账贴纸 ---- */
    .catalog-status{font:italic .74rem Georgia,"Microsoft YaHei",serif;color:#8c715f;letter-spacing:.04em;margin:.05rem 0 .65rem}
    .catalog-note{position:relative;background:#fff3d6;border:1px dashed #c9a77e;border-radius:4px;padding:.55rem .9rem;margin:.1rem 0 .5rem;color:#6b4d38;font-size:.82rem;box-shadow:2px 3px 0 #e6d4bd}
    .catalog-note:before{content:"";position:absolute;top:-7px;left:22px;width:56px;height:14px;background:repeating-linear-gradient(45deg,#e6b4bfbb 0 4px,#f7d9dfcc 4px 8px);transform:rotate(-4deg)}
    .catalog-note b{font-weight:700;color:#8a4f66}
    .catalog-note-actions{display:flex;gap:.45rem;flex-wrap:wrap;margin:.05rem 0 .6rem}
    [class*="st-key-catalog_restore"] button,[class*="st-key-catalog_resort"] button{background:#fff8eb!important;border:1px dashed #c3aa91!important;color:#6d5444!important;font-size:.72rem;min-height:1.8rem;padding:.2rem .55rem;border-radius:4px}
    [class*="st-key-catalog_restore"] button:hover,[class*="st-key-catalog_resort"] button:hover{background:#f7ead6!important}
    .catalog-page-sorted{font-weight:600;color:#8a4f66}
    [class*="st-key-rec_card_"]:has(.catalog-card-mark){transition:transform .2s ease,box-shadow .2s ease;animation:catFadeIn .36s ease both}
    [class*="st-key-rec_card_"]:has(.catalog-card-mark):hover{transform:translateY(-4px);box-shadow:5px 8px 0 #d3c1ae!important}
    [class*="st-key-rec_card_1"]:has(.catalog-card-mark){animation-delay:0ms}
    [class*="st-key-rec_card_2"]:has(.catalog-card-mark){animation-delay:55ms}
    [class*="st-key-rec_card_3"]:has(.catalog-card-mark){animation-delay:110ms}
    [class*="st-key-rec_card_4"]:has(.catalog-card-mark){animation-delay:165ms}
    [class*="st-key-rec_card_5"]:has(.catalog-card-mark){animation-delay:220ms}
    [class*="st-key-rec_card_6"]:has(.catalog-card-mark){animation-delay:275ms}
    @keyframes catFadeIn{from{opacity:0;transform:translateY(7px)}to{opacity:1;transform:translateY(0)}}
    [class*="st-key-catalog_open_"]{position:absolute!important;inset:0!important;width:100%!important;height:100%!important;z-index:2!important;margin:0!important;overflow:visible!important}
    [class*="st-key-catalog_open_"] [data-testid="stButton"],[class*="st-key-catalog_open_"] button{width:100%!important;height:100%!important;min-height:100%!important;display:block!important;opacity:0!important;font-size:0!important;padding:0!important;cursor:pointer!important}
    .catalog-fav-heart{position:absolute;top:6px;right:8px;z-index:6;cursor:pointer;user-select:none;font-size:1.15rem;line-height:1;padding:.18rem .32rem;border-radius:50%;background:#fff9eeea;border:1px dashed #c3aa91;color:#98677d;box-shadow:1px 2px 0 #dfcfbd;transition:transform .15s ease}
    .catalog-fav-heart:hover{transform:scale(1.12)}
    .catalog-fav-heart.is-fav{color:#c4506e;border-color:#d68fa3;background:#fff0f3}
    .catalog-priority-sticker{position:absolute;top:-10px;left:-8px;z-index:4;transform:rotate(-8deg);background:#f7dce0;border:1px dashed #ab8190;color:#89556c;font:italic 700 .68rem Georgia,"Microsoft YaHei",serif;padding:.16rem .42rem;border-radius:3px;box-shadow:1px 2px 0 #dfcfbd;pointer-events:none}
    .catalog-badges{display:flex;gap:.28rem;flex-wrap:wrap;align-items:center;margin-bottom:.28rem}
    .catalog-rank{font:italic 700 .7rem Georgia,serif;letter-spacing:.08em;color:#8a4f66;background:#f7dce0;border:1px dashed #c997a7;padding:.08rem .34rem;border-radius:3px}
    .catalog-priority{font-size:.64rem;color:#825265;background:#f4dce2;border:1px dashed #c997a7;padding:.08rem .3rem;border-radius:3px}
    .catalog-score{font:italic 600 .68rem Georgia,serif;color:#586749;background:#e4e9d5;border:1px dashed #a7b491;padding:.08rem .3rem;border-radius:3px}
    .catalog-reason{font-size:.7rem;line-height:1.5;color:#7b6252;border-top:1px dashed #e1d2c2;margin-top:.35rem;padding-top:.3rem}
    [class*="st-key-catalog_core_"]{position:relative!important;z-index:5!important;margin-top:.45rem!important}
    [class*="st-key-catalog_core_"] button{background:#fff8eb!important;border:1px dashed #c3aa91!important;color:#6d5444!important;font-size:.72rem;min-height:1.9rem;padding:.2rem .4rem;border-radius:4px}
    [class*="st-key-catalog_core_"] button:hover{background:#f7ead6!important}
    .detail-modal-head{padding:.4rem .1rem}
    .detail-modal-desc{font-size:.9rem;line-height:1.7;color:#514139;margin-top:.3rem;overflow-wrap:anywhere}
    .detail-modal-tags{display:flex;gap:.35rem;flex-wrap:wrap;margin:.6rem 0}
    .catalog-name{font:650 .86rem "Microsoft YaHei",sans-serif;color:#514139;margin:.16rem 0 .18rem;line-height:1.45}
    /* ---- 我的衣橱：识别确认、互补单品与整套方案 ---- */
    [class*="st-key-wardrobe_hero_"]{background:#fff6f9!important;border:1px dashed #d4aabd!important;border-radius:6px!important;padding:.7rem .8rem!important;box-shadow:2px 3px 0 #e4c4d4!important;margin-bottom:.7rem!important}
    .wardrobe-note{font-size:.74rem;line-height:1.65;color:#7b6252;background:#fffaf0;border:1px dashed #d8bfae;border-radius:4px;padding:.4rem .55rem;margin:.35rem 0}
    .wardrobe-title{font:700 .92rem "Microsoft YaHei",sans-serif;color:#554037;margin:.15rem 0 .3rem}
    .wardrobe-chip{display:inline-block;font-size:.7rem;color:#744858;background:#f4dce2;border:1px dashed #c997a7;padding:.1rem .38rem;border-radius:3px;margin:.12rem .18rem .12rem 0}
    .wardrobe-chip-own{color:#496477;background:#e1e9ed;border-color:#9db0bd}
    .wardrobe-item-meta{font-size:.72rem;line-height:1.55;color:#6b5a4d}
    .wardrobe-item-name{font:650 .82rem "Microsoft YaHei",sans-serif;color:#514139;margin:.15rem 0 .1rem}
    .wardrobe-status{display:inline-block;font-size:.64rem;padding:.06rem .32rem;border-radius:3px;margin-right:.25rem}
    .wardrobe-status-own{color:#496477;background:#e1e9ed;border:1px dashed #9db0bd}
    .wardrobe-status-suggest{color:#825265;background:#f4dce2;border:1px dashed #c997a7}
    .wardrobe-score{font:italic 600 .68rem Georgia,serif;color:#586749;background:#e4e9d5;border:1px dashed #a7b491;padding:.06rem .3rem;border-radius:3px}
    .ref-chips-label{font-size:.7rem;font-weight:700;color:#8c715f;letter-spacing:.06em;margin:.25rem 0 .22rem}
    .ref-chip{display:inline-block;font:italic 700 .72rem Georgia,serif;color:#825265;background:#f4dce2;border:1px dashed #c997a7;padding:.12rem .42rem;border-radius:3px;white-space:nowrap}
    [class*="st-key-remove_ref_"] button{background:#fff0f3!important;border:1px dashed #c997a7!important;color:#8a4f66!important;font-size:.72rem!important;min-height:1.5rem!important;padding:.05rem .3rem!important}
    .image-placeholder{position:relative;width:100%;aspect-ratio:3/4;border:1px solid #e1d2c2;border-radius:4px;background:linear-gradient(145deg,#f6efe4,#eadfd0 54%,#f8f2e8);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.5rem;text-align:center;padding:.75rem;overflow:hidden}
    .image-placeholder .ph-mark{font:.63rem Georgia,serif;letter-spacing:.25em;color:#9e8066}
    .image-placeholder .ph-title{font:500 .88rem "Microsoft YaHei",serif;letter-spacing:.12em;color:#6b5344}
    .image-placeholder .ph-note{font-size:.68rem;color:#8c715f}
    [class*="st-key-fav_sync_host"]{height:0!important;overflow:hidden!important;margin:0!important;padding:0!important}
    /* ---- 右侧视图切换：造型方案 / 服装画册 / 收藏夹 ---- */
    .right-view-tabs{display:flex;gap:.4rem;align-items:center;margin:.05rem 0 .75rem;padding-bottom:.45rem;border-bottom:2px dashed #d8bfae}
    [class*="st-key-view_tab_on_"] button{background:#906178!important;color:#fff8f2!important;border:1px solid #906178!important;border-radius:5px 5px 2px 2px!important;font-size:.82rem!important;font-weight:700!important;min-height:2.1rem!important;padding:.2rem .5rem!important;box-shadow:2px 3px 0 #e4c4d4!important}
    [class*="st-key-view_tab_off_"] button{background:#fff8eb!important;color:#7a5a66!important;border:1px dashed #c3aa91!important;border-radius:5px 5px 2px 2px!important;font-size:.82rem!important;min-height:2.1rem!important;padding:.2rem .5rem!important}
    [class*="st-key-view_tab_off_"] button:hover{background:#fbeef3!important}
    /* ---- 造型方案：手账拼贴卡、单品级/方案级互动 ---- */
    [class*="st-key-look_plan_"],[class*="st-key-look_more_"]{position:relative;background:#fff9ee!important;border:1px dashed #c3aa91!important;border-radius:6px!important;padding:.75rem .8rem!important;box-shadow:3px 4px 0 #dacbb8!important;margin-bottom:.9rem!important}
    [class*="st-key-look_plan_"]:before,[class*="st-key-look_more_"]:before{content:"";position:absolute;top:-9px;left:36%;width:28%;height:18px;background:repeating-linear-gradient(45deg,#e6b4bfbb 0 5px,#f7d9dfcc 5px 10px);transform:rotate(-3deg);pointer-events:none}
    .look-plan-head{display:flex;justify-content:space-between;align-items:flex-start;gap:.5rem}
    .look-plan-title{font:700 1.08rem "Microsoft YaHei",sans-serif;color:#554037;margin:.12rem 0 .35rem}
    .look-plan-tags{display:flex;gap:.28rem;flex-wrap:wrap;margin-bottom:.45rem}
    .look-plan-tag{font-size:.68rem;background:#f4dce2;color:#825265;border:1px dashed #c997a7;padding:.08rem .36rem;border-radius:3px}
    .look-plan-tag:nth-child(2){background:#e1e9ed;color:#496477;border-color:#9db0bd}
    .look-plan-tag:nth-child(3){background:#e4e9d5;color:#586749;border-color:#a7b491}
    .look-fav-heart{position:absolute;top:8px;right:10px;z-index:6;cursor:pointer;user-select:none;font-size:1.06rem;line-height:1;padding:.16rem .3rem;border-radius:50%;background:#fff9eeea;border:1px dashed #c3aa91;color:#98677d;box-shadow:1px 2px 0 #dfcfbd;transition:transform .15s ease}
    .look-fav-heart:hover{transform:scale(1.1)}
    .look-fav-heart.is-fav{color:#c4506e;border-color:#d68fa3;background:#fff0f3}
    .look-fav-inline{position:static!important;display:inline-block;font-size:.72rem!important;padding:.12rem .4rem!important;border-radius:4px!important}
    [class*="st-key-look_slot_"]{position:relative;background:#fffdf8;border:1px dashed #dfcbb6;border-radius:5px;padding:.4rem;text-align:center}
    [class*="st-key-look_slot_locked_"]{border-color:#b9738b;background:#fff3f6;box-shadow:inset 0 0 0 1px #f0d0dc}
    [class*="st-key-look_slot_"] [data-testid="stImage"]{line-height:0;background:#f7f1ec;border:1px solid #cbb6a1;outline:2px solid #f1e3ce;outline-offset:-4px;overflow:hidden}
    [class*="st-key-look_slot_"] img{display:block;width:100%!important;height:auto!important;aspect-ratio:3/4;object-fit:contain}
    .look-copy-btn{display:inline-block;cursor:pointer;user-select:none;background:#fff8eb;border:1px dashed #c3aa91;color:#6d5444;font-size:.7rem;min-height:1.8rem;padding:.34rem .42rem;border-radius:4px;line-height:1.1}
    .look-copy-btn:hover{background:#fbeef3;border-color:#b9738b}
    .look-copy-tip{font-size:.66rem;color:#7d3f58;margin-top:.2rem}
    .look-slot-id{font:italic 700 .74rem Georgia,serif;color:#8a4f66;margin-top:.32rem}
    .look-slot-desc{font-size:.7rem;line-height:1.48;color:#6b5a4d;min-height:2.9em;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere;margin-top:.12rem}
    .look-slot-label{font-size:.64rem;color:#8c715f;letter-spacing:.04em}
    .look-slot-actions{display:flex;gap:.25rem;margin-top:.38rem}
    [class*="st-key-slot_swap_"] button{background:#fff8eb!important;border:1px dashed #c3aa91!important;color:#6d5444!important;font-size:.66rem!important;min-height:1.65rem!important;padding:.12rem .2rem!important;border-radius:4px!important}
    [class*="st-key-slot_lock_"] button{background:#fff6f9!important;border:1px dashed #d4aabd!important;color:#825265!important;font-size:.66rem!important;min-height:1.65rem!important;padding:.12rem .2rem!important;border-radius:4px!important}
    [class*="st-key-slot_locked_"] button{background:#f4dce2!important;border:1px dashed #b9738b!important;color:#7d3f58!important;font-size:.66rem!important;font-weight:700!important;min-height:1.65rem!important;padding:.12rem .2rem!important;border-radius:4px!important}
    [class*="st-key-slot_swap_"] button:hover,[class*="st-key-slot_lock_"] button:hover,[class*="st-key-slot_locked_"] button:hover{background:#fbeef3!important}
    .look-slot-loading,.look-plan-loading{position:relative;width:100%;aspect-ratio:3/4;border:1px dashed #c997a7;border-radius:5px;background:#fff6f9;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.45rem;color:#8a4f66;font-size:.74rem;text-align:center;padding:.5rem}
    .look-plan-loading{aspect-ratio:auto;min-height:11rem;margin:.35rem 0}
    .look-slot-loading .spin-dot,.look-plan-loading .spin-dot{width:18px;height:18px;border:2px dashed #b9738b;border-radius:50%;animation:slotSpin .9s linear infinite}
    @keyframes slotSpin{to{transform:rotate(360deg)}}
    .look-plan-actions{display:flex;gap:.3rem;flex-wrap:wrap;margin-top:.55rem;padding-top:.45rem;border-top:1px dashed #e1d2c2}
    [class*="st-key-plan_"] button{background:#fff8eb!important;border:1px dashed #c3aa91!important;color:#6d5444!important;font-size:.7rem!important;min-height:1.8rem!important;padding:.16rem .42rem!important;border-radius:4px!important}
    [class*="st-key-plan_"] button:hover{background:#fbeef3!important;border-color:#b9738b!important}
    [class*="st-key-plan_up_on_"] button{background:#e4e9d5!important;border-color:#a7b491!important;color:#586749!important;font-weight:700}
    [class*="st-key-plan_down_on_"] button{background:#f4dce2!important;border-color:#b9738b!important;color:#7d3f58!important;font-weight:700}
    .look-down-reasons{display:flex;gap:.25rem;flex-wrap:wrap;align-items:center;margin:.4rem 0 .15rem;padding:.35rem .45rem;background:#fff2f6;border:1px dashed #d4aabd;border-radius:4px}
    .look-down-label{font-size:.68rem;color:#8a4f66;margin-right:.15rem}
    [class*="st-key-plan_reason_"] button{background:#fffafc!important;border:1px dashed #c997a7!important;color:#825265!important;font-size:.68rem!important;min-height:1.6rem!important;padding:.1rem .35rem!important;border-radius:3px!important}
    [class*="st-key-plan_reason_"] button:hover{background:#f4dce2!important}
    .look-notice{display:inline-block;font-size:.68rem;color:#7d3f58;background:#fff0f3;border:1px dashed #d68fa3;border-radius:3px;padding:.1rem .36rem;margin:.3rem .25rem 0 0}
    .look-fallback-note{font-size:.66rem;color:#8c715f;background:#f8f2e8;border:1px dashed #d4c0aa;border-radius:3px;padding:.08rem .32rem;margin-top:.2rem;display:inline-block}
    .look-why-fold{border-top:1px dashed #ccb7a1;margin-top:.55rem;padding-top:.42rem}
    .look-why-fold details summary{list-style:none;cursor:pointer;font-size:.7rem;color:#906178;text-align:right;user-select:none}
    .look-why-fold details summary::-webkit-details-marker{display:none}
    .look-why-fold details summary:hover{text-decoration:underline}
    .look-why-fold details[open] ~ .look-why-preview{display:none}
    .look-why-preview{font-size:.76rem;line-height:1.55;color:#6b5a4d;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;margin-top:.15rem;overflow-wrap:anywhere}
    .look-why-full{font-size:.78rem;line-height:1.7;color:#514139;margin-top:.35rem;background:#fff6f9;border:1px dashed #e4c4d4;border-radius:4px;padding:.5rem .6rem;overflow-wrap:anywhere}
    .look-empty-note{position:relative;background:#fff3d6;border:1px dashed #c9a77e;border-radius:5px;padding:1rem 1.1rem;color:#6b4d38;font-size:.86rem;line-height:1.7;box-shadow:2px 3px 0 #e6d4bd;margin:.4rem 0 .8rem}
    .look-empty-note:before{content:"";position:absolute;top:-7px;left:22px;width:56px;height:14px;background:repeating-linear-gradient(45deg,#e6b4bfbb 0 4px,#f7d9dfcc 4px 8px);transform:rotate(-4deg)}
    .look-more-card{text-align:center;color:#8c715f;padding:.45rem .2rem}
    .look-more-card .more-title{font:italic 600 .85rem Georgia,"Microsoft YaHei",serif;letter-spacing:.08em;color:#906178;margin-bottom:.2rem}
    .look-more-card .more-hint{font-size:.72rem;color:#8c715f;margin-bottom:.55rem}
    .fav-view-head{font-size:.78rem;color:#8c715f;margin:.15rem 0 .65rem}
    [data-fav-items-host]{display:grid;grid-template-columns:repeat(auto-fill,minmax(128px,1fr));gap:.5rem;margin:.45rem 0}
    [data-fav-items-host] .fav-item-card{position:relative;background:#fffdf8;border:1px dashed #c3aa91;border-radius:5px;padding:.35rem;text-align:center;box-shadow:2px 2px 0 #e6d8c8}
    [data-fav-items-host] .fav-item-card img{display:block;width:100%;aspect-ratio:3/4;object-fit:contain;background:#f7f1ec}
    [data-fav-items-host] .fav-item-id{font:italic 700 .7rem Georgia,serif;color:#8a4f66;margin-top:.25rem}
    [data-fav-items-host] .fav-item-desc{font-size:.66rem;line-height:1.4;color:#6b5a4d;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
    /* ---- 我的收藏：顶部入口 + 本机 localStorage 手账抽屉 ---- */
    .scrap-fav-entry{position:absolute;right:2rem;bottom:1.05rem;cursor:pointer;user-select:none;background:#fff0f3;border:1px dashed #b9738b;color:#825265;font:700 .82rem "Microsoft YaHei",sans-serif;padding:.4rem .72rem;border-radius:5px;transform:rotate(-2deg);box-shadow:2px 3px 0 #e4c4d4;z-index:20}
    .scrap-fav-entry:hover{background:#f9dfe7;transform:rotate(0)}
    .scrap-fav-entry b{background:#906178;color:#fff8f2;border-radius:8px;padding:0 .36rem;font-size:.72rem;margin-left:.22rem}
    .fav-hint{font-size:.72rem;color:#8c715f;background:#fff6f9;border:1px dashed #d4aabd;border-radius:4px;padding:.3rem .55rem;margin:.2rem 0 .7rem}
    .fav-drawer-overlay{position:fixed;inset:0;background:#3b2b2566;display:none;z-index:999999}
    .fav-drawer-overlay.is-open{display:block}
    .fav-drawer{position:absolute;top:0;right:0;width:min(430px,94vw);height:100%;overflow-y:auto;box-sizing:border-box;background:#fff7e9;background-image:radial-gradient(#d9c3ae55 1px,transparent 1px);background-size:10px 10px;border-left:2px dashed #c3aa91;box-shadow:-6px 0 22px #4a362c33;padding:1.2rem 1rem 1.5rem;animation:favSlide .22s ease-out}
    @keyframes favSlide{from{transform:translateX(32px);opacity:.55}to{transform:translateX(0);opacity:1}}
    .fav-drawer-tape{position:absolute;top:-9px;left:36%;width:27%;height:18px;background:repeating-linear-gradient(45deg,#e6b4bfbb 0 5px,#f7d9dfcc 5px 10px);transform:rotate(-3deg)}
    .fav-drawer-head{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px dashed #d8bfae;padding-bottom:.55rem}
    .fav-drawer-kicker{font:italic 600 .72rem Georgia,serif;letter-spacing:.12em;color:#956177}
    .fav-drawer-title{font:700 1.3rem "Microsoft YaHei",sans-serif;color:#4d3a34;margin-top:.15rem}
    .fav-drawer-close{cursor:pointer;user-select:none;font-size:1.5rem;line-height:1;color:#906178;border:1px dashed #c3aa91;background:#fff8eb;border-radius:4px;padding:0 .45rem}
    .fav-drawer-close:hover{background:#fbeef3}
    .fav-drawer-hint{font-size:.7rem;color:#8a4f66;background:#fff0f3;border:1px dashed #d4aabd;border-radius:4px;padding:.35rem .5rem;margin:.65rem 0}
    .fav-drawer-tabs{display:flex;gap:.4rem;margin-bottom:.6rem}
    .fav-drawer-tab{cursor:pointer;user-select:none;font-size:.78rem;color:#7a5a66;background:#fff8eb;border:1px dashed #c3aa91;border-radius:5px 5px 2px 2px;padding:.35rem .6rem}
    .fav-drawer-tab.is-on{background:#906178;color:#fff8f2;border:1px solid #906178;font-weight:700;box-shadow:2px 3px 0 #e4c4d4}
    .fav-drawer-body{min-height:8rem}
    .fav-entry-list{display:flex;flex-direction:column;gap:.5rem}
    .fav-entry-card{position:relative;display:flex;gap:.6rem;align-items:flex-start;background:#fffdf8;border:1px dashed #c3aa91;border-radius:5px;padding:.45rem;box-shadow:2px 2px 0 #e6d8c8}
    .fav-entry-thumb{width:72px;height:96px;object-fit:contain;background:#f7f1ec;border:1px solid #e1d2c2;border-radius:3px;flex:none}
    .fav-entry-thumb.is-empty{display:flex;align-items:center;justify-content:center;font:.6rem Georgia,serif;letter-spacing:.14em;color:#a78e76}
    .fav-entry-info{min-width:0;flex:1;padding-right:1.2rem}
    .fav-entry-name{font-size:.82rem;line-height:1.45;color:#4d3a34;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
    .fav-entry-id{font:italic 700 .72rem Georgia,serif;color:#8a4f66;margin-top:.2rem;overflow-wrap:anywhere}
    .fav-entry-time,.fav-entry-extra{font-size:.68rem;color:#8c715f;margin-top:.18rem;line-height:1.4;overflow-wrap:anywhere}
    .fav-entry-remove{position:absolute;top:.35rem;right:.4rem;cursor:pointer;user-select:none;font-size:.75rem;color:#8a4f66;background:#fff0f3;border:1px dashed #d4aabd;border-radius:3px;padding:.05rem .3rem}
    .fav-entry-remove:hover{background:#f4dce2}
    .fav-empty-note{position:relative;background:#fff3d6;border:1px dashed #c9a77e;border-radius:5px;padding:1rem 1.1rem;color:#6b4d38;font-size:.84rem;line-height:1.7;box-shadow:2px 3px 0 #e6d4bd;margin:.5rem 0}
    .fav-empty-note:before{content:"";position:absolute;top:-7px;left:22px;width:56px;height:14px;background:repeating-linear-gradient(45deg,#e6b4bfbb 0 4px,#f7d9dfcc 4px 8px);transform:rotate(-4deg)}
    .fav-drawer-foot{display:flex;gap:.35rem;flex-wrap:wrap;align-items:center;border-top:2px dashed #d8bfae;margin-top:.85rem;padding-top:.65rem}
    .fav-drawer-btn{cursor:pointer;user-select:none;font-size:.72rem;color:#6d5444;background:#fff8eb;border:1px dashed #c3aa91;border-radius:4px;padding:.34rem .5rem;line-height:1.2}
    .fav-drawer-btn:hover{background:#fbeef3;border-color:#b9738b}
    .fav-drawer-btn.is-armed{background:#f4dce2;border-color:#b9738b;color:#7d3f58;font-weight:700}
    .fav-drawer-tip{font-size:.68rem;color:#7d3f58;background:#fff0f3;border:1px dashed #d68fa3;border-radius:3px;padding:.12rem .36rem}
    @media(max-width:900px){.block-container{padding:1.2rem 1rem!important}.scrap-stamp{display:none}
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-chat_history){flex-wrap:wrap!important}
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-chat_history)>[data-testid="stColumn"]{flex:1 1 100%!important;width:100%!important;max-width:100%!important}}
    @media(max-width:640px){[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-rec_card_1){flex-wrap:wrap!important}
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-rec_card_1)>[data-testid="stColumn"]{flex:1 1 100%!important;width:100%!important;max-width:100%!important}}
    </style>
    """.replace("FABRIC", fabric()).replace("PINK_PLAID", pink_plaid())


def _favorites_script(catalog_map=None, look_map=None):
    """通过隐藏同源 iframe 注入「本机收藏」脚本，全部数据落在 localStorage。

    统一结构 ``outfit_local_favorites_v1``::
        [{type: "item"|"outfit", id, snapshot: {...}, saved_at: ISO8601}, ...]
    ``snapshot`` 存展示所需最小字段（含缩略图 data URI），后端数据变化也不会让收藏空白。
    旧的两套 ID 列表键仍作为镜像写入并做一次性迁移，保证原有 ♡/❤️ 状态兼容。
    """
    catalog_payload = json.dumps(catalog_map or {}, ensure_ascii=False).replace("</", "<\\/")
    look_payload = json.dumps(look_map or {}, ensure_ascii=False).replace("</", "<\\/")
    return """
<script>
(function () {
  var ITEM_KEY = "outfit_catalog_favorites_v1";
  var LOOK_KEY = "outfit_look_favorites_v1";
  var STORE_KEY = "outfit_local_favorites_v1";
  var CATALOG_MAP = CATALOG_MAP_JSON;
  var LOOK_MAP = LOOK_MAP_JSON;
  var root = window.parent && window.parent.document ? window.parent : window;
  var doc = root.document;
  var favTab = "item";
  var clearArmed = false;
  var lastDrawerHtml = "";

  function readArray(key) {
    try {
      var v = JSON.parse(root.localStorage.getItem(key) || "[]");
      return Array.isArray(v) ? v : [];
    } catch (e) { return []; }
  }
  function writeArray(key, list) {
    try { root.localStorage.setItem(key, JSON.stringify(list)); } catch (e) {}
  }
  function readStore() {
    var raw = readArray(STORE_KEY), out = [];
    for (var i = 0; i < raw.length; i++) {
      var e = raw[i];
      if (!e || typeof e !== "object" || !e.id) continue;
      var t = e.type === "outfit" ? "outfit" : (e.type === "item" ? "item" : null);
      if (!t) continue;
      out.push({
        type: t,
        id: String(e.id),
        snapshot: (e.snapshot && typeof e.snapshot === "object") ? e.snapshot : {},
        saved_at: e.saved_at || ""
      });
    }
    return out;
  }
  function writeStore(list) { writeArray(STORE_KEY, list); }
  function nowIso() { try { return new Date().toISOString(); } catch (e) { return ""; } }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function fmtTime(iso) {
    if (!iso) return "时间未知";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return "时间未知";
    function p(n) { return n < 10 ? "0" + n : "" + n; }
    return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }
  function itemSnapshot(id) {
    var m = CATALOG_MAP[id] || {};
    return { id: id, description: m.description || "", image: m.image || "", category_text: m.category_text || "" };
  }
  function lookSnapshot(key) {
    var m = LOOK_MAP[key];
    if (m && typeof m === "object") return JSON.parse(JSON.stringify(m));
    return { id: key, title: "已收藏的造型方案", tags: [], reason: "", items: [] };
  }
  function indexOf(list, type, id) {
    for (var i = 0; i < list.length; i++) if (list[i].type === type && list[i].id === id) return i;
    return -1;
  }
  function migrate() {
    var list = readStore(), changed = false;
    var oldItems = readArray(ITEM_KEY), oldLooks = readArray(LOOK_KEY);
    for (var i = 0; i < oldItems.length; i++) {
      var id = String(oldItems[i]);
      if (id && indexOf(list, "item", id) < 0) {
        list.push({ type: "item", id: id, snapshot: itemSnapshot(id), saved_at: nowIso() });
        changed = true;
      }
    }
    for (var j = 0; j < oldLooks.length; j++) {
      var key = String(oldLooks[j]);
      if (key && indexOf(list, "outfit", key) < 0) {
        list.push({ type: "outfit", id: key, snapshot: lookSnapshot(key), saved_at: nowIso() });
        changed = true;
      }
    }
    if (changed) writeStore(list);
    return list;
  }
  function mirrorOld(list) {
    var items = [], looks = [];
    for (var i = 0; i < list.length; i++) {
      if (list[i].type === "item") items.push(list[i].id); else looks.push(list[i].id);
    }
    var oi = readArray(ITEM_KEY), ol = readArray(LOOK_KEY);
    if (JSON.stringify(oi) !== JSON.stringify(items)) writeArray(ITEM_KEY, items);
    if (JSON.stringify(ol) !== JSON.stringify(looks)) writeArray(LOOK_KEY, looks);
  }
  function toggle(type, id) {
    var list = readStore();
    var pos = indexOf(list, type, id);
    if (pos >= 0) list.splice(pos, 1);
    else list.push({
      type: type, id: id,
      snapshot: type === "item" ? itemSnapshot(id) : lookSnapshot(id),
      saved_at: nowIso()
    });
    writeStore(list);
    mirrorOld(list);
    return list;
  }
  function decodeBase64(text) {
    var bin = root.atob(text || "");
    var bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder("utf-8").decode(bytes);
  }
  function copyText(text) {
    if (root.navigator.clipboard && root.navigator.clipboard.writeText) {
      return root.navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var ta = doc.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      doc.body.appendChild(ta);
      ta.select();
      try { doc.execCommand("copy"); resolve(); } catch (e) { reject(e); }
      doc.body.removeChild(ta);
    });
  }
  function showCopyTip(node, message) {
    var host = node.closest('[class*="st-key-look_plan_"]');
    var tip = host ? host.querySelector(".look-copy-tip") : null;
    if (tip) {
      tip.textContent = message;
      tip.style.display = "inline-block";
      setTimeout(function () { tip.style.display = "none"; }, 2600);
    }
  }
  function drawerTip(message) {
    var node = doc.querySelector(".fav-drawer-tip");
    if (!node) return;
    node.textContent = message;
    node.style.display = "inline-block";
    setTimeout(function () { if (node.textContent === message) node.style.display = "none"; }, 3200);
  }
  function summaryText(list) {
    var items = list.filter(function (e) { return e.type === "item"; });
    var outfits = list.filter(function (e) { return e.type === "outfit"; });
    var lines = ["♡ 我的收藏摘要（保存在当前浏览器）", "共 " + list.length + " 项", "", "【收藏单品】"];
    if (!items.length) lines.push("（暂无）");
    for (var i = 0; i < items.length; i++) {
      var s = items[i].snapshot || {};
      lines.push("- " + items[i].id + " · " + (s.description || "无描述") + "（收藏于 " + fmtTime(items[i].saved_at) + "）");
    }
    lines.push("", "【收藏方案】");
    if (!outfits.length) lines.push("（暂无）");
    for (var j = 0; j < outfits.length; j++) {
      var o = outfits[j].snapshot || {};
      var its = o.items || [];
      lines.push("- " + (o.title || outfits[j].id) + " · " + outfits[j].id + "（收藏于 " + fmtTime(outfits[j].saved_at) + "）");
      if (its.length) lines.push("  单品：" + its.map(function (x) { return x.id || ""; }).filter(Boolean).join(" / "));
    }
    return lines.join("\\n");
  }
  function exportJson(list) {
    var payload = { version: 1, exported_at: nowIso(), favorites: list };
    try {
      var blob = new root.Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      var url = root.URL.createObjectURL(blob);
      var a = doc.createElement("a");
      a.href = url;
      a.download = "outfit-favorites.json";
      doc.body.appendChild(a);
      a.click();
      doc.body.removeChild(a);
      setTimeout(function () { root.URL.revokeObjectURL(url); }, 1500);
      drawerTip("已导出收藏 JSON 备份");
    } catch (e) { drawerTip("导出失败，请改用复制收藏摘要"); }
  }
  function cardHtml(e) {
    var s = e.snapshot || {}, isItem = e.type === "item";
    var img = s.image || ((s.items && s.items[0] && s.items[0].image) || "");
    var name = isItem ? (s.description || e.id) : (s.title || e.id);
    var thumb = img
      ? '<img class="fav-entry-thumb" src="' + esc(img) + '" alt="' + esc(e.id) + '">'
      : '<div class="fav-entry-thumb is-empty">IMAGE</div>';
    var extra = "";
    if (!isItem) {
      var its = s.items || [];
      extra = '<div class="fav-entry-extra">' + its.length + " 件单品" +
        (its.length ? "：" + esc(its.map(function (x) { return x.id || ""; }).filter(Boolean).slice(0, 4).join(" / ")) : "") + "</div>";
    }
    return '<div class="fav-entry-card">' + thumb +
      '<div class="fav-entry-info"><div class="fav-entry-name">' + esc(name) + "</div>" +
      '<div class="fav-entry-id">' + esc(e.id) + "</div>" +
      '<div class="fav-entry-time">收藏于 ' + esc(fmtTime(e.saved_at)) + "</div>" + extra + "</div>" +
      '<span class="fav-entry-remove" data-fav-remove="' + esc(e.type + "::" + e.id) + '" role="button" tabindex="0" title="取消收藏">✕</span></div>';
  }
  function renderDrawer(list) {
    var panel = doc.getElementById("__outfitFavDrawer");
    if (!panel) return;
    var items = list.filter(function (e) { return e.type === "item"; });
    var outfits = list.filter(function (e) { return e.type === "outfit"; });
    var cur = favTab === "item" ? items : outfits;
    var body = cur.length
      ? '<div class="fav-entry-list">' + cur.map(cardHtml).join("") + "</div>"
      : '<div class="fav-empty-note">✎ 还没有收藏，去画册或方案里点个♡吧</div>';
    var html =
      '<div class="fav-drawer-tape"></div>' +
      '<div class="fav-drawer-head"><div><div class="fav-drawer-kicker">Saved clippings</div>' +
      '<div class="fav-drawer-title">♡ 我的收藏</div></div>' +
      '<span class="fav-drawer-close" data-fav-close role="button" tabindex="0" title="关闭">×</span></div>' +
      '<div class="fav-drawer-hint">收藏保存在当前浏览器，清空缓存或换设备会丢失</div>' +
      '<div class="fav-drawer-tabs">' +
      '<span class="fav-drawer-tab' + (favTab === "item" ? " is-on" : "") + '" data-fav-tab="item" role="button" tabindex="0">收藏单品 · ' + items.length + "</span>" +
      '<span class="fav-drawer-tab' + (favTab === "outfit" ? " is-on" : "") + '" data-fav-tab="outfit" role="button" tabindex="0">收藏方案 · ' + outfits.length + "</span>" +
      "</div>" +
      '<div class="fav-drawer-body">' + body + "</div>" +
      '<div class="fav-drawer-foot">' +
      '<span class="fav-drawer-btn' + (clearArmed ? " is-armed" : "") + '" data-fav-clear role="button" tabindex="0">' + (clearArmed ? "再点一次确认清空" : "清空收藏") + "</span>" +
      '<span class="fav-drawer-btn" data-fav-export role="button" tabindex="0">导出收藏 JSON</span>' +
      '<span class="fav-drawer-btn" data-fav-copy role="button" tabindex="0">复制收藏摘要</span>' +
      '<span class="fav-drawer-tip" style="display:none"></span></div>';
    if (lastDrawerHtml !== html) { panel.innerHTML = html; lastDrawerHtml = html; }
  }
  function ensureDrawer() {
    var overlay = doc.getElementById("__outfitFavOverlay");
    if (overlay) return overlay;
    overlay = doc.createElement("div");
    overlay.id = "__outfitFavOverlay";
    overlay.className = "fav-drawer-overlay";
    var panel = doc.createElement("div");
    panel.id = "__outfitFavDrawer";
    panel.className = "fav-drawer";
    overlay.appendChild(panel);
    overlay.addEventListener("click", function (ev) { if (ev.target === overlay) closeDrawer(); });
    doc.body.appendChild(overlay);
    return overlay;
  }
  function openDrawer() {
    var overlay = ensureDrawer();
    overlay.classList.add("is-open");
    renderDrawer(readStore());
  }
  function closeDrawer() {
    var overlay = doc.getElementById("__outfitFavOverlay");
    if (overlay) overlay.classList.remove("is-open");
  }
  function sync() {
    var list = migrate();
    mirrorOld(list);
    var itemSet = {}, lookSet = {};
    for (var n = 0; n < list.length; n++) {
      if (list[n].type === "item") itemSet[list[n].id] = 1; else lookSet[list[n].id] = 1;
    }
    var itemNodes = doc.querySelectorAll(".catalog-fav-heart[data-item-id]");
    for (var i = 0; i < itemNodes.length; i++) {
      var node = itemNodes[i];
      var on = !!itemSet[node.getAttribute("data-item-id")];
      var want = on ? "❤️" : "♡";
      if (node.textContent !== want) node.textContent = want;
      var pressed = on ? "true" : "false";
      if (node.getAttribute("aria-pressed") !== pressed) node.setAttribute("aria-pressed", pressed);
      node.classList.toggle("is-fav", on);
      node.title = on ? "取消收藏" : "收藏这件单品";
    }
    var lookNodes = doc.querySelectorAll(".look-fav-heart[data-look-key]");
    for (var j = 0; j < lookNodes.length; j++) {
      var lnode = lookNodes[j];
      var lon = !!lookSet[lnode.getAttribute("data-look-key")];
      var lwant = lon ? "❤️ 已收藏" : "♡ 收藏这套";
      if (!lnode.classList.contains("look-fav-inline")) lwant = lon ? "❤️" : "♡";
      if (lnode.textContent !== lwant) lnode.textContent = lwant;
      var lpressed = lon ? "true" : "false";
      if (lnode.getAttribute("aria-pressed") !== lpressed) lnode.setAttribute("aria-pressed", lpressed);
      lnode.classList.toggle("is-fav", lon);
      lnode.title = lon ? "取消收藏这套" : "收藏这套";
    }
    var cnt = doc.querySelector("[data-fav-open-count]");
    if (cnt && cnt.textContent !== String(list.length)) cnt.textContent = String(list.length);
    var overlay = doc.getElementById("__outfitFavOverlay");
    if (overlay && overlay.classList.contains("is-open")) renderDrawer(list);
    var auto = doc.querySelector('[data-fav-autoopen="1"]');
    if (auto && auto.getAttribute("data-fav-done") !== "1") {
      auto.setAttribute("data-fav-done", "1");
      openDrawer();
    }
  }
    // Streamlit 每次 rerun 会重建 iframe，旧执行上下文里的监听器会失效：
    // 因此每次注入都先解绑旧监听/观察器，再重新绑定，避免生成后交互失灵。
    function onClick(ev) {
      var target = ev.target && ev.target.closest ? ev.target : null;
      if (!target) return;
      var openBtn = target.closest("[data-fav-open]");
      if (openBtn) { ev.preventDefault(); ev.stopPropagation(); openDrawer(); return; }
      var closeBtn = target.closest("[data-fav-close]");
      if (closeBtn) { ev.preventDefault(); ev.stopPropagation(); closeDrawer(); return; }
      var tabBtn = target.closest("[data-fav-tab]");
      if (tabBtn) {
        ev.preventDefault(); ev.stopPropagation();
        favTab = tabBtn.getAttribute("data-fav-tab");
        renderDrawer(readStore());
        return;
      }
      var clearBtn = target.closest("[data-fav-clear]");
      if (clearBtn) {
        ev.preventDefault(); ev.stopPropagation();
        if (!clearArmed) {
          clearArmed = true;
          renderDrawer(readStore());
          drawerTip("再点一次确认清空本机收藏");
          setTimeout(function () { clearArmed = false; renderDrawer(readStore()); }, 5000);
        } else {
          clearArmed = false;
          writeStore([]);
          mirrorOld([]);
          renderDrawer([]);
          drawerTip("已清空本机收藏");
          sync();
        }
        return;
      }
      var exportBtn = target.closest("[data-fav-export]");
      if (exportBtn) { ev.preventDefault(); ev.stopPropagation(); exportJson(readStore()); return; }
      var copyAllBtn = target.closest("[data-fav-copy]");
      if (copyAllBtn) {
        ev.preventDefault(); ev.stopPropagation();
        copyText(summaryText(readStore())).then(function () { drawerTip("已复制收藏摘要"); })
          .catch(function () { drawerTip("复制失败，请手动选择文本"); });
        return;
      }
      var removeBtn = target.closest("[data-fav-remove]");
      if (removeBtn) {
        ev.preventDefault(); ev.stopPropagation();
        var parts = removeBtn.getAttribute("data-fav-remove").split("::");
        if (parts.length === 2) {
          toggle(parts[0], parts[1]);
          renderDrawer(readStore());
          drawerTip("已取消收藏");
          sync();
        }
        return;
      }
      var itemHeart = target.closest(".catalog-fav-heart[data-item-id]");
      if (itemHeart) {
        ev.preventDefault(); ev.stopPropagation();
        toggle("item", itemHeart.getAttribute("data-item-id"));
        sync();
        return;
      }
      var lookHeart = target.closest(".look-fav-heart[data-look-key]");
      if (lookHeart) {
        ev.preventDefault(); ev.stopPropagation();
        toggle("outfit", lookHeart.getAttribute("data-look-key"));
        sync();
        return;
      }
      var copyBtn = target.closest(".look-copy-btn[data-copy-text]");
      if (copyBtn) {
        ev.preventDefault(); ev.stopPropagation();
        var summary = decodeBase64(copyBtn.getAttribute("data-copy-text"));
        var cardEl = copyBtn.closest('[class*="st-key-look_plan_"]');
        var exported = false;
        if (root.html2canvas && cardEl) {
          try {
            root.html2canvas(cardEl, { scale: 2, backgroundColor: "#fff9ee" }).then(function (canvas) {
              var link = doc.createElement("a");
              link.download = "look-summary.png";
              link.href = canvas.toDataURL("image/png");
              link.click();
              exported = true;
              showCopyTip(copyBtn, "已导出图片并复制摘要");
            }).catch(function () {
              copyText(summary).then(function () { showCopyTip(copyBtn, "已复制方案摘要"); });
            });
            return;
          } catch (e) {}
        }
        copyText(summary).then(function () {
          showCopyTip(copyBtn, exported ? "已导出图片并复制摘要" : "已复制方案摘要");
        }).catch(function () {
          showCopyTip(copyBtn, "复制失败，请手动选择文本");
        });
      }
    }
    try {
      if (root.__outfitFavHandler) doc.removeEventListener("click", root.__outfitFavHandler, true);
      if (root.__outfitFavObserver) root.__outfitFavObserver.disconnect();
      doc.addEventListener("click", onClick, true);
      root.__outfitFavHandler = onClick;
    } catch (e) {}
    var timer = null;
    var observer = new MutationObserver(function () {
      if (timer) return;
      timer = setTimeout(function () { timer = null; sync(); }, 40);
    });
    try {
      observer.observe(doc.body, { childList: true, subtree: true });
      root.__outfitFavObserver = observer;
    } catch (e) {}
    root.__outfitFavSync = sync;
  sync();
})();
</script>
""".replace("CATALOG_MAP_JSON", catalog_payload).replace("LOOK_MAP_JSON", look_payload)


@st.cache_data(show_spinner=False, max_entries=200)
def _thumbnail_data_uri(path: str) -> str:
    """把本地商品图压成小缩略图 data URI，供收藏 snapshot 独立保存。"""
    try:
        import io

        from PIL import Image

        file = Path(path)
        if not file.is_file():
            return ""
        image = Image.open(file)
        image.thumbnail((160, 220))
        buf = io.BytesIO()
        image.convert("RGB").save(buf, "JPEG", quality=72)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return ""


def build_favorite_maps(base_items=None, looks=None):
    """构造注入脚本所需的画册/造型快照映射；缩略图只取当前可见单品，体积可控。"""
    try:
        items = base_items if base_items is not None else load_catalog()
    except Exception:
        items = []
    normalized_looks = normalize_looks(looks or [])[:3]
    sort_info = st.session_state.get("catalog_sort")
    sorted_items = (
        (sort_info.get("items") or items)
        if sort_info and sort_info.get("active")
        else items
    )
    page = int(st.session_state.get("catalog_page", 0) or 0)
    visible = {
        str(it.get("id", ""))
        for it in sorted_items[page * ITEMS_PER_PAGE : (page + 1) * ITEMS_PER_PAGE]
        if it.get("id")
    }
    for look in normalized_looks:
        for it in look.get("items") or []:
            if it.get("id"):
                visible.add(str(it["id"]))

    catalog_map = {}
    for it in items:
        item_id = str(it.get("id", ""))
        if not item_id:
            continue
        catalog_map[item_id] = {
            "description": str(it.get("description", "")),
            "image": (
                _thumbnail_data_uri(_image_path(it))
                if item_id in visible
                else ""
            ),
        }

    look_map = {}
    for index, look in enumerate(normalized_looks, 1):
        key = look_favorite_key(look, index)
        look_map[key] = {
            "id": key,
            "title": str(look.get("title") or f"LOOK {index:02d}"),
            "tags": [str(t) for t in (look.get("tags") or [])][:4],
            "reason": str(look.get("reason") or ""),
            "items": [
                {
                    "id": str(slot.get("id", "")),
                    "description": str(slot.get("description", "")),
                    "role_label": str(slot.get("role_label", "")),
                    "image": _thumbnail_data_uri(_image_path(slot)),
                }
                for slot in (look.get("items") or [])
                if slot.get("id")
            ][:6],
        }
    return catalog_map, look_map


def _feature_meta():
    """按单品编号读取特征库中的中文标签（品类 / 结构 / 面料），用于详情弹窗。"""
    try:
        from modules.outfit_builder import load_features

        data = load_features()
        return {str(it.get("id")): it for it in (data.get("items") or [])}
    except Exception:
        return {}


def _requirement_summary(raw_query, requirements=None):
    text = " ".join(str(raw_query or "").split())
    if not text and requirements:
        text = "、".join(_requirement_chips(requirements))
    return _shorten(text, 22) or "当前需求"


def _build_sorted_items(requirements):
    """复用算法 V4.0 的检索排序重排全部画册单品；失败时返回 None，由调用方回退默认顺序。"""
    if not isinstance(requirements, dict) or not requirements:
        return None
    try:
        from modules.outfit_builder import load_features, recommend

        base_items = load_catalog()
        result = recommend(requirements, load_features(), top_k=max(len(base_items), 1))
        ranked_by_id = {
            str(rec.get("id")): rec for rec in (result.get("recommendations") or [])
        }
        ordered = []
        for item in base_items:
            rec = ranked_by_id.get(str(item.get("id")))
            if rec is None:
                continue
            enriched = dict(item)
            score = rec.get("score")
            if isinstance(score, (int, float)):
                enriched["matchScore"] = float(score)
            reasons = (rec.get("recommendation") or {}).get("matched_reasons") or []
            clean_reasons = [str(r).strip() for r in reasons if str(r).strip()]
            if clean_reasons:
                enriched["reason"] = clean_reasons[0]
            ordered.append(enriched)
        # 算法排除的单品放到末尾，保持画册总数与默认分页不变
        ranked_ids = {str(it.get("id")) for it in ordered}
        ordered.extend(
            dict(it) for it in base_items if str(it.get("id")) not in ranked_ids
        )
        return ordered
    except Exception:
        return None


def sort_catalog_by_requirement(raw_query, requirements=None):
    """按需求重排画册并回到第 1 页；接口缺少匹配分数时仅展示排序后的序号。"""
    summary = _requirement_summary(raw_query, requirements)
    with st.spinner("正在按需求重排画册…"):
        sorted_items = _build_sorted_items(requirements) or load_catalog()

    st.session_state["catalog_sort"] = {
        "active": True,
        "summary": summary,
        "query": raw_query,
        "requirements": requirements,
        "items": sorted_items,
    }
    st.session_state["catalog_page"] = 0
    st.session_state["catalog_anim_key"] = int(st.session_state.get("catalog_anim_key", 0)) + 1


def clear_catalog_sort():
    """恢复默认画册顺序与第 1 页（只重置画册排序，不影响已生成方案与对话记录）。"""
    st.session_state["catalog_sort"] = None
    st.session_state["catalog_page"] = 0
    st.session_state["catalog_anim_key"] = int(st.session_state.get("catalog_anim_key", 0)) + 1


# ============================================================================
# 造型方案：容错归一化、锁定状态与右侧视图切换
# ============================================================================

def _catalog_index():
    """返回 {ITEM_ID: 画册条目} 与原始画册列表，供 ID 列表 / 文本解析匹配图片和描述。"""
    try:
        items = load_catalog()
    except Exception:
        items = []
    return {
        str(it.get("id", "")).strip().upper(): it
        for it in items
        if str(it.get("id", "")).strip()
    }, items


def _normalize_item_id(raw):
    """把 ITEM_000 / item 0 / 纯编号统一成 ITEM_000。"""
    text = str(raw or "").strip().upper()
    match = re.search(r"ITEM[_ -]?(\d+)", text)
    if match:
        return f"ITEM_{int(match.group(1)):03d}"
    return text if re.fullmatch(r"ITEM_\d+", text) else ""


def _enrich_item_ref(ref, catalog_by_id=None, meta=None):
    """把 ID / 字符串 / 字典补成可渲染单品，优先从本地画册匹配图片和描述。"""
    by_id = catalog_by_id if catalog_by_id is not None else _catalog_index()[0]
    item = {}
    if isinstance(ref, dict):
        item = dict(ref)
        raw_id = item.get("id") or item.get("item_id") or ""
    else:
        raw_id = str(ref or "").strip()
        item["id"] = _normalize_item_id(raw_id) or raw_id
    item_id = _normalize_item_id(raw_id)
    if not item_id and isinstance(ref, dict):
        item_id = _normalize_item_id(str(ref.get("description", "")))
    catalog_entry = by_id.get(item_id) if item_id else None
    if catalog_entry:
        merged = dict(catalog_entry)
        for key, value in item.items():
            if value not in (None, ""):
                merged[key] = value
        merged["id"] = str(catalog_entry["id"])
        item = merged
    else:
        item["id"] = item_id or str(raw_id)
    if not item.get("description"):
        item["description"] = str(item.get("text") or item.get("raw") or "（未匹配到画册描述）")
    item.setdefault("image_file", "")
    item.setdefault("role_label", "")
    item.setdefault("category_text", "")
    item.setdefault("score", 0.0)
    if meta and not item.get("role_label"):
        try:
            from modules.outfit_builder import ROLE_LABELS, classify_role

            cats = meta.get("categories") or []
            role = classify_role(cats)
            item["role_label"] = ROLE_LABELS.get(role, "")
            item["category_text"] = " / ".join(str(c) for c in cats)
        except Exception:
            pass
    return item


def _parse_text_looks(text, catalog_by_id=None):
    """容错解析文本 / Markdown 方案：按标题切块，抽取 ITEM 编号、标题与理由。"""
    by_id = catalog_by_id if catalog_by_id is not None else _catalog_index()[0]
    content = str(text or "").strip()
    if not content:
        return []
    heading = re.compile(
        r"(?:^|\n)\s*(?:#{1,4}\s*|[-*]\s*)?(LOOK\s*\d+|方案\s*[一二三四1-4]|造型\s*[一二三四1-4])[^\n]*",
        re.I,
    )
    matches = list(heading.finditer(content))
    blocks = []
    if matches:
        if matches[0].start() > 0:
            blocks.append(content[: matches[0].start()])
        for i, match in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(content)
            blocks.append(content[match.start() : end])
    else:
        blocks = [content]
    looks = []
    for block in blocks:
        lines = [ln.strip() for ln in block.strip().splitlines() if ln.strip()]
        if not lines:
            continue
        title = ""
        heading_like = bool(
            re.match(
                r"^(?:#{1,4}\s*|[-*]\s*)?(LOOK\s*\d+|方案\s*[一二三四1-4]|造型\s*[一二三四1-4])",
                lines[0],
                re.I,
            )
        )
        if heading_like or len(lines) > 1:
            for idx, line in enumerate(lines[:3]):
                clean = re.sub(r"^#{1,4}\s*|^[-*]\s*", "", line).strip("：: ")
                if clean:
                    title = _shorten(clean, 46)
                    lines.pop(idx)
                    break
        ids = []
        for line in lines:
            for raw in re.findall(r"ITEM[_ -]?\d+", line, re.I):
                norm = _normalize_item_id(raw)
                if norm and norm not in ids:
                    ids.append(norm)
        reason_lines = [ln for ln in lines if re.search(r"理由|推荐|说明|搭配|适合|契合", ln)]
        reason = _shorten(" ".join(reason_lines or lines), 320)
        looks.append(
            {
                "title": title or "文字造型方案",
                "tags": [],
                "score": 0.0,
                "reason": reason,
                "items": [_enrich_item_ref(item_id, by_id) for item_id in ids],
                "text_only": not bool(ids),
            }
        )
    return [look for look in looks if look["items"] or look["reason"]]


def normalize_looks(raw):
    """把接口可能返回的单品 ID 列表、字典、文本或 Markdown 统一成造型卡数据。"""
    if raw is None:
        return []
    by_id, _ = _catalog_index()
    meta = _feature_meta()
    if isinstance(raw, dict):
        raw = raw.get("looks") or raw.get("plans") or raw.get("results") or [raw]
    if isinstance(raw, str):
        return _parse_text_looks(raw, by_id)
    if not isinstance(raw, (list, tuple)):
        return []
    looks = []
    for entry in raw:
        if isinstance(entry, dict):
            text_source = entry.get("text") or entry.get("content") or entry.get("markdown")
            item_refs = entry.get("items") or entry.get("item_ids") or entry.get("ids")
            if not item_refs and text_source:
                for look in _parse_text_looks(text_source, by_id):
                    look["title"] = str(entry.get("title") or look["title"])
                    look["tags"] = entry.get("tags") or look["tags"]
                    looks.append(look)
                continue
            if isinstance(item_refs, str):
                item_refs = [item_refs]
            items = []
            seen = set()
            for ref in item_refs or []:
                if isinstance(ref, dict):
                    enriched = _enrich_item_ref(ref, by_id, meta.get(str(ref.get("id", ""))))
                else:
                    norm = _normalize_item_id(ref)
                    if norm:
                        enriched = _enrich_item_ref(norm, by_id, meta.get(norm))
                    else:
                        for parsed in _parse_text_looks(str(ref), by_id):
                            for it in parsed["items"]:
                                if it["id"] not in seen:
                                    seen.add(it["id"])
                                    items.append(it)
                        continue
                if enriched["id"] and enriched["id"] not in seen:
                    seen.add(enriched["id"])
                    items.append(enriched)
            tags = entry.get("tags") or []
            if isinstance(tags, str):
                tags = [t.strip() for t in re.split(r"[,，、/]", tags) if t.strip()]
            try:
                score = float(entry.get("score"))
            except (TypeError, ValueError):
                score = 0.0
            reason = entry.get("reason") or entry.get("recommendation") or ""
            if isinstance(reason, (list, tuple)):
                reason = "；".join(str(r) for r in reason)
            looks.append(
                {
                    "title": _shorten(str(entry.get("title") or entry.get("name") or "造型方案"), 46),
                    "tags": [str(t).strip() for t in tags if str(t).strip()][:3],
                    "score": score,
                    "reason": str(reason or ""),
                    "items": items,
                    "text_only": not bool(items),
                }
            )
        elif isinstance(entry, (list, tuple)):
            items = [
                _enrich_item_ref(norm, by_id, meta.get(norm))
                for norm in (_normalize_item_id(r) for r in entry)
                if norm
            ]
            if items:
                looks.append(
                    {"title": "造型方案", "tags": [], "score": 0.0, "reason": "", "items": items}
                )
        elif isinstance(entry, str):
            looks.extend(_parse_text_looks(entry, by_id))
    return looks


def look_favorite_key(look, index):
    """整套方案收藏键：由序号、标题与单品 ID 组成，内容变化即视为新方案。"""
    ids = "|".join(str(it.get("id", "")) for it in (look.get("items") or []))
    seed = f"{index}|{look.get('title', '')}|{ids}".encode("utf-8")
    return f"L{index:02d}_{hashlib.sha1(seed).hexdigest()[:10]}"


def look_lock_key(look_index, slot_index):
    return f"{look_index}:{slot_index}"


def look_locks():
    raw = st.session_state.get("look_locks")
    return dict(raw) if isinstance(raw, dict) else {}


def toggle_look_lock(look_index, slot_index, item):
    """锁定/解锁单品；锁定信息会进入下一轮请求约束。"""
    locks = look_locks()
    key = look_lock_key(look_index, slot_index)
    if key in locks:
        locks.pop(key)
    else:
        locks[key] = {
            "id": str(item.get("id", "")),
            "description": str(item.get("description", "")),
            "image_file": item.get("image_file", ""),
            "role_label": item.get("role_label", ""),
            "category_text": item.get("category_text", ""),
        }
    st.session_state["look_locks"] = locks


def locked_item_list():
    return [
        dict(v)
        for v in look_locks().values()
        if isinstance(v, dict) and v.get("id")
    ]


def apply_locks_to_looks(looks, locks=None):
    """整套再生成 / 换一套后，把已锁定单品放回原槽位并避免同套重复。"""
    if not looks or not locks:
        return looks
    result = [dict(look) for look in looks]
    for key, locked in locks.items():
        try:
            look_idx, slot_idx = (int(p) for p in str(key).split(":")[:2])
        except (ValueError, TypeError):
            continue
        if not 1 <= look_idx <= len(result) or not isinstance(locked, dict):
            continue
        items = list(result[look_idx - 1].get("items") or [])
        if not 0 <= slot_idx < len(items):
            continue
        displaced = items[slot_idx]
        items[slot_idx] = dict(locked)
        locked_id = str(locked.get("id", ""))
        for j, other in enumerate(items):
            if j != slot_idx and str(other.get("id", "")) == locked_id:
                items[j] = dict(displaced)
        result[look_idx - 1]["items"] = items
        scores = [
            float(it.get("score", 0.0))
            for it in items
            if isinstance(it.get("score"), (int, float))
        ]
        if scores:
            result[look_idx - 1]["score"] = round(sum(scores) / len(scores), 1)
    return result


def render_view_tabs(active, looks_count=0, wardrobe_count=0):
    """右侧顶部手账纸质 Tab：造型方案 / 服装画册 / 我的衣橱 / 收藏夹。"""
    tabs = [
        ("looks", f"✿ 造型方案{' · ' + str(looks_count) if looks_count else ''}"),
        ("catalog", "服装画册 · Lookbook"),
        ("wardrobe", f"✂ 我的衣橱{' · ' + str(wardrobe_count) if wardrobe_count else ''}"),
        ("favorites", "♡ 收藏夹"),
    ]
    cols = st.columns([1.0, 1.1, 1.0, 0.8], gap="small")
    for col, (view, label) in zip(cols, tabs):
        with col:
            with st.container(key=f"view_tab_{'on' if active == view else 'off'}_{view}", gap="xsmall"):
                if st.button(
                    label,
                    key=f"tab_{view}",
                    width="stretch",
                    help="切换右侧视图，不影响已生成方案与对话记录",
                ):
                    st.session_state["right_view"] = view
                    st.rerun()
    st.markdown('<div class="right-view-tabs"></div>', unsafe_allow_html=True)


def _add_reference_item(item):
    refs = list(st.session_state.get("selected_reference_items") or [])
    item_id = str(item.get("id", ""))
    if not item_id or any(str(r.get("id")) == item_id for r in refs):
        return
    refs.append(
        {
            "id": item_id,
            "description": str(item.get("description", "")),
            "image_file": item.get("image_file", ""),
        }
    )
    st.session_state["selected_reference_items"] = refs


# 左侧「补充条件」胶囊选项（温度由滑杆提供，不新增后端字段）
CONSULT_CONDITIONS = {
    "场合": ["通勤", "度假", "看展", "约会", "面试", "运动", "旅游", "拍照"],
    "风格偏好": ["简约", "优雅", "度假风", "复古"],
    "排除项": ["不要高跟", "不要露肩", "不要短裙", "不要紧身"],
}
TEMP_MIN, TEMP_MAX, TEMP_DEFAULT = -10, 40, 22


def selected_temperature() -> int | None:
    """读取温度滑杆值；未主动指定时返回 None（不写入请求）。"""
    if not st.session_state.get("consult_temp_active"):
        return None
    value = st.session_state.get("consult_temperature")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    return None


def temperature_label(temperature: int | None) -> str:
    """温度条件在便签与条件摘要中的展示文案。"""
    if temperature is None:
        return ""
    if temperature <= 5:
        hint = "寒冷"
    elif temperature <= 15:
        hint = "偏凉"
    elif temperature <= 24:
        hint = "舒适"
    elif temperature <= 30:
        hint = "偏热"
    else:
        hint = "炎热"
    return f"{temperature}°C（{hint}）"


def _on_temperature_change() -> None:
    st.session_state["consult_temp_active"] = True


def reset_temperature() -> None:
    """重置温度条件（需在按钮 on_click 回调中调用，先于滑杆实例化）。"""
    st.session_state["consult_temp_active"] = False
    st.session_state["consult_temperature"] = TEMP_DEFAULT


def _on_clear_temperature() -> None:
    reset_temperature()
    st.session_state["consult_conditions_open"] = True


def _on_clear_conditions() -> None:
    st.session_state["consult_conditions"] = {group: [] for group in CONSULT_CONDITIONS}
    _on_clear_temperature()


def selected_conditions() -> dict[str, list[str]]:
    """读取当前选中的补充条件，兼容旧会话状态。"""
    raw = st.session_state.get("consult_conditions")
    if not isinstance(raw, dict):
        return {group: [] for group in CONSULT_CONDITIONS}
    return {
        group: [str(v) for v in (raw.get(group) or []) if str(v).strip()]
        for group in CONSULT_CONDITIONS
    }


def selected_condition_labels() -> list[str]:
    """返回扁平的已选条件列表（含温度），供前端摘要与请求序列化复用。"""
    labels = [v for values in selected_conditions().values() for v in values]
    temp = temperature_label(selected_temperature())
    if temp:
        labels.insert(0, temp)
    return labels


def toggle_condition(group: str, value: str) -> None:
    conds = selected_conditions()
    current = conds.get(group) or []
    conds[group] = [v for v in current if v != value] if value in current else current + [value]
    st.session_state["consult_conditions"] = conds


def clear_conditions() -> None:
    st.session_state["consult_conditions"] = {group: [] for group in CONSULT_CONDITIONS}
    reset_temperature()


def render_conditions(disabled=False):
    """紧凑可折叠的「补充条件」区：温度滑杆 + 胶囊多选，可清除，折叠时显示已选摘要。"""
    conds = selected_conditions()
    labels = selected_condition_labels()
    if labels:
        chips = "".join(f'<span class="journal-chip">{escape(v, quote=True)}</span>' for v in labels)
        st.markdown(
            f'<div class="cond-summary"><span class="cond-summary-label">已选条件</span>{chips}</div>',
            unsafe_allow_html=True,
        )
    selected_count = len(labels)
    st.session_state.setdefault("consult_conditions_open", False)
    with st.expander(
        f"补充条件 · 温度 / 场合 / 风格 / 排除项{'（已选 ' + str(selected_count) + '）' if selected_count else ''}",
        expanded=bool(st.session_state.get("consult_conditions_open")),
    ):
        with st.container(key="cond_temp_row", gap="xsmall"):
            head_col, reset_col = st.columns([4, 1], gap="small", vertical_alignment="center")
            with head_col:
                st.markdown('<div class="cond-group-label">温度</div>', unsafe_allow_html=True)
            with reset_col:
                if st.button(
                    "不限",
                    key="cond_temp_reset",
                    disabled=disabled,
                    width="stretch",
                    help="清除温度条件",
                    on_click=_on_clear_temperature,
                ):
                    st.rerun()
        with st.container(key="cond_temp_slider", gap="xsmall"):
            st.slider(
                "温度",
                min_value=TEMP_MIN,
                max_value=TEMP_MAX,
                value=TEMP_DEFAULT,
                step=1,
                format="%d°C",
                key="consult_temperature",
                on_change=_on_temperature_change,
                disabled=disabled,
                label_visibility="collapsed",
            )
        for group, options in CONSULT_CONDITIONS.items():
            st.markdown(f'<div class="cond-group-label">{escape(group)}</div>', unsafe_allow_html=True)
            for row_start in range(0, len(options), 4):
                row = options[row_start : row_start + 4]
                cols = st.columns(len(row), gap="small")
                for idx, option in enumerate(row):
                    on = option in (conds.get(group) or [])
                    # 容器 key 附带选中态，便于纯 CSS 呈现胶囊选中样式
                    with st.container(key=f"cond_{'on' if on else 'off'}_{group}_{row_start + idx}",
                                      gap="xsmall"):
                        if st.button(
                            option,
                            key=f"cond_btn_{group}_{row_start + idx}",
                            disabled=disabled,
                            help=f"{group}：{option}（再次点击取消）",
                            width="stretch",
                        ):
                            toggle_condition(group, option)
                            st.session_state["consult_conditions_open"] = True
                            st.rerun()
        if selected_count:
            if st.button(
                "清除全部条件",
                key="cond_clear_all",
                disabled=disabled,
                width="stretch",
                on_click=_on_clear_conditions,
            ):
                st.rerun()


def render_reference_items(disabled=False):
    """左侧咨询区：参考单品 chips（显示 ITEM 编号，可移除）。"""
    refs = st.session_state.get("selected_reference_items") or []
    if not refs:
        return
    with st.container(key="selected_ref_bar", gap="small"):
        st.markdown('<div class="ref-chips-label">参考单品 · 发送时作为搭配核心</div>', unsafe_allow_html=True)
        for row_start in range(0, len(refs), 3):
            row = refs[row_start : row_start + 3]
            cols = st.columns(len(row), gap="small")
            for offset, ref in enumerate(row):
                idx = row_start + offset
                chip_col, remove_col = st.columns([3.4, 0.85], gap="small", vertical_alignment="center")
                with chip_col:
                    st.markdown(
                        f'<span class="ref-chip">{escape(str(ref.get("id", "")), quote=True)}</span>',
                        unsafe_allow_html=True,
                    )
                with remove_col:
                    if st.button(
                        "×",
                        key=f"remove_ref_{idx}",
                        disabled=disabled,
                        help="移除该参考单品",
                        width="stretch",
                    ):
                        st.session_state["selected_reference_items"] = [
                            r for j, r in enumerate(refs) if j != idx
                        ]
                        st.rerun()


def render_followups(followup_prompts, on_click, disabled=False):
    """AI 回复后展示 2 行快捷追问胶囊按钮。"""
    if not followup_prompts or disabled:
        return
    st.markdown('<div class="consult-section-label">快捷追问</div>', unsafe_allow_html=True)
    for row_start in range(0, len(followup_prompts), 3):
        row = followup_prompts[row_start : row_start + 3]
        cols = st.columns(len(row), gap="small")
        for offset, (label, prompt) in enumerate(row):
            with cols[offset]:
                if st.button(
                    label,
                    key=f"followup_{row_start + offset}",
                    help=prompt,
                    width="stretch",
                ):
                    on_click(label, prompt)
                    st.rerun()


@st.dialog("单品详情", width="medium")
def catalog_detail_dialog():
    """单品详情弹窗：大图、ITEM 编号、中文名称与摘要、中文标签、英文原文。"""
    e = lambda s: escape(str(s), quote=True)
    item = st.session_state.get("catalog_active_detail") or {}
    item_id = e(item.get("id", ""))
    name = e(item.get("name", "")) or "（无中文名）"
    summary = e(item.get("description_cn") or "")
    description = e(item.get("description", "")) or "（无英文原文）"
    image_file = _image_path(item)
    meta = item.get("_meta") or {}

    if image_file and Path(image_file).is_file():
        st.image(image_file, width="stretch")
    else:
        st.markdown(
            '<div class="image-placeholder"><div class="ph-mark">IMAGE</div>'
            '<div class="ph-title">图片缺失</div>'
            '<div class="ph-note">请检查数据库图片记录</div></div>',
            unsafe_allow_html=True,
        )

    st.markdown(
        f'<div class="detail-modal-head"><div class="look-no">{item_id}</div>'
        f'<div class="catalog-name">{name}</div>'
        f'<div class="detail-modal-desc">{summary}</div></div>',
        unsafe_allow_html=True,
    )

    tags = []
    for key in ("categories", "structural_features", "fabric_types"):
        for value in meta.get(key) or []:
            text = str(value).strip()
            if text and text not in tags:
                tags.append(text)
    for values in (meta.get("tags") or {}).values():
        for value in values or []:
            text = str(value).strip()
            if text and text not in tags:
                tags.append(text)

    if tags:
        tag_html = "".join(f'<span class="tag">{e(t)}</span>' for t in tags[:10])
        st.markdown(f'<div class="detail-modal-tags">{tag_html}</div>', unsafe_allow_html=True)
        st.caption("标签来自衣序穿搭数据库 V4.0（品类 / 结构 / 面料 / 成分 / 性能 / 场景 / 风格 / 季节）")
    else:
        st.caption("该单品暂无结构化标签，以上为中文摘要。")

    st.caption(f"英文原文：{description}" if description else "")

    if item.get("reason"):
        st.markdown(f"**匹配理由**：{e(_shorten(item['reason'], 120))}")

    action_col, wardrobe_col, close_col = st.columns(3, gap="small")
    with action_col:
        if st.button("以这件为核心搭配", key="detail_core", width="stretch"):
            _add_reference_item(item)
            st.session_state["catalog_active_detail"] = None
            st.rerun()
    with wardrobe_col:
        if st.button("加入我的衣橱", key="detail_to_wardrobe", width="stretch"):
            from modules.wardrobe import add_catalog_item_to_wardrobe

            st.session_state["wardrobe_items"] = add_catalog_item_to_wardrobe(
                {**item, "_meta": meta}, list(st.session_state.get("wardrobe_items") or [])
            )
            st.session_state["wardrobe_notice"] = f"已把 {item.get('name') or item_id} 加入我的衣橱"
            st.session_state["catalog_active_detail"] = None
            st.rerun()
    with close_col:
        if st.button("关闭", key="detail_close", width="stretch"):
            st.session_state["catalog_active_detail"] = None
            st.rerun()


def catalog_card(item, index, rank=None, featured=False, meta=None):
    """渲染单件真实服装单品卡片：原始商品图 + 编号 + 英文描述 + 排序/收藏/搭配互动。"""
    e = lambda s: escape(str(s), quote=True)
    item_id = e(item.get("id", ""))
    name = e(item.get("name", ""))
    description = e(item.get("description_cn") or item.get("description", "")) or "（无描述）"
    image_file = _image_path(item)
    match_score = item.get("matchScore")
    reason = item.get("reason")

    with st.container(key=f"rec_card_{index}", border=True):
        st.markdown('<div class="catalog-card-mark"></div>', unsafe_allow_html=True)
        if st.button("查看单品详情", key=f"catalog_open_{index}"):
            detail = dict(item)
            detail["_meta"] = meta or {}
            st.session_state["catalog_active_detail"] = detail
            catalog_detail_dialog()
        st.markdown(
            f'<div class="catalog-fav-heart" data-item-id="{item_id}" role="button" '
            f'tabindex="0" aria-label="收藏 {item_id}" aria-pressed="false" '
            f'title="收藏这件单品">♡</div>',
            unsafe_allow_html=True,
        )
        if featured:
            st.markdown('<div class="catalog-priority-sticker">✦ 推荐优先</div>', unsafe_allow_html=True)

        if image_file and Path(image_file).is_file():
            st.image(image_file, width="stretch")
        else:
            st.markdown(
                '<div class="image-placeholder"><div class="ph-mark">IMAGE</div>'
                '<div class="ph-title">图片缺失</div>'
                '<div class="ph-note">请检查数据库图片记录</div></div>',
                unsafe_allow_html=True,
            )

        badges = []
        if rank is not None:
            badges.append(f'<span class="catalog-rank">No.{rank}</span>')
            if rank <= FEATURED_COUNT:
                badges.append('<span class="catalog-priority">推荐优先</span>')
            if isinstance(match_score, (int, float)):
                badges.append(f'<span class="catalog-score">匹配 {float(match_score):.1f}</span>')
        badge_html = f'<div class="catalog-badges">{"".join(badges)}</div>' if badges else ""
        reason_html = (
            f'<div class="catalog-reason">{e(_shorten(reason, 46))}</div>' if reason else ""
        )
        details_html = (
            f'<div class="details">{badge_html}'
            f'<div class="look-no">{item_id}</div>'
            f'<div class="catalog-name">{name}</div>'
            f'<div class="item-desc">{description}</div>'
            f'{reason_html}</div>'
        )
        st.markdown(details_html, unsafe_allow_html=True)
        if st.button("以这件为核心搭配", key=f"catalog_core_{index}", width="stretch"):
            _add_reference_item(item)
            st.rerun()


def render_catalog():
    """右侧画册：默认静态分页；需求发送后按 AI 检索排序结果分页展示最匹配单品。"""
    try:
        base_items = load_catalog()
    except CatalogError as exc:
        st.warning(str(exc))
        return

    if not base_items:
        st.info("服装数据集中暂无单品。")
        return

    sort_info = st.session_state.get("catalog_sort")
    sorted_active = bool(sort_info and sort_info.get("active"))
    items = (sort_info.get("items") or base_items) if sorted_active else base_items
    total = len(items)

    if sorted_active:
        summary = escape(str(sort_info.get("summary") or "当前需求"), quote=True)
        st.markdown(
            f'<div class="catalog-note">✎ 已按需求「<b>{summary}</b>」智能排序</div>',
            unsafe_allow_html=True,
        )
        restore_col, resort_col, _ = st.columns([1, 1, 1.6], gap="small")
        with restore_col:
            if st.button("恢复默认画册", key="catalog_restore", width="stretch"):
                clear_catalog_sort()
                st.rerun()
        with resort_col:
            if st.button("重新排序", key="catalog_resort", width="stretch"):
                sort_catalog_by_requirement(
                    sort_info.get("query", ""), sort_info.get("requirements")
                )
                st.rerun()
    else:
        st.markdown(
            '<div class="catalog-status">默认画册 · 输入需求后将按匹配度智能排序</div>',
            unsafe_allow_html=True,
        )

    total_pages = max(1, ceil(total / ITEMS_PER_PAGE))
    current_page = int(st.session_state.get("catalog_page", 0))
    current_page = min(max(current_page, 0), total_pages - 1)
    st.session_state["catalog_page"] = current_page

    start_index = current_page * ITEMS_PER_PAGE
    page_items = items[start_index : start_index + ITEMS_PER_PAGE]

    prev_col, info_col, next_col = st.columns([1, 1.6, 1], gap="small", vertical_alignment="center")
    with prev_col:
        if st.button("← 上一页", key="catalog_prev", disabled=current_page == 0, width="stretch"):
            st.session_state["catalog_page"] = current_page - 1
            st.rerun()
    with info_col:
        first_no = start_index + 1
        last_no = start_index + len(page_items)
        priority_tip = " · 已优先展示最匹配单品" if sorted_active else ""
        page_class = "catalog-page catalog-page-sorted" if sorted_active else "catalog-page"
        st.markdown(
            f'<div class="{page_class}">第 {first_no}–{last_no} 件 / 共 {total} 件'
            f'{priority_tip} · 第 {current_page + 1} / {total_pages} 页</div>',
            unsafe_allow_html=True,
        )
    with next_col:
        if st.button(
            "下一页 →",
            key="catalog_next",
            disabled=current_page >= total_pages - 1,
            width="stretch",
        ):
            st.session_state["catalog_page"] = current_page + 1
            st.rerun()

    feature_meta = _feature_meta()
    for row_start in range(0, len(page_items), 3):
        row_items = page_items[row_start : row_start + 3]
        cols = st.columns(3, gap="medium")
        for offset, item in enumerate(row_items):
            slot = row_start + offset
            with cols[offset]:
                catalog_card(
                    item,
                    slot + 1,
                    rank=start_index + slot + 1 if sorted_active else None,
                    featured=(sorted_active and current_page == 0 and slot < FEATURED_COUNT),
                    meta=feature_meta.get(str(item.get("id", ""))),
                )


def _shorten(text, limit=86):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _requirement_chips(requirements):
    """把需求里的关键信息提炼为造型区顶部的小标签。"""
    req = requirements or {}
    chips = []
    destination = req.get("destination")
    if isinstance(destination, str) and destination.strip():
        chips.append(destination.strip())
    for key in ("occasion", "style_preferences", "functional_requirements"):
        values = req.get(key) or []
        if isinstance(values, list):
            chips.extend(str(v).strip() for v in values if str(v).strip())
    season = req.get("season")
    if isinstance(season, str) and season.strip():
        chips.append(season.strip())
    return list(dict.fromkeys(chips))[:6]


def _default_look_handlers():
    """造型方案交互的默认空实现，保证单独调用渲染函数时也不会报错。"""
    return {
        "swap": lambda *a, **kw: None,
        "finish_swap": lambda *a, **kw: None,
        "lock": lambda *a, **kw: None,
        "regenerate": lambda *a, **kw: None,
        "finish_regenerate": lambda *a, **kw: None,
        "feedback": lambda *a, **kw: None,
        "more": lambda *a, **kw: None,
    }


def _look_summary_text(look, index):
    """生成「复制摘要」的纯文本内容。"""
    lines = [f"LOOK {index:02d} {look.get('title') or '造型方案'}"]
    if look.get("tags"):
        lines.append("风格标签：" + " / ".join(str(t) for t in look["tags"]))
    for n, item in enumerate(look.get("items") or [], 1):
        lines.append(
            f"{n}. {item.get('id', '')} {item.get('role_label', '')} {item.get('description', '')}"
        )
    lines.append("推荐理由：" + str(look.get("reason") or ""))
    return "\n".join(lines)


def _render_look_slot(item, look_idx, slot_idx, handlers):
    """单品拼贴小卡：缩略图 + ITEM 编号 + 简短描述 + 换一个 / 锁定。"""
    e = lambda s: escape(str(s), quote=True)
    locked = look_lock_key(look_idx, slot_idx) in look_locks()
    key = f"look_slot_{'locked_' if locked else ''}{look_idx}_{slot_idx}"
    image_file = _image_path(item)
    with st.container(key=key, border=False):
        if image_file and Path(image_file).is_file():
            st.image(image_file, width="stretch")
        else:
            st.markdown(
                '<div class="image-placeholder"><div class="ph-mark">IMAGE</div>'
                '<div class="ph-title">图片缺失</div></div>',
                unsafe_allow_html=True,
            )
        role = item.get("role_label") or item.get("category_text") or "单品"
        st.markdown(
            f'<div class="look-slot-id">{e(item.get("id", ""))}{" · 🔒" if locked else ""}</div>'
            f'<div class="look-slot-label">{e(role)}</div>'
            f'<div class="look-slot-desc">{e(item.get("description") or item.get("name") or "（无描述）")}</div>',
            unsafe_allow_html=True,
        )
        notice = (st.session_state.get("look_slot_notice") or {}).get(
            look_lock_key(look_idx, slot_idx)
        )
        if notice:
            st.markdown(f'<div class="look-fallback-note">{e(notice)}</div>', unsafe_allow_html=True)
        swap_col, lock_col = st.columns(2, gap="small")
        with swap_col:
            if st.button(
                "换一个",
                key=f"slot_swap_{look_idx}_{slot_idx}",
                width="stretch",
                help="只替换该位置单品（前端兜底：从当前排序画册选相近单品）",
            ):
                handlers["swap"](look_idx, slot_idx, start=True)
        with lock_col:
            lock_key = (
                f"slot_locked_{look_idx}_{slot_idx}" if locked else f"slot_lock_{look_idx}_{slot_idx}"
            )
            if st.button(
                "已锁定" if locked else "锁定",
                key=lock_key,
                width="stretch",
                help="锁定后整套再生成或换一套时保持该单品不变，并写入下一轮请求约束",
            ):
                handlers["lock"](look_idx, slot_idx, item)
                st.rerun()


def render_look_card(look, index, handlers=None):
    """渲染单套造型手账拼贴卡：标题/标签、单品缩略图与局部操作、方案级操作与折叠理由。"""
    handlers = {**_default_look_handlers(), **(handlers or {})}
    e = lambda s: escape(str(s), quote=True)
    items = look.get("items") or []
    tags = look.get("tags") or []
    fav_key = look_favorite_key(look, index)
    feedback = st.session_state.get("look_feedback") or {}
    vote = feedback.get(index)
    down_open = index in set(st.session_state.get("look_down_open") or [])
    plan_loading = (st.session_state.get("look_plan_loading") or {}).get(index)
    plan_notice = (st.session_state.get("look_plan_notice") or {}).get(index)
    copy_b64 = base64.b64encode(_look_summary_text(look, index).encode("utf-8")).decode()
    score = look.get("score")
    score_html = (
        f" · 匹配 {float(score):.1f}" if isinstance(score, (int, float)) and score else ""
    )
    locks = look_locks()
    locked_count = sum(1 for i in range(len(items)) if look_lock_key(index, i) in locks)
    lock_tip = f" · 🔒 已锁定 {locked_count} 件" if locked_count else ""

    with st.container(key=f"look_plan_{index}", border=False):
        st.markdown(
            f'<div class="look-plan-head" data-look-card="1" data-look-key="{e(fav_key)}">'
            f'<div><div class="look-no">LOOK {index:02d}{e(score_html)}{e(lock_tip)}</div>'
            f'<div class="look-plan-title">{e(look.get("title") or "造型方案")}</div></div></div>'
            f'<span class="look-fav-heart" data-look-key="{e(fav_key)}" role="button" tabindex="0" '
            f'aria-label="收藏这套方案" aria-pressed="false" title="收藏这套">♡</span>',
            unsafe_allow_html=True,
        )
        if tags:
            tag_html = "".join(f'<span class="look-plan-tag">{e(t)}</span>' for t in tags)
            st.markdown(f'<div class="look-plan-tags">{tag_html}</div>', unsafe_allow_html=True)

        if plan_loading:
            st.markdown(
                '<div class="look-plan-loading"><div class="spin-dot"></div>'
                '✎ 正在基于当前方案与约束重新请求…</div>',
                unsafe_allow_html=True,
            )
            started = float(plan_loading.get("at", time.monotonic()))
            if time.monotonic() - started >= LOCAL_SWAP_DELAY:
                handlers["finish_regenerate"](index, plan_loading.get("action"))
                st.rerun()
            return

        if items:
            if len(items) == 1:
                # 单件连衣裙方案：收窄单品卡宽度，避免整栏拉伸过大
                spacer_l, center, spacer_r = st.columns([0.8, 1.25, 0.8], gap="small")
                item_cols = [center]
            else:
                item_cols = st.columns(len(items), gap="small")
            for slot_idx, (col, item) in enumerate(zip(item_cols, items)):
                with col:
                    swap_loading = st.session_state.get("look_swap_loading")
                    if swap_loading == (index, slot_idx):
                        st.markdown(
                            '<div class="look-slot-loading"><div class="spin-dot"></div>'
                            '✎ 正在挑一件相近单品…</div>',
                            unsafe_allow_html=True,
                        )
                        started_at = float(
                            st.session_state.get("look_swap_loading_at", time.monotonic())
                        )
                        if time.monotonic() - started_at >= LOCAL_SWAP_DELAY:
                            handlers["finish_swap"](index, slot_idx)
                            st.rerun()
                        continue
                    _render_look_slot(item, index, slot_idx, handlers)
        else:
            st.markdown(
                '<div class="look-empty-note">这套方案为文字描述，暂未匹配到画册单品编号；'
                '可点击下方「再生成一套」获取图片搭配。</div>',
                unsafe_allow_html=True,
            )

        action_cols = st.columns([1.15, 1.0, 0.78, 0.62, 1.0], gap="small")
        with action_cols[0]:
            st.markdown(
                f'<span class="look-fav-heart look-fav-inline" data-look-key="{e(fav_key)}" '
                f'role="button" tabindex="0" aria-pressed="false" title="收藏这套">♡ 收藏这套</span>',
                unsafe_allow_html=True,
            )
        with action_cols[1]:
            if st.button(
                "再生成一套",
                key=f"plan_regen_{index}",
                width="stretch",
                help="基于当前方案与约束重新请求生成",
            ):
                handlers["regenerate"](index)
        with action_cols[2]:
            up_state = "on" if vote == "up" else "off"
            with st.container(key=f"plan_up_{up_state}_{index}", gap="xsmall"):
                if st.button(
                    "👍" + (" 已赞" if vote == "up" else ""),
                    key=f"plan_up_{index}",
                    width="stretch",
                    help="喜欢这套方案",
                ):
                    handlers["feedback"](index, "up")
                    st.rerun()
        with action_cols[3]:
            down_state = "on" if (vote == "down" or down_open) else "off"
            with st.container(key=f"plan_down_{down_state}_{index}", gap="xsmall"):
                if st.button(
                    "👎",
                    key=f"plan_down_{index}",
                    width="stretch",
                    help="点踩后选择原因，自动按原因调整再生成",
                ):
                    handlers["feedback"](index, "down")
                    st.rerun()
        with action_cols[4]:
            st.markdown(
                f'<span class="look-copy-btn" data-copy-text="{copy_b64}" role="button" tabindex="0">⧉ 复制摘要</span>'
                '<span class="look-copy-tip" style="display:none"></span>',
                unsafe_allow_html=True,
            )

        if down_open:
            with st.container(key=f"look_down_reasons_{index}", gap="xsmall"):
                st.markdown(
                    '<div class="look-down-reasons"><span class="look-down-label">哪里不合适？选一项自动调整</span></div>',
                    unsafe_allow_html=True,
                )
                reason_cols = st.columns(len(LOOK_DOWN_REASONS), gap="small")
                for offset, reason in enumerate(LOOK_DOWN_REASONS):
                    with reason_cols[offset]:
                        if st.button(
                            reason,
                            key=f"plan_reason_{index}_{offset}",
                            width="stretch",
                            help=f"按「{reason}」调整并重新生成这套",
                        ):
                            handlers["feedback"](index, "down", reason)
                            st.rerun()

        if plan_notice:
            st.markdown(f'<span class="look-notice">{e(plan_notice)}</span>', unsafe_allow_html=True)

        reason_text = str(look.get("reason") or "").strip() or "结合当前需求与检索匹配结果为你组合这套搭配。"
        st.markdown(
            f'<div class="look-why-fold">'
            f'<details><summary>展开理由</summary><div class="look-why-full">{e(reason_text)}</div></details>'
            f'<div class="look-why-preview">{e(reason_text)}</div></div>',
            unsafe_allow_html=True,
        )


def render_looks(looks, requirements=None, handlers=None):
    """右侧「造型方案」：手账拼贴卡展示最多 3 套方案，不足时补「再来一套」占位卡。"""
    handlers = {**_default_look_handlers(), **(handlers or {})}
    normalized = normalize_looks(looks)
    title = (
        f"为你推荐的 {len(normalized)} 套造型"
        if normalized
        else "造型方案"
    )
    st.markdown(
        f'<div class="scrap-title">{title} <small>Style Plan</small></div>',
        unsafe_allow_html=True,
    )
    chips = _requirement_chips(requirements)
    if chips:
        chip_html = "".join(
            f'<span class="look-summary-chip">{escape(str(c), quote=True)}</span>' for c in chips
        )
        st.markdown(
            f'<div class="look-summary"><span class="look-summary-label">需求关键词</span>{chip_html}</div>',
            unsafe_allow_html=True,
        )
    if not normalized:
        st.markdown(
            '<div class="look-empty-note">✎ 还没有造型方案便签。<br>'
            '试着在左侧输入需求，例如：<b>“下周去三亚旅游，微胖梨形身材，推荐三套适合拍照的穿搭。”</b>'
            '<br>发送后会按 AI 检索结果重排画册，并在这里贴出 3 套造型。</div>',
            unsafe_allow_html=True,
        )
        if st.button("填入示例需求", key="look_empty_example", width="stretch"):
            st.session_state["consult_draft"] = (
                "下周去三亚旅游，微胖梨形身材，希望推荐三套适合拍照的穿搭。"
            )
            st.rerun()
        return

    for index, look in enumerate(normalized[:3], 1):
        render_look_card(look, index, handlers)

    plan_loading = st.session_state.get("look_plan_loading") or {}
    for index in range(len(normalized) + 1, 4):
        with st.container(key=f"look_more_{index}", border=False):
            if plan_loading.get(index):
                st.markdown(
                    '<div class="look-plan-loading"><div class="spin-dot"></div>'
                    '✎ 正在基于当前需求与约束补充一套…</div>',
                    unsafe_allow_html=True,
                )
                started = float(plan_loading[index].get("at", time.monotonic()))
                if time.monotonic() - started >= LOCAL_SWAP_DELAY:
                    handlers["finish_regenerate"](index, plan_loading[index].get("action"))
                    st.rerun()
            else:
                st.markdown(
                    '<div class="look-more-card"><div class="more-title">✎ 再来一套</div>'
                    '<div class="more-hint">基于当前需求与已锁定单品，再补一套不同搭配</div></div>',
                    unsafe_allow_html=True,
                )
                if st.button("再来一套", key=f"look_more_btn_{index}", width="stretch"):
                    handlers["more"](index)
                    st.rerun()


def render_favorites_view(handlers=None):
    """「我的收藏」Tab：打开手账抽屉的轻量入口，抽屉内容全部来自 localStorage。"""
    st.markdown('<div data-fav-view="1" data-fav-autoopen="1"></div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="scrap-title">♡ 我的收藏 <small>Saved clippings</small></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="fav-hint">收藏保存在当前浏览器，清空缓存或换设备会丢失</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="look-empty-note">✎ 收藏夹已作为手账抽屉打开在页面右侧。<br>'
        '可切换「收藏单品 / 收藏方案」，取消收藏、清空收藏，或导出 JSON 与复制摘要做备份。</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="fav-drawer-btn" data-fav-open role="button" tabindex="0" '
        'style="display:inline-block;margin:.2rem 0 .6rem">♡ 打开我的收藏抽屉</div>',
        unsafe_allow_html=True,
    )
    if st.button("← 返回造型方案", key="fav_back_looks", width="stretch"):
        st.session_state["right_view"] = "looks"
        st.rerun()


WARDROBE_FIT_OPTIONS = ["未知", "宽松", "常规", "修身", "紧身"]


def _wardrobe_items():
    return list(st.session_state.get("wardrobe_items") or [])


def _wardrobe_requirements():
    """衣橱推荐沿用最近一次需求解析结果；没有需求时按已有服装自身标签推断。"""
    return dict(st.session_state.get("looks_requirements") or {})


def _split_chips(text):
    return [part.strip() for part in re.split(r"[、,，/;；\s]+", str(text or "")) if part.strip()]


def _blank_draft(garment_id="upload_manual_001"):
    from modules.wardrobe import manual_features

    return manual_features({}, garment_id=garment_id)


def render_wardrobe_upload():
    """上传 / 识别 / 确认：算法 V4.0 能力 2。"""
    with st.container(key="wardrobe_hero_upload", border=False):
        st.markdown('<div class="wardrobe-title">① 添加我的衣服</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="wardrobe-note">视觉模型只判断<b>品类、颜色、图案、风格、版型、季节</b>；'
            '成分与防水/防风/保暖等性能不做猜测，一律标记为未验证。</div>',
            unsafe_allow_html=True,
        )
        uploaded = st.file_uploader(
            "上传单品照片",
            type=["jpg", "jpeg", "png", "webp"],
            key="wardrobe_upload",
            label_visibility="collapsed",
        )
        upload_col, manual_col = st.columns(2, gap="small")
        with upload_col:
            if st.button(
                "识别这件单品",
                key="wardrobe_recognize",
                width="stretch",
                disabled=uploaded is None,
                help="调用 Qwen-VL 识别上传的服装图片",
            ):
                try:
                    garment_id = f"upload_{int(time.time() * 1000)}"
                    with st.spinner("正在调用 Qwen-VL 识别…"):
                        from modules.wardrobe import recognize_upload

                        draft = recognize_upload(
                            uploaded.getvalue(),
                            uploaded.type or "image/jpeg",
                            garment_id=garment_id,
                        )
                    st.session_state["wardrobe_draft"] = draft
                    st.session_state.pop("wardrobe_error", None)
                except Exception as exc:
                    st.session_state["wardrobe_error"] = str(exc)
                    st.session_state["wardrobe_draft"] = _blank_draft(
                        f"upload_manual_{int(time.time() * 1000)}"
                    )
                st.rerun()
        with manual_col:
            if st.button(
                "手动填写单品",
                key="wardrobe_manual",
                width="stretch",
                help="不调用视觉模型，直接填写品类 / 颜色 / 风格",
            ):
                st.session_state["wardrobe_draft"] = _blank_draft(
                    f"upload_manual_{int(time.time() * 1000)}"
                )
                st.rerun()

        error = st.session_state.get("wardrobe_error")
        if error:
            st.warning(f"图片识别失败：{error}\n\n可在下方手动填写关键属性后加入衣橱。")

    draft = st.session_state.get("wardrobe_draft")
    if not isinstance(draft, dict):
        return

    from modules.wardrobe import DB_CATEGORIES, SEASONS, STYLES, confirm_features

    st.markdown('<div class="wardrobe-title">② 确认识别结果</div>', unsafe_allow_html=True)
    image_file = draft.get("image_file") or ""
    preview_col, form_col = st.columns([1, 1.6], gap="medium")
    with preview_col:
        if image_file and Path(image_file).is_file():
            st.image(image_file, width="stretch")
        else:
            st.markdown(
                '<div class="image-placeholder"><div class="ph-mark">PHOTO</div>'
                '<div class="ph-title">未上传图片</div>'
                '<div class="ph-note">手动填写模式</div></div>',
                unsafe_allow_html=True,
            )
    with form_col:
        category = str(draft.get("category") or "")
        fit = str(draft.get("fit") or "未知")
        with st.form("wardrobe_edit_form", clear_on_submit=False, border=False):
            name = st.text_input("名称", value=str(draft.get("name") or ""), key="wardrobe_edit_name")
            edit_category = st.selectbox(
                "品类",
                DB_CATEGORIES,
                index=DB_CATEGORIES.index(category) if category in DB_CATEGORIES else 0,
                key="wardrobe_edit_category",
                help="下拉框为数据库受控品类，选择后才会参与互补与整套推荐",
            )
            colors = st.text_input(
                "颜色（多个用顿号分隔）",
                value="、".join(draft.get("color") or []),
                key="wardrobe_edit_color",
            )
            pattern = st.text_input("图案 / 表面效果", value=str(draft.get("pattern") or ""), key="wardrobe_edit_pattern")
            styles = st.multiselect(
                "风格",
                STYLES,
                default=[s for s in (draft.get("style") or []) if s in STYLES],
                key="wardrobe_edit_style",
            )
            edit_fit = st.selectbox(
                "版型",
                WARDROBE_FIT_OPTIONS,
                index=WARDROBE_FIT_OPTIONS.index(fit) if fit in WARDROBE_FIT_OPTIONS else 0,
                key="wardrobe_edit_fit",
            )
            seasons = st.multiselect(
                "适用季节",
                SEASONS,
                default=[s for s in (draft.get("season") or []) if s in SEASONS],
                key="wardrobe_edit_season",
            )
            st.caption("成分与性能：未验证（视觉模型不猜测，避免误判）")
            submitted = st.form_submit_button("确认并加入衣橱", type="primary", width="stretch")
        if submitted:
            edits = {
                "name": name.strip(),
                "category": edit_category,
                "color": _split_chips(colors),
                "pattern": pattern.strip() or None,
                "style": styles,
                "fit": None if edit_fit == "未知" else edit_fit,
                "season": seasons,
            }
            confirmed = confirm_features(draft, edits)
            if not confirmed.get("category"):
                st.warning("请先选择品类，再确认加入衣橱。")
            else:
                from modules.wardrobe import add_features_to_wardrobe

                st.session_state["wardrobe_items"] = add_features_to_wardrobe(
                    confirmed, _wardrobe_items()
                )
                st.session_state["wardrobe_draft"] = None
                st.session_state.pop("wardrobe_error", None)
                st.session_state["wardrobe_notice"] = f"已加入衣橱：{confirmed.get('name')}"
                st.rerun()


def render_wardrobe_items():
    """衣橱清单：已有单品缩略图、可移除。"""
    items = _wardrobe_items()
    st.markdown(
        f'<div class="wardrobe-title">③ 我的衣橱（{len(items)} 件）</div>',
        unsafe_allow_html=True,
    )
    if not items:
        st.markdown(
            '<div class="look-empty-note">✎ 衣橱还是空的。上传一件衣服的照片，'
            '或到「服装画册」打开单品详情后点击「加入我的衣橱」。</div>',
            unsafe_allow_html=True,
        )
        return

    for row_start in range(0, len(items), 3):
        row = items[row_start : row_start + 3]
        cols = st.columns(3, gap="medium")
        for offset, item in enumerate(row):
            with cols[offset]:
                with st.container(key=f"wardrobe_item_{row_start + offset}", border=True):
                    image_file = _image_path(item)
                    if image_file and Path(image_file).is_file():
                        st.image(image_file, width="stretch")
                    else:
                        st.markdown(
                            '<div class="image-placeholder"><div class="ph-mark">ITEM</div>'
                            '<div class="ph-title">无图片</div></div>',
                            unsafe_allow_html=True,
                        )
                    st.markdown(
                        f'<div class="wardrobe-item-name">{escape(str(item.get("name") or item.get("id")), quote=True)}</div>'
                        f'<div class="wardrobe-item-meta">{escape(str(item.get("category") or ""), quote=True)}'
                        f' · {escape(str(item.get("color") or "颜色未知"), quote=True)}'
                        f' · {escape(str(item.get("fit") or "版型未标注"), quote=True)}</div>',
                        unsafe_allow_html=True,
                    )
                    if st.button("移出衣橱", key=f"wardrobe_remove_{row_start + offset}", width="stretch"):
                        st.session_state["wardrobe_items"] = [
                            it for j, it in enumerate(items) if j != row_start + offset
                        ]
                        st.session_state["wardrobe_complementary"] = None
                        st.session_state["wardrobe_outfits"] = None
                        st.rerun()


def _render_wardrobe_suggestion(record, key_suffix):
    """互补单品卡片：图片 + 名称 + 品类/颜色 + 匹配分 + 搭配理由。"""
    e = lambda s: escape(str(s), quote=True)
    image_file = _image_path(record)
    if image_file and Path(image_file).is_file():
        st.image(image_file, width="stretch")
    else:
        st.markdown(
            '<div class="image-placeholder"><div class="ph-mark">ITEM</div>'
            '<div class="ph-title">无图片</div></div>',
            unsafe_allow_html=True,
        )
    reasons = [str(r) for r in (record.get("reasons") or []) if "「」" not in str(r)][:2]
    reason_html = "".join(f'<div>· {e(r)}</div>' for r in reasons)
    cautions = [str(c) for c in (record.get("cautions") or [])][:1]
    caution_html = "".join(f'<div class="wardrobe-note">{e(c)}</div>' for c in cautions)
    st.markdown(
        f'<div class="wardrobe-item-name">{e(record.get("name") or record.get("id"))}</div>'
        f'<div class="wardrobe-item-meta">{e(record.get("category") or "")} · {e(record.get("color") or "")}'
        f' <span class="wardrobe-score">匹配 {float(record.get("score") or 0):.1f}</span></div>'
        f'<div class="wardrobe-item-meta">{reason_html}</div>{caution_html}',
        unsafe_allow_html=True,
    )
    if st.button("加入衣橱", key=f"wardrobe_add_{key_suffix}", width="stretch"):
        from modules.wardrobe import add_catalog_item_to_wardrobe

        st.session_state["wardrobe_items"] = add_catalog_item_to_wardrobe(
            record, _wardrobe_items()
        )
        st.session_state["wardrobe_notice"] = f"已加入衣橱：{record.get('name')}"
        st.rerun()


def render_wardrobe():
    """「我的衣橱」视图：图片识别 → 已确认服装 → 互补单品 / 整套方案（能力 2/3/4）。"""
    st.markdown(
        '<div class="scrap-title">我的衣橱 <small>My Wardrobe</small></div>',
        unsafe_allow_html=True,
    )
    notice = st.session_state.pop("wardrobe_notice", "")
    if notice:
        st.success(notice, icon="✅")

    render_wardrobe_upload()
    st.markdown('<div style="height:.4rem"></div>', unsafe_allow_html=True)
    render_wardrobe_items()

    items = _wardrobe_items()
    st.markdown('<div class="wardrobe-title">④ 基于我的衣橱做推荐</div>', unsafe_allow_html=True)
    action_cols = st.columns([1, 1, 1], gap="small")
    with action_cols[0]:
        if st.button(
            "推荐互补单品",
            key="wardrobe_run_complementary",
            width="stretch",
            disabled=not items,
            help="算法 V4.0 能力 3：按缺少的角色推荐可搭配的单品",
        ):
            from modules.wardrobe import complementary_for

            try:
                with st.spinner("正在计算互补单品…"):
                    st.session_state["wardrobe_complementary"] = complementary_for(
                        items, _wardrobe_requirements()
                    )
            except Exception as exc:
                st.error(f"互补单品推荐失败：{exc}")
            st.rerun()
    with action_cols[1]:
        if st.button(
            "生成整套方案",
            key="wardrobe_run_outfits",
            width="stretch",
            disabled=not items,
            help="算法 V4.0 能力 4：用你的衣服 + 数据库单品组合整套穿搭",
        ):
            from modules.wardrobe import outfits_for

            try:
                with st.spinner("正在组合整套方案…"):
                    st.session_state["wardrobe_outfits"] = outfits_for(
                        items, _wardrobe_requirements()
                    )
            except Exception as exc:
                st.error(f"整套方案生成失败：{exc}")
            st.rerun()
    with action_cols[2]:
        if st.button(
            "清空衣橱",
            key="wardrobe_clear",
            width="stretch",
            disabled=not items,
        ):
            st.session_state["wardrobe_items"] = []
            st.session_state["wardrobe_complementary"] = None
            st.session_state["wardrobe_outfits"] = None
            st.rerun()

    requirements = _wardrobe_requirements()
    if requirements:
        chips = _requirement_chips(requirements)
        if chips:
            chip_html = "".join(
                f'<span class="wardrobe-chip">{escape(str(c), quote=True)}</span>' for c in chips
            )
            st.markdown(
                f'<div class="wardrobe-item-meta">当前需求关键词：{chip_html}</div>',
                unsafe_allow_html=True,
            )
    else:
        st.caption("尚未解析文字需求，当前按已有服装自身的颜色 / 风格 / 季节推断搭配。")

    complementary = st.session_state.get("wardrobe_complementary")
    if isinstance(complementary, dict):
        st.markdown('<div class="wardrobe-title">互补单品推荐</div>', unsafe_allow_html=True)
        for note in complementary.get("notes") or []:
            st.markdown(f'<div class="wardrobe-note">{escape(str(note), quote=True)}</div>', unsafe_allow_html=True)
        recommendations = complementary.get("recommendations") or {}
        if not recommendations:
            st.markdown(
                '<div class="look-empty-note">✎ 当前衣橱已覆盖主要角色，暂无必须补充的品类。</div>',
                unsafe_allow_html=True,
            )
        for role, records in recommendations.items():
            role_title = {
                "上装": "上装", "下装": "下装", "外搭": "外层叠穿",
                "连身": "连身单品", "袜类": "袜类",
            }.get(role, role)
            st.markdown(
                f'<div class="wardrobe-item-name">缺少的{role_title} · 推荐 {len(records)} 件</div>',
                unsafe_allow_html=True,
            )
            cols = st.columns(min(3, max(1, len(records))), gap="medium")
            for idx, record in enumerate(records):
                with cols[idx % len(cols)]:
                    with st.container(key=f"wardrobe_comp_{role}_{idx}", border=True):
                        _render_wardrobe_suggestion(record, f"{role}_{idx}")
        for note in complementary.get("limitations") or []:
            st.caption(f"· {note}")

    outfits = st.session_state.get("wardrobe_outfits")
    if isinstance(outfits, dict):
        st.markdown('<div class="wardrobe-title">整套穿搭方案</div>', unsafe_allow_html=True)
        for note in outfits.get("notes") or []:
            st.markdown(f'<div class="wardrobe-note">{escape(str(note), quote=True)}</div>', unsafe_allow_html=True)
        for look_idx, record in enumerate(outfits.get("recommendations") or [], 1):
            with st.container(key=f"wardrobe_look_{look_idx}", border=True):
                st.markdown(
                    f'<div class="look-no">LOOK {look_idx:02d} · 场景 {escape(str(record.get("scene") or "—"), quote=True)}'
                    f' <span class="wardrobe-score">匹配 {float(record.get("score") or 0):.1f}</span></div>'
                    f'<div class="look-plan-title">{escape(str(record.get("title") or "整套方案"), quote=True)}</div>',
                    unsafe_allow_html=True,
                )
                entries = record.get("items") or []
                if entries:
                    cols = st.columns(min(3, len(entries)), gap="small")
                    for idx, entry in enumerate(entries):
                        with cols[idx % len(cols)]:
                            image_file = _image_path(entry)
                            if image_file and Path(image_file).is_file():
                                st.image(image_file, width="stretch")
                            else:
                                st.markdown(
                                    '<div class="image-placeholder"><div class="ph-mark">ITEM</div>'
                                    '<div class="ph-title">无图片</div></div>',
                                    unsafe_allow_html=True,
                                )
                            status = str(entry.get("status") or "")
                            status_cls = (
                                "wardrobe-status-own" if status == "已有单品" else "wardrobe-status-suggest"
                            )
                            st.markdown(
                                f'<div class="wardrobe-item-name">{escape(str(entry.get("name") or entry.get("item_id")), quote=True)}</div>'
                                f'<div class="wardrobe-item-meta">'
                                f'<span class="wardrobe-status {status_cls}">{escape(status, quote=True)}</span>'
                                f'{escape(str(entry.get("category") or ""), quote=True)} · '
                                f'{escape(str(entry.get("color") or ""), quote=True)}</div>',
                                unsafe_allow_html=True,
                            )
                reasons = [str(r) for r in (record.get("reasons") or [])][:4]
                if reasons:
                    st.markdown(
                        "".join(f"- {escape(r)}" for r in reasons)
                    )
                for caution in record.get("cautions") or []:
                    st.caption(f"· {caution}")
        for note in outfits.get("limitations") or []:
            st.caption(f"· {note}")


def render_page(
    init_history,
    render_history,
    quick_prompts,
    handle_input,
    followup_prompts=None,
    followup_handler=None,
    look_handlers=None,
):
    st.set_page_config(page_title="AI 个性化穿搭助手", page_icon="👗", layout="wide", initial_sidebar_state="collapsed")
    st.markdown(styles(), unsafe_allow_html=True)
    st.markdown(theme(), unsafe_allow_html=True)
    st.markdown(hero_depth(), unsafe_allow_html=True)
    init_history()
    st.session_state.setdefault("right_view", "catalog")
    # 本机收藏：注入脚本 + 当前可见单品/造型的最小快照（缩略图 data URI）
    catalog_map, look_map = build_favorite_maps(looks=st.session_state.get("looks"))
    with st.container(key="fav_sync_host", border=False):
        if hasattr(st, "iframe"):
            st.iframe(_favorites_script(catalog_map, look_map), height=1)
        else:
            components.html(_favorites_script(catalog_map, look_map), height=1)
    st.markdown('<div class="scrap-hero"><div class="fabric-strip"></div><div class="scrap-heading">'
                '<div class="scrap-kicker">My Styling Journal</div><div class="scrap-stamp">✿ Lookbook</div>'
                '<h1>AI 个性化穿搭助手</h1><p>收集穿搭灵感，记录属于你的每日造型。</p>'
                '<div class="scrap-fav-entry" data-fav-open role="button" tabindex="0" '
                'title="打开本机收藏抽屉">♡ 我的收藏 <b data-fav-open-count>0</b></div></div></div>',
                unsafe_allow_html=True)
    chat, looks = st.columns([.9, 2.1], gap="large")
    with chat:
        st.markdown('<div class="scrap-title">穿搭咨询 <small>Styling notes</small></div>', unsafe_allow_html=True)
        generating = bool(st.session_state.get("consult_generating"))
        with st.container(height=360, border=False, autoscroll=True, key="chat_history"):
            render_history()
            if generating:
                with st.container(key="note_generating", border=False):
                    st.markdown('<div class="journal-note-head">✎ 正在整理穿搭笔记 <span>Generating</span></div>', unsafe_allow_html=True)
                    st.caption("正在解析需求、重排画册并生成 3 套造型，请稍候…")
        with st.container(key="consult_dock", gap="small", border=False):
            if not generating and any(
                str(m.get("kind")) == "ai" for m in st.session_state.get("messages") or []
            ):
                render_followups(followup_prompts or [], followup_handler or (lambda *_: None))
            with st.container(key="quick_prompt_bar", gap="small"):
                st.caption("快捷灵感 · 点击填入输入框，可继续编辑")
                quick_prompts(disabled=generating)
            render_conditions(disabled=generating)
            render_reference_items(disabled=generating)
            with st.form("chat_form", clear_on_submit=True, border=False):
                value = st.text_input(
                    "穿搭需求",
                    placeholder="描述场景、天气或风格偏好",
                    label_visibility="collapsed",
                    key="consult_draft",
                    disabled=generating,
                )
                submitted = st.form_submit_button(
                    "生成中…" if generating else "发送需求 →",
                    type="primary",
                    width="stretch",
                    disabled=generating,
                )
            if submitted and not generating:
                st.session_state["consult_pending"] = {"text": value or "", "followup": None}
                st.session_state["consult_generating"] = True
                st.rerun()
        if generating:
            pending = st.session_state.pop("consult_pending", None)
            ok, tip = (True, "") if pending is None else handle_input(
                pending.get("text", ""), pending.get("followup")
            )
            st.session_state["consult_generating"] = False
            if not ok:
                st.warning(tip)
            st.rerun()
    with looks:
        current_looks = normalize_looks(st.session_state.get("looks"))
        view = st.session_state.get("right_view", "catalog")
        if view not in ("looks", "catalog", "wardrobe", "favorites"):
            view = "catalog"
        render_view_tabs(view, len(current_looks), len(_wardrobe_items()))
        if view == "looks":
            render_looks(
                current_looks,
                st.session_state.get("looks_requirements"),
                handlers=look_handlers,
            )
            if st.button("浏览全部服装画册 →", key="show_catalog_btn", width="stretch"):
                st.session_state["right_view"] = "catalog"
                st.rerun()
        elif view == "wardrobe":
            render_wardrobe()
        elif view == "favorites":
            render_favorites_view(handlers=look_handlers)
        else:
            st.markdown(
                '<div class="scrap-title">服装画册 <small>Lookbook · database items</small></div>',
                unsafe_allow_html=True,
            )
            if current_looks and st.button("← 查看为你推荐的造型", key="show_looks_btn", width="stretch"):
                st.session_state["right_view"] = "looks"
                st.rerun()
            render_catalog()
