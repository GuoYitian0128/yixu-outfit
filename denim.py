import base64


def image(svg):
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def theme():
    denim = image("""<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">
    <rect width="16" height="16" fill="#f3f6f9"/>
    <path d="M-2 4l6-6M-2 10l12-12M0 16L16 0M6 16l12-12" stroke="#d6e0e8" stroke-width="1.4" opacity=".55"/>
    <path d="M0 5l5-5M0 11l11-11M5 16l11-11" stroke="#ffffff" stroke-width="1" opacity=".85"/>
    </svg>""")
    plaid = image("""<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40">
    <rect width="40" height="40" fill="#f3d9e3"/>
    <path d="M10 0v40M30 0v40M0 10h40M0 30h40" stroke="#d797b3" stroke-width="8" opacity=".48"/>
    <path d="M0 0h40M0 0v40M20 0v40M0 20h40" stroke="#fff5f8" stroke-width="2"/>
    <path d="M5 0v40M0 5h40" stroke="#b7809a" stroke-width=".7"/>
    </svg>""")
    header = image("""<svg xmlns="http://www.w3.org/2000/svg" width="720" height="200" viewBox="0 0 720 200">
    <defs>
      <pattern id="d" width="8" height="8" patternUnits="userSpaceOnUse">
        <rect width="8" height="8" fill="#294862"/>
        <path d="M-2 2l4-4M-2 6L6-2M0 8L8 0M4 10l6-6" stroke="#7798b0" stroke-width="2"/>
        <path d="M0 4l4-4M4 8l4-4" stroke="#b8c9d1" stroke-width=".8"/>
      </pattern>
      <pattern id="p" width="30" height="30" patternUnits="userSpaceOnUse">
        <rect width="30" height="30" fill="#efd2df"/>
        <path d="M8 0v30M23 0v30M0 8h30M0 23h30" stroke="#ce8fa9" stroke-width="6" opacity=".55"/>
        <path d="M0 0h30M0 0v30M15 0v30M0 15h30" stroke="#fff0f6" stroke-width="1.5"/>
      </pattern>
    </defs>
    <rect width="720" height="200" fill="url(#d)"/>
    <path d="M0 0h158l-12 75L0 91z M550 0h170v94l-166 15z M413 143l107-13 5 70H410z" fill="url(#p)"/>
    <path d="M0 87l145-17 12-70M550 0l4 104 166-14M413 143l107-13 5 70" fill="none" stroke="#f7d9e6" stroke-width="3" stroke-dasharray="5 4"/>
    <g transform="translate(613 104) rotate(-12)">
      <path d="M-52-30l100-4 7 76-56 24-51-22z" fill="url(#d)" stroke="#e4adc6" stroke-width="5"/>
      <path d="M-44-22l85-4 6 61-48 21-44-18z" fill="none" stroke="#f4dae5" stroke-width="2" stroke-dasharray="4 3"/>
      <g transform="translate(0 5)" fill="url(#p)" stroke="#f8dfeb" stroke-width="2">
        <path d="M0 0C-21-33-44-36-39-9Q-37 3-12 8C-43 3-35 31-16 26L0 11 16 26C35 31 43 3 12 8Q37 3 39-9C44-36 21-33 0 0z"/>
        <ellipse cy="6" rx="3" ry="13" fill="#bd819d"/>
      </g>
    </g>
    <g transform="translate(190 136)">
      <circle r="19" fill="#e8a9c4" stroke="#a76c89" stroke-width="2"/>
      <circle r="14" fill="none" stroke="#d38bac"/>
      <path d="M-5-5l10 10m0-10-10 10" stroke="#fff1f6" stroke-width="3"/>
    </g>
    <path d="M0 194h720" stroke="#e9c1d4" stroke-width="4" stroke-dasharray="5 4"/>
    </svg>""")
    return """
    <style>
    .stApp{background-color:#f3f6f9!important;background-image:url(DENIM)!important;background-size:16px 16px!important;color:#31485e}
    .block-container{max-width:1500px;padding:1.5rem 2.6rem 2.5rem!important}
    .scrap-hero{background:#fbeef3;border:1px solid #e4c0d1;border-radius:5px;overflow:hidden;box-shadow:0 4px 14px #142a4020}
    .fabric-strip{position:relative;height:105px;background-image:url(HEADER)!important;background-size:cover!important;background-position:center 48%;border-bottom:2px dashed #e8c6d5}
    .fabric-strip:after{content:"";position:absolute;inset:0;background:#fff6f9;opacity:.58;pointer-events:none}
    .scrap-heading{background:#fff8fa;padding:1rem 1.6rem 1.2rem;border-top:1px solid #ecd2dd}
    .scrap-heading h1{color:#2f4a63;font-family:"Microsoft YaHei",serif;font-weight:700}
    .scrap-kicker{color:#a86e88;font-size:1rem}
    .scrap-stamp{background-image:url(PLAID);border:2px dashed #c393a8;color:#7c5069;box-shadow:2px 3px 0 #c9a2b540}
    .scrap-title{color:#31485e;border-bottom:1px dashed #b9c9d6;padding:.2rem 0 .55rem;text-shadow:none}
    .scrap-title small{color:#8096a9;text-shadow:none}
    .st-key-chat_history{background:#fff6f9;border:1px dashed #d4aabd;border-radius:5px;box-shadow:2px 3px 0 #1d364b24}
    .st-key-quick_prompt_bar button{background-color:#f8e6ee!important;background-image:url(PLAID)!important;background-blend-mode:soft-light;border:1px solid #d2aabb;color:#5f4759;border-radius:4px;font-weight:600}
    [data-testid="stFormSubmitButton"] button{background:#4a6b88!important;border:1px dashed #c3d3df!important;color:#fff;border-radius:4px}
    [data-testid="stTextInput"] [data-baseweb="input"]{background:#fffafc;border-color:#d0b3c2}
    [class*="st-key-rec_card_"]{background:#fff8fa!important;border:1px dashed #d1a8ba!important;box-shadow:2px 3px 0 #1a304620!important;border-radius:4px!important}
    [class*="st-key-rec_card_"]:before{background-image:url(PLAID)!important;background-color:#eabbd1;width:29%;height:17px;transform:rotate(-7deg);opacity:.8}
    [class*="st-key-rec_card_"] .fashion-art{border:2px solid #5f7d99;outline:2px dashed #d9b3c4;outline-offset:-6px}
    .look-no{color:#a06b84}
    .look-heading,.details{color:#31485e}
    .tag{background:#e3edf5;border:1px solid #b3c6d6;color:#3a566d}
    .tag:nth-child(2){background:#f6e2ec;color:#85566b;border-color:#d8afc1}
    .tag:nth-child(3){background:#ece4f0;color:#6a5577;border-color:#c6b4d1}
    .why{border-color:#d8bcc9}
    .stCaptionContainer{color:#72869a}
    .st-key-quick_prompt_bar .stCaptionContainer{color:#72869a}
    .detail-label,.items,.why{color:#4d4356}
    </style>
    """.replace("DENIM", denim).replace("PLAID", plaid).replace("HEADER", header)
