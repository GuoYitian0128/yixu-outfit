import base64

def uri(s):
    return "data:image/svg+xml;base64," + base64.b64encode(s.encode()).decode()

def hero_depth():
    defs = """<defs><pattern id="d" width="8" height="8" patternUnits="userSpaceOnUse"><rect width="8" height="8" fill="#294660"/><path d="M-2 2l4-4M-2 6L6-2M0 8L8 0M4 10l6-6" stroke="#7897ac" stroke-width="2"/></pattern><pattern id="p" width="32" height="32" patternUnits="userSpaceOnUse"><rect width="32" height="32" fill="#f3d4e1"/><path d="M8 0v32M24 0v32M0 8h32M0 24h32" stroke="#ca88a6" stroke-width="6" opacity=".48"/><path d="M0 0h32M0 0v32M16 0v32M0 16h32" stroke="#fff1f7" stroke-width="1.5"/></pattern></defs>"""
    banner = uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 180">{defs}<rect width="1000" height="180" fill="url(#d)"/><path d="M0 0h190l-9 69L0 84z M780 0h220v180H855l-14-94z" fill="url(#p)"/><path d="M0 80l179-15 10-65M780 0l61 86 14 94M368 0l-9 180M0 174h1000" stroke="#eec5d7" stroke-width="3" stroke-dasharray="5 4" fill="none"/><path d="M35 64l120-14-4 63-53 32-56-20z" fill="url(#d)" stroke="#e6b6ce" stroke-width="5"/><circle cx="474" cy="84" r="20" fill="#e5a6c0" stroke="#ac6c8c" stroke-width="2"/><path d="M464 74l20 20m0-20-20 20" stroke="#fff3f8" stroke-width="3"/></svg>')
    wing = "M0 0C-23-38-64-75-95-63Q-113-48-91-16L-48 14Q-95 9-78 43Q-59 69-18 33L0 13 18 33Q59 69 78 43 95 9 48 14L91-16Q113-48 95-63C64-75 23-38 0 0z"
    butterfly = uri(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 170">{defs}<g transform="translate(120 79) rotate(-10)"><path d="{wing}" transform="translate(2 5)" fill="#925b79" stroke="#925b79" stroke-width="5"/><path d="{wing}" fill="url(#p)" stroke="#f9deeb" stroke-width="4"/><path d="M-6 1Q-38-32-88-48M-5 9Q-40 18-65 39M6 1Q38-32 88-48M5 9Q40 18 65 39" stroke="#a46f8a" stroke-width="1.5" stroke-dasharray="3 3" fill="none"/><ellipse cy="9" rx="6" ry="21" fill="#bb7c9a" stroke="#f6cfe1" stroke-width="2"/></g></svg>')
    return f"""<style>
    .scrap-hero{{overflow:visible!important;position:relative!important;isolation:isolate}}
    .scrap-hero .fabric-strip{{height:clamp(110px,15vw,205px)!important;position:relative!important;overflow:visible!important;z-index:3;background-image:url({banner})!important;background-size:100% 100%!important;background-position:center!important;border-radius:5px 5px 0 0}}
    .scrap-hero .fabric-strip:after{{content:""!important;position:absolute!important;inset:auto 9% -24% auto!important;width:clamp(100px,22vw,310px);aspect-ratio:240/170;height:auto!important;background:transparent url({butterfly}) center/contain no-repeat!important;opacity:1!important;transform:rotate(-8deg);filter:drop-shadow(4px 9px 5px #26334b88);z-index:5;pointer-events:none}}
    .scrap-hero .scrap-heading{{position:relative;z-index:1}}
    </style>"""
