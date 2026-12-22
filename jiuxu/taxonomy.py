# -*- coding: utf-8 -*-
"""受控词表：品类、角色、场景、风格、季节、颜色、功能。

词表与「衣序_穿搭数据库」的实际取值对齐，避免算法与数据脱节。
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

# ============================================================
# 1. 品类
# ============================================================

# 数据库中出现过的真实品类
DB_CATEGORIES = [
    "上衣", "T恤", "衬衫", "针织衫", "卫衣", "拉链卫衣", "背心", "马甲",
    "夹克", "大衣", "翻领外套", "开衫",
    "长裤", "牛仔裤", "西裤", "工装裤", "运动裤", "紧身裤", "短裤",
    "半身裙", "连衣裙", "衬衫裙", "连体裤",
    "连裤袜", "长筒袜",
]

# 用户/模型常用说法 -> 数据库品类
CATEGORY_ALIASES: Dict[str, List[str]] = {
    "上衣": ["上衣", "T恤", "衬衫", "针织衫", "卫衣", "背心", "针织上衣"],
    "top": ["上衣"],
    "T恤": ["T恤", "上衣"],
    "t恤": ["T恤", "上衣"],
    "短袖": ["T恤", "上衣"],
    "衬衫": ["衬衫"],
    "shirt": ["衬衫"],
    "针织衫": ["针织衫"],
    "毛衣": ["针织衫"],
    "毛衫": ["针织衫"],
    "sweater": ["针织衫"],
    "卫衣": ["卫衣", "拉链卫衣"],
    "连帽卫衣": ["卫衣", "拉链卫衣"],
    "hoodie": ["卫衣", "拉链卫衣"],
    "背心": ["背心"],
    "吊带": ["背心"],
    "吊带上衣": ["背心"],
    "马甲": ["马甲"],
    "夹克": ["夹克"],
    "外套": ["夹克", "大衣", "翻领外套", "开衫"],
    "jacket": ["夹克"],
    "羽绒服": ["夹克", "大衣"],
    "棉服": ["夹克", "大衣"],
    "大衣": ["大衣"],
    "毛呢大衣": ["大衣"],
    "coat": ["大衣"],
    "翻领外套": ["翻领外套"],
    "西装": ["翻领外套"],
    "西装外套": ["翻领外套"],
    "小西装": ["翻领外套"],
    "开衫": ["开衫"],
    "cardigan": ["开衫"],
    "长裤": ["长裤", "西裤", "工装裤", "运动裤", "牛仔裤"],
    "裤子": ["长裤", "牛仔裤", "西裤", "工装裤", "运动裤", "紧身裤", "短裤"],
    "pants": ["长裤", "牛仔裤", "西裤", "工装裤", "运动裤"],
    "休闲裤": ["长裤"],
    "阔腿裤": ["长裤", "西裤"],
    "直筒裤": ["长裤", "牛仔裤"],
    "牛仔裤": ["牛仔裤"],
    "jeans": ["牛仔裤"],
    "西裤": ["西裤"],
    "工装裤": ["工装裤"],
    "运动裤": ["运动裤"],
    "运动长裤": ["运动裤"],
    "跑步裤": ["运动裤"],
    "紧身裤": ["紧身裤"],
    "打底裤": ["紧身裤"],
    "leggings": ["紧身裤"],
    "瑜伽裤": ["紧身裤"],
    "短裤": ["短裤"],
    "shorts": ["短裤"],
    "半身裙": ["半身裙"],
    "裙子": ["半身裙", "连衣裙", "衬衫裙"],
    "A字裙": ["半身裙"],
    "skirt": ["半身裙"],
    "连衣裙": ["连衣裙", "衬衫裙"],
    "dress": ["连衣裙", "衬衫裙"],
    "衬衫裙": ["衬衫裙", "连衣裙"],
    "连体裤": ["连体裤"],
    "连体服": ["连体裤"],
    "连裤袜": ["连裤袜"],
    "丝袜": ["连裤袜"],
    "长筒袜": ["长筒袜", "连裤袜"],
    "袜子": ["长筒袜", "连裤袜"],
    "鞋": [],
    "鞋子": [],
    "运动鞋": [],
    "靴子": [],
    "包": [],
    "帽子": [],
    "配饰": [],
}

# 近似品类：用户要 A，数据库只有 B 时仍算相关候选
CATEGORY_NEAR_MATCH: Dict[str, List[str]] = {
    "长裤": ["牛仔裤", "西裤", "工装裤", "运动裤"],
    "裤子": ["长裤"],
    "半身裙": ["连衣裙", "衬衫裙"],
    "连衣裙": ["半身裙", "衬衫裙"],
    "衬衫": ["衬衫裙", "上衣"],
    "针织衫": ["上衣"],
    "T恤": ["上衣"],
    "卫衣": ["拉链卫衣", "上衣"],
    "夹克": ["翻领外套", "大衣"],
    "大衣": ["夹克", "翻领外套"],
    "翻领外套": ["夹克", "大衣"],
    "开衫": ["针织衫", "夹克"],
    "背心": ["马甲", "T恤"],
    "短裤": ["半身裙"],
}

# 品类 -> 家族（用于跨品类相似度，例如针织衫与上衣同族）
CATEGORY_FAMILY: Dict[str, str] = {
    "上衣": "top",
    "T恤": "top",
    "衬衫": "top",
    "针织衫": "top",
    "卫衣": "top",
    "拉链卫衣": "top",
    "背心": "top",
    "马甲": "outer",
    "夹克": "outer",
    "大衣": "outer",
    "翻领外套": "outer",
    "开衫": "outer",
    "长裤": "bottom",
    "牛仔裤": "bottom",
    "西裤": "bottom",
    "工装裤": "bottom",
    "运动裤": "bottom",
    "紧身裤": "bottom",
    "短裤": "bottom",
    "半身裙": "bottom",
    "连衣裙": "dress",
    "衬衫裙": "dress",
    "连体裤": "dress",
    "连裤袜": "legwear",
    "长筒袜": "legwear",
}

CATEGORY_ENGLISH: Dict[str, List[str]] = {
    "上衣": ["top", "shirt", "tee", "blouse", "jersey"],
    "T恤": ["t-shirt", "tee", "t shirt"],
    "衬衫": ["shirt", "button-down", "blouse"],
    "针织衫": ["sweater", "knitwear", "jumper", "knitted top"],
    "卫衣": ["sweatshirt", "hoodie"],
    "拉链卫衣": ["zip hoodie", "zip sweatshirt"],
    "背心": ["vest", "tank top", "sleeveless top", "camisole"],
    "马甲": ["bodywarmer", "waistcoat"],
    "夹克": ["jacket", "bomber", "shell jacket"],
    "大衣": ["coat", "overcoat", "wool coat"],
    "翻领外套": ["blazer", "tailored jacket", "lapel jacket"],
    "开衫": ["cardigan"],
    "长裤": ["trousers", "pants", "joggers"],
    "牛仔裤": ["jeans", "denim"],
    "西裤": ["tailored trousers", "dress pants"],
    "工装裤": ["cargo trousers", "cargo pants"],
    "运动裤": ["track pants", "sports trousers", "joggers"],
    "紧身裤": ["leggings", "tights", "compression pants"],
    "短裤": ["shorts"],
    "半身裙": ["skirt"],
    "连衣裙": ["dress"],
    "衬衫裙": ["shirt dress"],
    "连体裤": ["jumpsuit", "playsuit"],
    "连裤袜": ["tights", "pantyhose"],
    "长筒袜": ["socks", "knee socks"],
}

# ============================================================
# 2. 角色与搭配关系
# ============================================================

ROLES = ["上装", "下装", "外搭", "连身", "袜类"]

ROLE_LABEL = {
    "上装": "上装",
    "下装": "下装",
    "外搭": "外层叠穿",
    "连身": "连身单品",
    "袜类": "袜类",
}

# 已有某角色时，需要补充的角色
ROLE_COMPLEMENTS: Dict[str, List[str]] = {
    "上装": ["下装", "外搭"],
    "下装": ["上装", "外搭"],
    "连身": ["外搭", "袜类"],
    "外搭": ["上装", "下装", "连身"],
    "袜类": ["上装", "下装", "连身"],
}

# 推荐优先级（越小越优先）
ROLE_PRIORITY = {"下装": 1, "上装": 1, "外搭": 2, "连身": 2, "袜类": 3}

# 只有这些场景适合露腿单品配袜类
LEGWEAR_FRIENDLY_SCENES = {"城市漫步", "约会聚餐", "朋友聚会", "海岛度假", "日常叠穿"}

# ============================================================
# 3. 场景 / 风格 / 季节
# ============================================================

SCENES = [
    "日常通勤", "城市漫步", "校园上课", "周末看展", "约会聚餐", "朋友聚会",
    "面试答辩", "商务晚宴", "户外郊游", "冬季旅行", "海岛度假", "居家休闲",
    "跑步健身", "雨天出行", "春日野餐", "日常叠穿",
]

OCCASION_SCENE_MAP: Dict[str, List[str]] = {
    "通勤": ["日常通勤"],
    "上班": ["日常通勤"],
    "工作": ["日常通勤"],
    "职场": ["日常通勤"],
    "商务": ["商务晚宴", "面试答辩"],
    "逛街": ["城市漫步"],
    "城市漫步": ["城市漫步", "日常通勤"],
    "旅游": ["城市漫步", "户外郊游", "日常通勤"],
    "旅行": ["冬季旅行", "海岛度假", "城市漫步"],
    "度假": ["海岛度假", "居家休闲"],
    "海边": ["海岛度假"],
    "上课": ["校园上课"],
    "校园": ["校园上课"],
    "看展": ["周末看展"],
    "展览": ["周末看展"],
    "约会": ["约会聚餐"],
    "聚餐": ["约会聚餐"],
    "聚会": ["朋友聚会", "约会聚餐"],
    "派对": ["朋友聚会"],
    "面试": ["面试答辩"],
    "答辩": ["面试答辩"],
    "汇报": ["面试答辩"],
    "晚宴": ["商务晚宴"],
    "户外": ["户外郊游"],
    "郊游": ["户外郊游"],
    "徒步": ["户外郊游"],
    "露营": ["户外郊游"],
    "冬季旅行": ["冬季旅行"],
    "滑雪": ["冬季旅行"],
    "居家": ["居家休闲"],
    "在家": ["居家休闲"],
    "运动": ["跑步健身"],
    "跑步": ["跑步健身"],
    "健身": ["跑步健身"],
    "锻炼": ["跑步健身"],
    "雨天": ["雨天出行"],
    "下雨": ["雨天出行"],
    "野餐": ["春日野餐"],
    "叠穿": ["日常叠穿"],
}

STYLES = ["简约", "休闲", "通勤", "优雅", "清新", "街头", "甜美", "复古", "运动"]

STYLE_MAP: Dict[str, List[str]] = {
    "简约": ["简约"],
    "极简": ["简约"],
    "基础款": ["简约"],
    "休闲": ["休闲"],
    "日常": ["休闲"],
    "通勤": ["通勤"],
    "正式": ["通勤"],
    "职业": ["通勤"],
    "商务": ["通勤"],
    "优雅": ["优雅"],
    "气质": ["优雅"],
    "清新": ["清新"],
    "街头": ["街头"],
    "潮流": ["街头"],
    "甜美": ["甜美"],
    "可爱": ["甜美"],
    "复古": ["复古"],
    "怀旧": ["复古"],
    "运动": ["运动"],
    "运动风": ["运动"],
}

SEASONS = ["春", "夏", "秋", "冬"]

SEASON_MAP: Dict[str, List[str]] = {
    "春": ["春"],
    "春天": ["春"],
    "春季": ["春"],
    "夏": ["夏"],
    "夏天": ["夏"],
    "夏季": ["夏"],
    "秋": ["秋"],
    "秋天": ["秋"],
    "秋季": ["秋"],
    "冬": ["冬"],
    "冬天": ["冬"],
    "冬季": ["冬"],
    "春夏": ["春", "夏"],
    "秋冬": ["秋", "冬"],
}

# ============================================================
# 4. 颜色
# ============================================================

# group: neutral / warm / cool；lightness: light / mid / dark
COLOR_PROFILE: Dict[str, Dict[str, str]] = {
    "黑色": {"group": "neutral", "lightness": "dark"},
    "白色": {"group": "neutral", "lightness": "light"},
    "暖白色": {"group": "neutral", "lightness": "light"},
    "灰色": {"group": "neutral", "lightness": "mid"},
    "浅灰色": {"group": "neutral", "lightness": "light"},
    "深灰色": {"group": "neutral", "lightness": "dark"},
    "米色": {"group": "neutral", "lightness": "light"},
    "浅米色": {"group": "neutral", "lightness": "light"},
    "深米色": {"group": "neutral", "lightness": "mid"},
    "灰调米色": {"group": "neutral", "lightness": "light"},
    "银色": {"group": "neutral", "lightness": "light"},
    "绿调卡其色": {"group": "neutral", "lightness": "mid"},
    "黄调棕色": {"group": "warm", "lightness": "mid"},
    "蓝色": {"group": "cool", "lightness": "mid"},
    "浅蓝色": {"group": "cool", "lightness": "light"},
    "深蓝色": {"group": "cool", "lightness": "dark"},
    "绿色": {"group": "cool", "lightness": "mid"},
    "浅绿色": {"group": "cool", "lightness": "light"},
    "深绿色": {"group": "cool", "lightness": "dark"},
    "青绿色": {"group": "cool", "lightness": "mid"},
    "浅青绿色": {"group": "cool", "lightness": "light"},
    "深青绿色": {"group": "cool", "lightness": "dark"},
    "紫色": {"group": "cool", "lightness": "mid"},
    "浅紫色": {"group": "cool", "lightness": "light"},
    "深紫色": {"group": "cool", "lightness": "dark"},
    "红色": {"group": "warm", "lightness": "mid"},
    "浅红色": {"group": "warm", "lightness": "light"},
    "深红色": {"group": "warm", "lightness": "dark"},
    "粉色": {"group": "warm", "lightness": "mid"},
    "浅粉色": {"group": "warm", "lightness": "light"},
    "深粉色": {"group": "warm", "lightness": "dark"},
    "橙色": {"group": "warm", "lightness": "mid"},
    "浅橙色": {"group": "warm", "lightness": "light"},
    "深橙色": {"group": "warm", "lightness": "dark"},
    "黄色": {"group": "warm", "lightness": "mid"},
    "浅黄色": {"group": "warm", "lightness": "light"},
    "深黄色": {"group": "warm", "lightness": "dark"},
}

NEUTRAL_COLORS = {
    "黑色", "白色", "暖白色", "灰色", "浅灰色", "深灰色",
    "米色", "浅米色", "深米色", "灰调米色", "银色", "绿调卡其色",
}

# 高饱和/醒目颜色，用于「颜色不要太鲜艳」
VIVID_COLORS = {
    "红色", "深红色", "橙色", "深橙色", "浅橙色",
    "黄色", "深黄色", "浅黄色", "粉色", "深粉色",
    "紫色", "深紫色",
}

COLOR_WORDS: Dict[str, List[str]] = {
    "黑色": ["黑色", "黑"],
    "白色": ["白色", "白", "暖白"],
    "灰色": ["灰色", "灰"],
    "米色": ["米色", "杏色", "燕麦色"],
    "蓝色": ["蓝色", "蓝", "藏青", "navy"],
    "绿色": ["绿色", "绿", "橄榄绿", "军绿"],
    "红色": ["红色", "红"],
    "粉色": ["粉色", "粉"],
    "黄色": ["黄色", "黄"],
    "橙色": ["橙色", "橘色", "橙"],
    "紫色": ["紫色", "紫"],
    "棕色": ["棕色", "咖啡色", "棕", "卡其"],
    "银色": ["银色", "银"],
}

# 视觉模型/用户常用说法 -> 数据库颜色写法（优先精确匹配）
COLOR_ALIASES_EXACT: Dict[str, str] = {
    "米白色": "米色",
    "奶白色": "白色",
    "暖白色": "白色",
    "本白色": "白色",
    "藏青色": "深蓝色",
    "藏蓝": "深蓝色",
    "藏蓝色": "深蓝色",
    "牛仔蓝": "蓝色",
    "卡其色": "绿调卡其色",
    "卡其": "绿调卡其色",
    "咖啡色": "黄调棕色",
    "棕色": "黄调棕色",
    "驼色": "黄调棕色",
    "酒红色": "深红色",
    "墨绿色": "深绿色",
    "军绿色": "深绿色",
    "杏色": "米色",
    "燕麦色": "米色",
    "浅咖色": "浅米色",
    "银灰色": "银色",
    "象牙白": "暖白色",
}


def category_aliases_of(term: str) -> List[str]:
    key = str(term or "").strip()
    if key in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[key]
    return CATEGORY_ALIASES.get(key.lower(), [])


def category_family(category: Optional[str]) -> Optional[str]:
    if not category:
        return None
    return CATEGORY_FAMILY.get(category)


ROLE_BY_FAMILY = {
    "top": "上装",
    "bottom": "下装",
    "outer": "外搭",
    "dress": "连身",
    "legwear": "袜类",
}


def role_of_category(category: Optional[str]) -> Optional[str]:
    family = category_family(category)
    return ROLE_BY_FAMILY.get(family) if family else None


def normalize_color(value: Optional[str]) -> Optional[str]:
    text = str(value or "").strip()
    if not text:
        return None
    if text in COLOR_PROFILE:
        return text
    if text in COLOR_ALIASES_EXACT:
        return COLOR_ALIASES_EXACT[text]

    for alias in sorted(COLOR_ALIASES_EXACT, key=len, reverse=True):
        if alias in text:
            return COLOR_ALIASES_EXACT[alias]

    for canonical, words in COLOR_WORDS.items():
        if any(word in text for word in words):
            return canonical if canonical in COLOR_PROFILE else None
    return None


def color_profile(color: Optional[str]) -> Dict[str, str]:
    canonical = normalize_color(color)
    if canonical and canonical in COLOR_PROFILE:
        return COLOR_PROFILE[canonical]
    return {"group": "unknown", "lightness": "unknown"}


def is_vivid(color: Optional[str]) -> bool:
    canonical = normalize_color(color)
    return bool(canonical and canonical in VIVID_COLORS)


def color_harmony(color_a: Optional[str], color_b: Optional[str]) -> Tuple[float, str]:
    """两件单品的颜色协调度（0-100）。"""
    a = normalize_color(color_a)
    b = normalize_color(color_b)
    if not a or not b:
        return 60.0, "颜色信息不完整，暂按中性处理"

    if a == b:
        return 96.0, f"同为{a}，形成同色呼应"

    pa, pb = COLOR_PROFILE.get(a, {}), COLOR_PROFILE.get(b, {})

    if a in NEUTRAL_COLORS and b in NEUTRAL_COLORS:
        return 92.0, f"{a}与{b}同属中性色，搭配稳定"

    if a in NEUTRAL_COLORS or b in NEUTRAL_COLORS:
        neutral, other = (a, b) if a in NEUTRAL_COLORS else (b, a)
        return 95.0, f"{neutral}属于中性色，可以与{other}平衡搭配"

    if pa.get("group") == pb.get("group"):
        if {pa.get("lightness"), pb.get("lightness")} == {"light", "dark"}:
            return 90.0, f"{a}与{b}同调性且明暗对比，层次清晰"
        return 85.0, f"{a}与{b}属于同一色调，视觉统一"

    if is_vivid(a) and is_vivid(b):
        return 45.0, f"{a}与{b}都是高饱和色，同时出现容易互相争抢"

    return 62.0, f"{a}与{b}为冷暖对比，需要靠中性色过渡"


# ============================================================
# 5. 功能需求证据
# ============================================================

FUNCTION_RULES: Dict[str, Dict[str, List[str]]] = {
    "保暖": {
        "tags": ["保暖"],
        "fibers": ["羊毛", "羊绒", "马海毛", "羊驼毛", "仿毛皮"],
        "fabrics": ["毛呢", "法兰绒", "抓绒", "针织", "罗纹"],
        "english": ["thermal", "fleece", "wool", "warm", "padded", "insulated", "quilted"],
    },
    "透气": {
        "tags": ["透气", "通风"],
        "fibers": ["亚麻", "棉", "真丝"],
        "fabrics": ["网眼", "透气"],
        "english": ["breathable", "ventilating", "mesh", "airflow"],
    },
    "速干": {
        "tags": ["速干"],
        "fibers": ["聚酯纤维"],
        "fabrics": [],
        "english": ["quick drying", "quick-drying", "fast drying", "moisture wicking"],
    },
    "防风": {
        "tags": ["防风"],
        "fibers": [],
        "fabrics": [],
        "english": ["windproof", "wind resistant"],
    },
    "防水": {
        "tags": ["防泼水"],
        "fibers": [],
        "fabrics": [],
        "english": ["waterproof", "water resistant", "water-repellent"],
    },
    "弹力": {
        "tags": ["弹力"],
        "fibers": ["氨纶", "弹性纤维"],
        "fabrics": ["针织汗布"],
        "english": ["stretch", "elastic", "elastane"],
    },
    "舒适": {
        "tags": ["弹力"],
        "fibers": ["棉", "莫代尔", "莱赛尔", "粘胶纤维"],
        "fabrics": ["针织汗布", "针织"],
        "english": ["comfortable", "soft", "smooth"],
    },
    "轻薄": {
        "tags": [],
        "fibers": ["真丝", "亚麻"],
        "fabrics": ["雪纺", "薄"],
        "english": ["lightweight", "light fabric", "thin"],
    },
    "防晒": {
        "tags": [],
        "fibers": [],
        "fabrics": [],
        "english": ["sun protection", "upf"],
    },
}

FUNCTION_ALIASES: Dict[str, str] = {
    "保暖功能": "保暖",
    "防风性能": "防风",
    "防水性能": "防水",
    "防泼水": "防水",
    "透气性": "透气",
    "通风": "透气",
    "速干": "速干",
    "快速干燥": "速干",
    "弹性": "弹力",
    "舒适度": "舒适",
    "柔软": "舒适",
    "轻便": "轻薄",
    "防晒": "防晒",
    "防紫外线": "防晒",
}

# 视觉模型不应推断的属性（图片识别时必须留空）
VISION_UNVERIFIABLE = [
    "成分", "材质成分", "克重", "厚度", "防水性能", "防风性能",
    "保暖性能", "透气性能", "防晒等级", "弹性恢复",
]

# ============================================================
# 6. 需求文本扩展（TF-IDF 查询扩展）
# ============================================================

TERM_EXPANSIONS: Dict[str, str] = {
    "寒冷天气": "cold weather winter warm thermal fleece wool padded",
    "冬季": "winter cold weather warm thermal knit wool coat",
    "炎热天气": "hot weather summer lightweight breathable cotton linen short sleeve",
    "夏季": "summer lightweight breathable cool cotton linen",
    "多风天气": "windy weather windproof jacket coat",
    "雨天": "rain water repellent jacket",
    "运动出汗场景": "sports running workout activewear breathable quick drying",
    "通勤": "smart casual tailored shirt trousers blazer commute",
    "休闲": "casual relaxed everyday comfortable",
    "简约": "minimal simple plain solid basic",
    "优雅": "elegant refined dress skirt knit",
    "清新": "fresh light color cotton linen dress",
    "甜美": "sweet pink dress skirt",
    "复古": "retro vintage denim knit",
    "街头": "streetwear oversized hoodie cargo",
    "运动": "sports activewear running",
    "宽松": "loose relaxed roomy oversized",
    "修身": "fitted slim tailored",
    "直筒": "straight leg regular",
    "保暖": "warm thermal fleece wool knit",
    "透气": "breathable cotton linen mesh",
    "防晒": "sun protection long sleeve light",
    "舒适": "comfortable soft stretch",
}