# -*- coding: utf-8 -*-
"""能力 1：文字需求推荐（原 V3.4.2 逻辑迁移到新数据库）。

保留原有思路：
    TF-IDF 文本相似度 + 多维动态加权评分 + 品类分级匹配 + 硬排除 + 版型/面料惩罚
新增适配：
    使用数据库中的中文品类、颜色、场景/风格/季节标签与功能标签作为结构化证据，
    不再依赖英文 description 猜测场景与风格。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .config import ALGORITHM_VERSION
from .db import WardrobeDB
from .taxonomy import (
    CATEGORY_ENGLISH,
    CATEGORY_NEAR_MATCH,
    COLOR_PROFILE,
    FUNCTION_ALIASES,
    FUNCTION_RULES,
    NEUTRAL_COLORS,
    OCCASION_SCENE_MAP,
    ROLE_LABEL,
    SCENES,
    SEASON_MAP,
    SEASONS,
    STYLE_MAP,
    STYLES,
    TERM_EXPANSIONS,
    category_aliases_of,
    category_family,
    color_profile,
    is_vivid,
    normalize_color,
)
from .text import (
    TfidfSimilarity,
    as_list,
    clamp,
    contains_any,
    has_phrase,
    normalize_text,
    round2,
    unique_list,
)

WEIGHT_CANDIDATES = {
    "text_similarity": 0.15,
    "category": 0.20,
    "scene": 0.15,
    "style": 0.12,
    "season": 0.13,
    "function": 0.10,
    "color": 0.15,
}

# 场景相近分组：用户要的场景没有直接命中时，用同组场景给部分分
SCENE_GROUPS = {
    "工作": {"日常通勤", "面试答辩", "商务晚宴", "校园上课"},
    "社交": {"约会聚餐", "朋友聚会", "周末看展"},
    "外出": {"城市漫步", "户外郊游", "冬季旅行", "海岛度假", "春日野餐", "雨天出行"},
    "居家": {"居家休闲", "日常叠穿"},
    "运动": {"跑步健身"},
}

# 风格相近分组
STYLE_GROUPS = {
    "正式": {"通勤", "优雅", "简约"},
    "休闲": {"休闲", "街头", "运动", "简约"},
    "柔和": {"甜美", "清新", "优雅"},
    "个性": {"复古", "街头"},
}

FIT_LOOSE_TERMS = {"宽松", "不紧身", "不要太紧身", "不喜欢太紧身", "宽松舒适", "oversized"}
FIT_SLIM_TERMS = {"修身", "显瘦", "合身"}

VIVID_NEEDLES = ["不要太鲜艳", "不鲜艳", "不要鲜艳", "低调", "素色", "不要太亮", "不夸张"]


# ============================================================
# 需求归一化
# ============================================================

def _expand_scenes(occasions: List[str]) -> List[str]:
    scenes: List[str] = []
    for occasion in occasions:
        key = str(occasion).strip()
        if key in SCENES:
            scenes.append(key)
        scenes.extend(OCCASION_SCENE_MAP.get(key, []))
        for token, mapped in OCCASION_SCENE_MAP.items():
            if token and token in key:
                scenes.extend(mapped)
    return unique_list([s for s in scenes if s in SCENES])


def _expand_styles(styles: List[str]) -> List[str]:
    result: List[str] = []
    for style in styles:
        key = str(style).strip()
        if key in STYLES:
            result.append(key)
        result.extend(STYLE_MAP.get(key, []))
        for token, mapped in STYLE_MAP.items():
            if token in key:
                result.extend(mapped)
    return unique_list([s for s in result if s in STYLES])


def _expand_seasons(season: Any, extra_text: str) -> List[str]:
    result: List[str] = []
    for value in as_list(season):
        result.extend(SEASON_MAP.get(value, [value if value in SEASONS else ""]))
        for token, mapped in SEASON_MAP.items():
            if token and token in value:
                result.extend(mapped)
    for token, mapped in SEASON_MAP.items():
        if token in extra_text:
            result.extend(mapped)
    return unique_list([s for s in result if s in SEASONS])


def _expand_functions(functions: List[str]) -> List[str]:
    result: List[str] = []
    for function in functions:
        key = str(function).strip()
        if key in FUNCTION_RULES:
            result.append(key)
        mapped = FUNCTION_ALIASES.get(key)
        if mapped:
            result.append(mapped)
        for token, canonical in FUNCTION_ALIASES.items():
            if token in key:
                result.append(canonical)
    return unique_list([f for f in result if f in FUNCTION_RULES])


def _expand_colors(colors: List[str]) -> List[str]:
    result = []
    for color in colors:
        canonical = normalize_color(color)
        result.append(canonical or str(color).strip())
    return unique_list(result)


def _resolve_categories(categories: List[str]) -> Tuple[List[str], List[str]]:
    resolved: List[str] = []
    unresolved: List[str] = []
    for category in categories:
        aliases = category_aliases_of(category)
        if aliases:
            resolved.extend(aliases)
        else:
            unresolved.append(category)
    return unique_list(resolved), unique_list(unresolved)


def normalize_requirements(raw: Dict[str, Any]) -> Dict[str, Any]:
    """把 Qwen 解析结果映射到数据库词表。"""
    raw = raw or {}

    occasions = as_list(raw.get("occasion"))
    scenes = _expand_scenes(occasions)

    styles = _expand_styles(as_list(raw.get("style_preferences")))

    requirement_text = normalize_text([
        raw.get("season"),
        raw.get("destination"),
        raw.get("explicit_requirements", []),
        raw.get("inferred_requirements", []),
        raw.get("functional_requirements", []),
        raw.get("style_preferences", []),
        raw.get("preferred_categories", []),
    ])

    seasons = _expand_seasons(raw.get("season"), requirement_text)

    functions = _expand_functions(
        as_list(raw.get("functional_requirements"))
        + as_list(raw.get("explicit_requirements"))
    )

    preferred_original = as_list(raw.get("preferred_categories"))
    if not preferred_original:
        preferred_original = as_list(raw.get("categories"))
    preferred, unresolved = _resolve_categories(preferred_original)

    excluded_original = as_list(raw.get("excluded_categories"))
    excluded, excluded_unresolved = _resolve_categories(excluded_original)

    colors = _expand_colors(
        as_list(raw.get("color_preferences")) + as_list(raw.get("preferred_colors"))
    )
    excluded_colors = _expand_colors(
        as_list(raw.get("excluded_colors")) + as_list(raw.get("color_exclusions"))
    )

    avoid_vivid = any(needle in requirement_text for needle in VIVID_NEEDLES)

    fit_text = normalize_text([
        raw.get("fit_preferences", []),
        raw.get("explicit_requirements", []),
        raw.get("inferred_requirements", []),
    ])
    wants_loose = any(term in fit_text for term in FIT_LOOSE_TERMS)
    wants_slim = any(term in fit_text for term in FIT_SLIM_TERMS)
    fit_preferences = [
        item for item, flag in (("宽松", wants_loose), ("修身", wants_slim)) if flag
    ]

    weather_active = bool(seasons) or contains_any(
        requirement_text,
        [
            "冷", "热", "严寒", "高温", "低温", "防风", "防水", "雨天", "下雪",
            "winter", "summer", "cold", "hot", "rain", "wind",
        ],
    )

    return {
        "raw": raw,
        "destination": raw.get("destination"),
        "travel_date": raw.get("travel_date"),
        "occasions": occasions,
        "scenes": scenes,
        "styles": styles,
        "seasons": seasons,
        "functions": functions,
        "colors": colors,
        "excluded_colors": excluded_colors,
        "avoid_vivid": avoid_vivid,
        "categories_original": preferred_original,
        "categories": preferred,
        "unresolved_categories": unresolved,
        "excluded_categories_original": excluded_original,
        "excluded_categories": excluded,
        "excluded_unresolved": excluded_unresolved,
        "fit_preferences": fit_preferences,
        "wants_loose": wants_loose,
        "wants_slim": wants_slim,
        "weather_active": weather_active,
        "requirement_text": requirement_text,
    }


def build_query_text(nreq: Dict[str, Any]) -> str:
    raw = nreq["raw"]
    parts: List[str] = [
        normalize_text(raw.get("destination")),
        normalize_text(raw.get("season")),
        normalize_text(nreq["occasions"]),
        normalize_text(nreq["styles"]),
        normalize_text(nreq["functions"]),
        normalize_text(nreq["colors"]),
        normalize_text(nreq["categories_original"]),
        normalize_text(raw.get("explicit_requirements", [])),
        normalize_text(raw.get("inferred_requirements", [])),
        normalize_text(raw.get("body_features", [])),
    ]

    joined = " ".join(parts)

    expansions: List[str] = []
    for zh, en in TERM_EXPANSIONS.items():
        if zh in joined:
            expansions.append(en)

    for category in nreq["categories"]:
        expansions.extend(CATEGORY_ENGLISH.get(category, []))

    for scene in nreq["scenes"]:
        expansions.append(scene)

    return (joined + " " + " ".join(expansions)).strip()


# ============================================================
# 维度 1：品类匹配
# ============================================================

def match_category(item: Dict[str, Any], preferred: List[str]) -> Dict[str, Any]:
    if not preferred:
        return {"best": None, "level": "none", "matches": []}

    actual = item.get("category") or ""
    actual_family = category_family(actual)
    description = normalize_text(item.get("description", ""))
    name = item.get("name", "")

    matches: List[Dict[str, Any]] = []
    for requested in preferred:
        if actual and requested == actual:
            score, level = 100.0, "exact"
        elif actual and actual in CATEGORY_NEAR_MATCH.get(requested, []):
            score, level = 82.0, "near"
        elif actual_family and actual_family == category_family(requested):
            score, level = 68.0, "family"
        elif requested in name:
            score, level = 62.0, "name"
        else:
            english = CATEGORY_ENGLISH.get(requested, [])
            if any(has_phrase(description, term) for term in english):
                score, level = 58.0, "description"
            else:
                score, level = 0.0, "none"

        if score > 0:
            matches.append({
                "requested_category": requested,
                "score": score,
                "match_level": level,
            })

    matches.sort(key=lambda x: x["score"], reverse=True)
    if not matches:
        return {"best": None, "level": "none", "matches": []}
    return {"best": matches[0]["requested_category"], "level": matches[0]["match_level"], "matches": matches}


def score_category(item: Dict[str, Any], preferred: List[str]) -> Tuple[float, List[str], Dict[str, Any]]:
    result = match_category(item, preferred)
    if not result["matches"]:
        return 0.0, [], result

    best = result["matches"][0]
    reasons = []
    label = {"exact": "精确", "near": "近似", "family": "同族", "name": "名称", "description": "描述"}.get(
        best["match_level"], best["match_level"]
    )
    reasons.append(
        f"品类{label}匹配：{best['requested_category']}（{best['score']:.0f}分）"
    )
    if best["match_level"] in {"near", "family"}:
        reasons.append("品类为近似匹配，仅代表候选相关，不代表具备该品类全部属性")
    return best["score"], reasons, result


# ============================================================
# 维度 2：场景
# ============================================================

def _scene_group(scene: str) -> Optional[str]:
    for group, members in SCENE_GROUPS.items():
        if scene in members:
            return group
    return None


def score_scene(item: Dict[str, Any], scenes: List[str]) -> Tuple[float, List[str]]:
    if not scenes:
        return 0.0, []

    item_scenes = set(item.get("scenes") or [])
    if not item_scenes:
        return 45.0, ["数据库未标注该单品的场景标签，按中性处理"]

    matched = [s for s in scenes if s in item_scenes]
    if matched:
        score = clamp(70.0 + 15.0 * len(matched))
        return score, [f"场景标签匹配：{'、'.join(matched)}"]

    requested_groups = {_scene_group(s) for s in scenes if _scene_group(s)}
    item_groups = {_scene_group(s) for s in item_scenes if _scene_group(s)}
    if requested_groups & item_groups:
        group = sorted(requested_groups & item_groups)[0]
        return 55.0, [f"场景未直接命中，但与目标场景同属「{group}」类"]

    return 20.0, []


# ============================================================
# 维度 3：风格
# ============================================================

def _style_groups(style: str) -> set:
    return {name for name, members in STYLE_GROUPS.items() if style in members}


def score_style(item: Dict[str, Any], styles: List[str]) -> Tuple[float, List[str]]:
    if not styles:
        return 0.0, []

    item_styles = set(item.get("styles") or [])
    if not item_styles:
        return 40.0, []

    matched = [s for s in styles if s in item_styles]
    if matched:
        return clamp(80.0 + 10.0 * len(matched)), [f"风格标签匹配：{'、'.join(matched)}"]

    requested_groups: set = set()
    for style in styles:
        requested_groups |= _style_groups(style)
    item_groups: set = set()
    for style in item_styles:
        item_groups |= _style_groups(style)

    if requested_groups & item_groups:
        return 55.0, ["风格不完全一致，但属于相近风格范畴"]

    return 15.0, []


# ============================================================
# 维度 4：季节
# ============================================================

def score_season(item: Dict[str, Any], seasons: List[str]) -> Tuple[float, List[str]]:
    if not seasons:
        return 0.0, []

    item_seasons = set(item.get("seasons") or [])
    if not item_seasons:
        return 45.0, ["数据库未标注季节，按中性处理"]

    matched = [s for s in seasons if s in item_seasons]
    if len(matched) == len(seasons):
        return 100.0, [f"季节完全覆盖：{'、'.join(matched)}"]
    if matched:
        return 75.0, [f"部分季节匹配：{'、'.join(matched)}"]
    return 20.0, [f"季节标签为 {'、'.join(sorted(item_seasons))}，与需求季节差异较大"]


# ============================================================
# 维度 5：功能
# ============================================================

def score_function(item: Dict[str, Any], functions: List[str]) -> Tuple[float, List[str], List[str]]:
    if not functions:
        return 0.0, [], []

    tags = item.get("tags") or {}
    performance = set(tags.get("performance") or [])
    fibers = set(tags.get("fibers") or [])
    fabrics = set(tags.get("fabrics") or [])
    description = normalize_text(item.get("description", ""))
    summary = item.get("summary", "")

    scores: List[float] = []
    reasons: List[str] = []
    unverified: List[str] = []

    for function in functions:
        rule = FUNCTION_RULES.get(function, {})
        evidence = None

        tag_hits = performance & set(rule.get("tags") or [])
        if tag_hits:
            evidence = (100.0, f"功能标签命中：{'、'.join(sorted(tag_hits))}")

        if evidence is None:
            fiber_hits = fibers & set(rule.get("fibers") or [])
            fabric_hits = fabrics & set(rule.get("fabrics") or [])
            if fiber_hits or fabric_hits:
                detail = "、".join(sorted(fiber_hits | fabric_hits))
                evidence = (75.0, f"材质线索推断（{detail}），未经性能检测")

        if evidence is None:
            english = rule.get("english") or []
            if english and contains_any(description + " " + summary, english):
                evidence = (60.0, "英文描述存在相关线索，未经性能检测")

        if evidence:
            scores.append(evidence[0])
            reasons.append(f"{function}：{evidence[1]}")
        else:
            scores.append(0.0)
            unverified.append(function)

    score = sum(scores) / len(scores) if scores else 0.0
    return score, unique_list(reasons), unique_list(unverified)


# ============================================================
# 维度 6：颜色
# ============================================================

def score_color(
    item: Dict[str, Any],
    colors: List[str],
    avoid_vivid: bool,
) -> Tuple[float, List[str], List[str]]:
    item_color = item.get("color") or ""

    if not colors and not avoid_vivid:
        return 0.0, [], []

    scores: List[float] = []
    reasons: List[str] = []
    conflicts: List[str] = []

    if colors:
        profile = color_profile(item_color)
        best = 0.0
        best_note = ""
        for wanted in colors:
            wanted_profile = COLOR_PROFILE.get(wanted) or color_profile(wanted)
            if item_color == wanted:
                best = max(best, 100.0)
                best_note = f"颜色与偏好一致：{wanted}"
            elif profile.get("group") == wanted_profile.get("group") and profile.get("group") != "unknown":
                best = max(best, 78.0)
                best_note = f"属于{wanted}所在色系"
            elif item_color in NEUTRAL_COLORS:
                best = max(best, 66.0)
                best_note = f"{item_color}为中性色，可承接{wanted}的配色需求"
            else:
                best = max(best, 35.0)
        scores.append(best)
        if best_note:
            reasons.append(best_note)

    if avoid_vivid:
        if is_vivid(item_color):
            scores.append(20.0)
            conflicts.append(f"用户希望颜色不要太鲜艳，{item_color}偏醒目")
        else:
            scores.append(100.0)
            reasons.append(f"{item_color}属于低饱和色，符合不鲜艳的要求")

    score = sum(scores) / len(scores) if scores else 0.0
    return score, unique_list(reasons), unique_list(conflicts)


# ============================================================
# 硬排除
# ============================================================

TIGHT_CATEGORIES = {"紧身裤"}


def is_excluded(
    item: Dict[str, Any],
    excluded_categories: List[str],
    excluded_colors: List[str],
) -> Tuple[bool, List[str]]:
    reasons: List[str] = []
    actual = item.get("category") or ""

    for name in excluded_categories:
        if actual and actual == name:
            reasons.append(f"命中排除品类：{actual}")
            continue
        if actual and actual in CATEGORY_NEAR_MATCH.get(name, []) and actual in TIGHT_CATEGORIES:
            reasons.append(f"命中排除品类（近似）：{actual}")
            continue
        description = normalize_text(item.get("description", ""))
        if name.lower() in description.lower():
            reasons.append(f"描述命中排除词：{name}")

    if excluded_colors:
        item_color = normalize_color(item.get("color")) or ""
        if item_color in excluded_colors:
            reasons.append(f"命中排除颜色：{item_color}")

    return bool(reasons), reasons


# ============================================================
# 版型与面料惩罚
# ============================================================

def analyze_fit(item: Dict[str, Any], nreq: Dict[str, Any]) -> Tuple[float, List[str], List[str]]:
    details = set((item.get("tags") or {}).get("details") or [])
    category = item.get("category") or ""
    is_bottom = item.get("role") == "下装"

    notes: List[str] = []
    conflicts: List[str] = []
    penalty = 0.0

    if {"宽松", "阔腿", "直筒", "落肩"} & details:
        notes.append("数据库标注了宽松类版型细节")
    if "修身" in details:
        notes.append("数据库标注为修身版型")

    if nreq["wants_loose"] and is_bottom:
        if "紧身裤" in category:
            penalty += 12.0
            conflicts.append("该下装为紧身裤，与用户希望宽松的要求存在冲突")
        elif "修身" in details:
            penalty += 8.0
            conflicts.append("该下装标注修身，可能不符合宽松要求")
        elif {"阔腿", "直筒", "宽松"} & details:
            notes.append("裤型为阔腿/直筒，与宽松要求兼容")

    if nreq["wants_loose"] and not is_bottom:
        if "修身" in details:
            penalty += 6.0
            conflicts.append("该单品标注修身，与希望宽松的要求存在差异")
        elif {"宽松", "落肩"} & details:
            notes.append("版型标注宽松/落肩，符合宽松需求")

    if nreq["wants_slim"] and "宽松" in details:
        penalty += 5.0
        conflicts.append("该单品标注宽松，与希望修身的偏好存在一定差异")

    return penalty, unique_list(notes), unique_list(conflicts)


HEAVY_FIBERS = {"羊毛", "羊绒", "马海毛", "羊驼毛", "仿毛皮"}
HEAVY_FABRICS = {"毛呢", "法兰绒", "抓绒", "丝绒", "灯芯绒", "卫衣布"}
HEAVY_DETAILS = {"填充", "磨毛内里", "有衬里", "长款", "高领"}
LIGHT_FABRICS = {"雪纺", "网眼", "泡泡纱", "绉纱"}
HEAVY_ENGLISH = ["fleece lining", "padded", "insulated", "heavyweight", "wool blend", "quilted"]


def analyze_fabric_conflict(item: Dict[str, Any], nreq: Dict[str, Any]) -> Tuple[float, List[str], List[str]]:
    tags = item.get("tags") or {}
    fibers = set(tags.get("fibers") or [])
    fabrics = set(tags.get("fabrics") or [])
    details = set(tags.get("details") or [])
    description = normalize_text(item.get("description", ""))

    needs_light = bool(set(nreq["seasons"]) & {"夏"}) or "透气" in nreq["functions"] or "轻薄" in nreq["functions"]
    needs_warm = bool(set(nreq["seasons"]) & {"冬"}) or "保暖" in nreq["functions"]

    notes: List[str] = []
    conflicts: List[str] = []
    penalty = 0.0

    has_heavy = bool(fibers & HEAVY_FIBERS or fabrics & HEAVY_FABRICS or details & HEAVY_DETAILS
                     or contains_any(description, HEAVY_ENGLISH))
    has_light = bool(fabrics & LIGHT_FABRICS or details & {"无衬里", "短款"})

    if needs_light and has_heavy:
        penalty += 8.0
        conflicts.append("面料或结构偏厚实，可能与夏季/轻薄需求存在冲突")
    if needs_warm and has_light:
        penalty += 6.0
        conflicts.append("面料偏薄透，冬季保暖性可能不足")
    if needs_warm and has_heavy:
        notes.append("材质与结构存在保暖线索（依据数据库成分/细节标签）")
    if needs_light and has_light:
        notes.append("材质轻薄，符合夏季透气方向")

    return penalty, unique_list(notes), unique_list(conflicts)


# ============================================================
# 动态权重
# ============================================================

def build_weights(nreq: Dict[str, Any]) -> Dict[str, float]:
    active = {
        "text_similarity": True,
        "category": bool(nreq["categories"]),
        "scene": bool(nreq["scenes"]),
        "style": bool(nreq["styles"]),
        "season": bool(nreq["seasons"]) and nreq["weather_active"],
        "function": bool(nreq["functions"]),
        "color": bool(nreq["colors"]) or nreq["avoid_vivid"],
    }

    total = sum(value for key, value in WEIGHT_CANDIDATES.items() if active[key])
    return {
        key: (value / total if active[key] and total else 0.0)
        for key, value in WEIGHT_CANDIDATES.items()
    }


# ============================================================
# 主推荐
# ============================================================

def recommend(
    requirements: Dict[str, Any],
    db: WardrobeDB,
    top_k: int = 10,
    include_image_base64: bool = False,
) -> Dict[str, Any]:
    items = db.items()
    if not items:
        raise ValueError("数据库中没有任何单品记录")

    nreq = normalize_requirements(requirements)
    query = build_query_text(nreq)
    weights = build_weights(nreq)
    weather_status = "active" if weights["season"] > 0 else "not_applicable"

    similarity = TfidfSimilarity([item["search_text"] for item in items], query)
    text_scores = similarity.scores()

    ranked: List[Dict[str, Any]] = []
    excluded_records: List[Dict[str, Any]] = []

    for index, item in enumerate(items):
        rejected, reject_reasons = is_excluded(
            item, nreq["excluded_categories"], nreq["excluded_colors"]
        )
        if rejected:
            excluded_records.append({
                "id": item["id"],
                "name": item["name"],
                "category": item["category"],
                "color": item["color"],
                "reasons": reject_reasons,
            })
            continue

        text_score = float(text_scores[index]) if index < len(text_scores) else 0.0
        category_score, category_reasons, category_detail = score_category(item, nreq["categories"])
        scene_score, scene_reasons = score_scene(item, nreq["scenes"])
        style_score, style_reasons = score_style(item, nreq["styles"])
        season_score, season_reasons = score_season(item, nreq["seasons"])
        function_score, function_reasons, unverified = score_function(item, nreq["functions"])
        color_score, color_reasons, color_conflicts = score_color(
            item, nreq["colors"], nreq["avoid_vivid"]
        )

        fit_penalty, fit_notes, fit_conflicts = analyze_fit(item, nreq)
        fabric_penalty, fabric_notes, fabric_conflicts = analyze_fabric_conflict(item, nreq)
        total_penalty = fit_penalty + fabric_penalty

        components = {
            "text_similarity": text_score,
            "category": category_score,
            "scene": scene_score,
            "style": style_score,
            "season": season_score,
            "function": function_score,
            "color": color_score,
        }

        raw_total = sum(components[key] * weights[key] for key in components)
        final_total = max(0.0, raw_total - total_penalty)

        reasons: List[str] = []
        reasons.extend(category_reasons)
        reasons.extend(scene_reasons)
        reasons.extend(style_reasons)
        reasons.extend(season_reasons)
        reasons.extend(function_reasons)
        reasons.extend(color_reasons)
        if text_score >= 3:
            reasons.append("中文/英文描述与需求文本具有相关性")

        conflicts = unique_list(fit_conflicts + fabric_conflicts + color_conflicts)
        if not reasons:
            reasons.append("主要依据文本相似度排序，结构化匹配证据较少")

        record: Dict[str, Any] = {
            "id": item["id"],
            "name": item["name"],
            "category": item["category"],
            "role": item["role"],
            "role_label": ROLE_LABEL.get(item["role"], item["role"]),
            "color": item["color"],
            "pattern": item["pattern"],
            "summary": item["summary"],
            "description": item["description"],
            "image": {
                "available": bool(item["image_available"]),
                "mime": None,
            },
            "score": round2(final_total),
            "score_before_penalty": round2(raw_total),
            "fit_penalty": round2(fit_penalty),
            "fabric_penalty": round2(fabric_penalty),
            "score_breakdown": {key: round2(value) for key, value in components.items()},
            "weights": {key: round(value, 4) for key, value in weights.items()},
            "recommendation": {
                "matched_reasons": unique_list(reasons),
                "compatibility_notes": conflicts,
                "fit_notes": unique_list(fit_notes + fabric_notes),
                "unverified_functions": unverified,
                "category_match": category_detail,
                "weather_status": weather_status,
                "note": (
                    "未知/未验证性能不代表产品不具备该性能，本算法不据此扣分；"
                    "近似品类匹配只代表候选相关程度。"
                ),
            },
        }

        if include_image_base64:
            image = db.item_image(item["id"])
            if image:
                import base64

                record["image"]["mime"] = image["mime"]
                record["image"]["base64"] = base64.b64encode(image["data"]).decode("ascii")

        ranked.append(record)

    ranked.sort(key=lambda x: (-x["score"], x["id"]))
    recommendations = ranked[: max(1, int(top_k))]

    limitations = [
        "推荐范围仅限数据库已收录的 1200 件单品，未收录品类不会被虚构。",
        "TF-IDF 衡量文本相关性，不等同于面料性能测试。",
        "近似品类匹配只表示候选相关程度，不代表服装具有该品类的全部属性。",
        "功能得分依据数据库成分/性能标签与描述线索分层估计，不是实验检测等级。",
        "未知/未验证性能不作负向判断。",
        "版型与面料惩罚基于标签与文本描述，不等同于实际穿着测试。",
    ]
    if nreq["unresolved_categories"]:
        limitations.append(
            f"数据库未收录以下品类：{'、'.join(nreq['unresolved_categories'])}，"
            "相关需求不会产生精确结果。"
        )
    if nreq["excluded_unresolved"]:
        limitations.append(
            f"以下排除品类不在数据库品类体系内，未参与过滤：{'、'.join(nreq['excluded_unresolved'])}。"
        )

    return {
        "algorithm_version": f"text-{ALGORITHM_VERSION}",
        "algorithm": "中英混合 TF-IDF + 多维动态加权评分 + 品类分级匹配 + 数据库标签证据",
        "database": db.stats(),
        "requirements_summary": {
            "destination": nreq["destination"],
            "travel_date": nreq["travel_date"],
            "season": nreq["raw"].get("season"),
            "seasons": nreq["seasons"],
            "occasion": nreq["occasions"],
            "scenes": nreq["scenes"],
            "style_preferences": nreq["raw"].get("style_preferences", []),
            "styles": nreq["styles"],
            "functional_requirements": nreq["raw"].get("functional_requirements", []),
            "normalized_functions": nreq["functions"],
            "color_preferences": nreq["colors"],
            "avoid_vivid": nreq["avoid_vivid"],
            "preferred_categories": nreq["categories"],
            "preferred_categories_original": nreq["categories_original"],
            "excluded_categories": nreq["excluded_categories"],
            "fit_preferences": nreq["fit_preferences"],
        },
        "scoring_weights": {key: round(value, 4) for key, value in weights.items()},
        "weather_status": weather_status,
        "weather_scoring_note": (
            "季节/天气维度参与总分计算。"
            if weather_status == "active"
            else "当前需求未启用季节/天气维度，其权重为 0，不参与最终总分。"
        ),
        "excluded_count": len(excluded_records),
        "excluded_items": excluded_records,
        "candidate_count": len(items) - len(excluded_records),
        "recommendation_count": len(recommendations),
        "recommendations": recommendations,
        "limitations": limitations,
    }