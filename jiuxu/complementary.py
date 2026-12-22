# -*- coding: utf-8 -*-
"""能力 3：基于用户已有服装的互补单品推荐模块。

输入：用户已有的一件或多件服装（数据库单品，或图片识别/手动填写后的服装）
输出：按「缺少的角色」分组的互补单品推荐，并给出与已有服装的搭配理由。
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

from .config import ALGORITHM_VERSION
from .db import WardrobeDB
from .scoring import normalize_requirements
from .taxonomy import (
    LEGWEAR_FRIENDLY_SCENES,
    ROLE_COMPLEMENTS,
    ROLE_LABEL,
    ROLE_PRIORITY,
    color_harmony,
    is_vivid,
    role_of_category,
)
from .text import clamp, round2, unique_list
from .vision import to_owned_item

PAIRING_WEIGHTS = {
    "color": 0.30,
    "style": 0.22,
    "season": 0.18,
    "scene": 0.12,
    "pairing": 0.18,
}

LOOSE_CATEGORIES = {"卫衣", "拉链卫衣", "大衣", "夹克"}
NEAT_BOTTOMS = {"直筒", "阔腿", "宽松", "常规版型"}
TIGHT_BOTTOMS = {"紧身裤"}


# ============================================================
# 已有服装归一化
# ============================================================

def coerce_owned_items(
    items: Iterable[Any],
    db: WardrobeDB,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """支持传入单品 ID、数据库单品字典、上传特征字典。"""
    owned: List[Dict[str, Any]] = []
    missing: List[str] = []

    for raw in items:
        if isinstance(raw, str):
            record = db.get_item(raw)
            if record is None:
                missing.append(raw)
                continue
            owned.append(_from_db_item(record))
            continue

        if not isinstance(raw, dict):
            missing.append(str(raw))
            continue

        if raw.get("tags") and raw.get("role"):
            owned.append(_from_db_item(raw))
        elif raw.get("garment_id") or "style" in raw:
            owned.append(to_owned_item(raw))
        elif raw.get("category"):
            owned.append(_normalize_owned(raw))
        else:
            missing.append(str(raw))

    normalized = []
    for item in owned:
        if not item.get("role") and item.get("category"):
            item["role"] = role_of_category(item["category"])
        if not item.get("role"):
            continue
        normalized.append(item)
    return normalized, missing


def _from_db_item(record: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": record["id"],
        "name": record.get("name", ""),
        "category": record.get("category", ""),
        "role": record.get("role") or role_of_category(record.get("category")),
        "color": record.get("color", ""),
        "colors": [record.get("color")] if record.get("color") else [],
        "pattern": record.get("pattern"),
        "styles": list(record.get("styles") or []),
        "scenes": list(record.get("scenes") or []),
        "seasons": list(record.get("seasons") or []),
        "fit": _fit_of(record),
        "details": list((record.get("tags") or {}).get("details") or []),
        "source": "db",
        "user_confirmed": True,
        "confidence": 1.0,
        "image_available": bool(record.get("image_available")),
    }


def _fit_of(record: Dict[str, Any]) -> Optional[str]:
    details = set((record.get("tags") or {}).get("details") or [])
    if "宽松" in details:
        return "宽松"
    if "修身" in details:
        return "修身"
    if "常规版型" in details:
        return "常规"
    return None


def _normalize_owned(raw: Dict[str, Any]) -> Dict[str, Any]:
    """归一化外部传入的「已有服装」结构（保证字段完整）。"""
    colors = raw.get("colors") or raw.get("color")
    if isinstance(colors, str):
        colors = [colors]
    colors = [c for c in (colors or []) if c]
    styles = raw.get("styles") or raw.get("style") or []
    seasons = raw.get("seasons") or raw.get("season") or []

    return {
        "id": raw.get("id") or raw.get("garment_id") or "upload_001",
        "name": raw.get("name") or "",
        "category": raw.get("category"),
        "role": raw.get("role") or role_of_category(raw.get("category")),
        "color": colors[0] if colors else "",
        "colors": colors,
        "pattern": raw.get("pattern"),
        "styles": unique_list(styles),
        "scenes": unique_list(raw.get("scenes") or []),
        "seasons": unique_list(seasons),
        "fit": raw.get("fit"),
        "details": list(raw.get("details") or []),
        "source": raw.get("source") or "upload",
        "user_confirmed": bool(raw.get("user_confirmed", False)),
        "confidence": raw.get("confidence", 1.0),
        "image_available": bool(raw.get("image_available", False)),
    }


# ============================================================
# 角色需求
# ============================================================

def _needed_roles(
    owned: List[Dict[str, Any]],
    db: WardrobeDB,
    requested_scenes: List[str],
) -> Tuple[List[str], List[str], List[str]]:
    owned_roles = {item.get("role") for item in owned if item.get("role")}
    available_roles = {item["role"] for item in db.items() if item.get("role")}

    needed: List[str] = []
    for role in owned_roles:
        needed.extend(ROLE_COMPLEMENTS.get(role, []))

    unsupported = unique_list(
        [role for role in owned_roles if role not in available_roles]
    )

    needed = [
        role for role in unique_list(needed)
        if role not in owned_roles and role in available_roles
    ]

    # 袜类仅在穿裙装/连身单品时才有意义
    own_dress = any(
        item.get("category") in {"连衣裙", "衬衫裙", "半身裙"} for item in owned
    )
    scene_ok = not requested_scenes or bool(set(requested_scenes) & LEGWEAR_FRIENDLY_SCENES)
    if "袜类" in needed and not (own_dress and scene_ok):
        needed.remove("袜类")

    needed.sort(key=lambda role: ROLE_PRIORITY.get(role, 9))
    return needed, sorted(available_roles), unsupported


# ============================================================
# 评分
# ============================================================

def _is_loose(item: Dict[str, Any]) -> bool:
    if item.get("fit") == "宽松":
        return True
    details = set(item.get("details") or [])
    return bool(details & {"宽松", "阔腿", "落肩"}) or item.get("category") in LOOSE_CATEGORIES


def _role_pair_score(
    owned: Dict[str, Any],
    candidate: Dict[str, Any],
) -> Tuple[float, List[str], List[str]]:
    """已有单品与候选单品的版型/角色搭配度。"""
    role_a, role_b = owned.get("role"), candidate.get("role")
    cat_b = candidate.get("category") or ""
    details_b = set((candidate.get("tags") or {}).get("details") or []) or set(
        candidate.get("details") or []
    )
    details_a = set(owned.get("details") or [])

    reasons: List[str] = []
    cautions: List[str] = []
    score = 60.0

    pair = (role_a, role_b)

    if pair in {("上装", "下装"), ("下装", "上装")}:
        top = owned if role_a == "上装" else candidate
        bottom = candidate if role_a == "上装" else owned
        bottom_cat = bottom.get("category") or ""
        bottom_details = details_b if role_a == "上装" else details_a

        if _is_loose(top):
            if bottom_cat in TIGHT_BOTTOMS:
                score -= 20.0
                cautions.append("上装偏宽松，下装若为紧身裤容易形成上宽下窄的强烈对比")
            elif bottom_details & NEAT_BOTTOMS:
                score += 22.0
                reasons.append("上装偏宽松，下装用直筒/阔腿保持整体廓形平衡")
            else:
                score += 10.0
                reasons.append("上装宽松，下装保持常规廓形，避免整体松垮")
        elif owned.get("fit") == "修身" or "修身" in details_a:
            if bottom_details & {"阔腿", "直筒"}:
                score += 15.0
                reasons.append("上装修身，搭配阔腿/直筒下装可以平衡比例")
        else:
            score += 8.0

        fabric_a = set((owned.get("tags") or {}).get("fabrics") or [])
        fabric_b = set((candidate.get("tags") or {}).get("fabrics") or [])
        if fabric_a & fabric_b:
            score += 6.0
            reasons.append(f"材质同属{'、'.join(sorted(fabric_a & fabric_b))}，质感统一")

    elif pair == ("连身", "外搭"):
        if cat_b in {"开衫", "夹克"}:
            score += 20.0
            reasons.append("连身单品外搭开衫/夹克，层次清楚且不遮挡腰线")
        elif cat_b in {"大衣", "翻领外套"}:
            score += 14.0
            reasons.append("连身单品外搭长外套，纵向线条更完整")
        if owned.get("seasons") and candidate.get("seasons"):
            if set(owned["seasons"]) & set(candidate["seasons"]):
                score += 5.0

    elif pair == ("连身", "袜类"):
        score += 12.0
        reasons.append("连身单品搭配袜类可以补足腿部层次")

    elif pair in {("上装", "外搭"), ("下装", "外搭")}:
        if cat_b == "开衫":
            score += 16.0
            reasons.append("外搭开衫便于叠穿，室内外温差时更好调节")
        elif cat_b == "夹克":
            score += 12.0
            reasons.append("外搭夹克可以强化休闲/通勤的整体轮廓")
        elif cat_b == "大衣":
            score += 10.0
            reasons.append("外搭大衣适合寒冷季节的层次搭配")

    else:
        score += 5.0

    return clamp(score), reasons, cautions


def _color_score(
    owned: List[Dict[str, Any]],
    candidate: Dict[str, Any],
) -> Tuple[float, List[str], List[Dict[str, Any]], List[str]]:
    details: List[Dict[str, Any]] = []
    scores: List[float] = []

    for item in owned:
        score, reason = color_harmony(item.get("color"), candidate.get("color"))
        scores.append(score)
        details.append({
            "owned_item_id": item["id"],
            "owned_color": item.get("color"),
            "candidate_color": candidate.get("color"),
            "score": round2(score),
            "reason": reason,
        })

    if not scores:
        return 60.0, [], details, []

    best = max(details, key=lambda x: x["score"])
    average = sum(scores) / len(scores)
    reasons = [f"与「{best['owned_color']}」的配色关系：{best['reason']}"]

    cautions: List[str] = []
    worst = min(details, key=lambda x: x["score"])
    if worst["score"] < 55:
        cautions.append(
            f"与已有单品的「{worst['owned_color']}」存在冷暖或饱和度冲突，建议用中性色过渡"
        )

    return average, reasons, details, cautions


def _style_score(
    owned: List[Dict[str, Any]],
    candidate: Dict[str, Any],
    required_styles: List[str],
) -> Tuple[float, List[str]]:
    owned_styles: set = set()
    for item in owned:
        owned_styles |= set(item.get("styles") or [])
    candidate_styles = set(candidate.get("styles") or [])

    target = set(required_styles) | owned_styles
    if not target:
        return 60.0, []

    matched = target & candidate_styles
    if matched:
        reasons = [f"风格延续：{'、'.join(sorted(matched))}"]
        return clamp(75.0 + 10.0 * len(matched)), reasons

    if required_styles:
        return 30.0, []
    return 45.0, []


def _season_score(
    owned: List[Dict[str, Any]],
    candidate: Dict[str, Any],
    required_seasons: List[str],
) -> Tuple[float, List[str]]:
    target = set(required_seasons)
    if not target:
        for item in owned:
            target |= set(item.get("seasons") or [])

    item_seasons = set(candidate.get("seasons") or [])
    if not target:
        return 60.0, []
    if not item_seasons:
        return 50.0, ["该单品未标注季节，按中性处理"]

    matched = target & item_seasons
    if matched:
        return clamp(70.0 + 10.0 * len(matched)), [f"季节适配：{'、'.join(sorted(matched))}"]
    return 25.0, []


def _scene_score(
    candidate: Dict[str, Any],
    required_scenes: List[str],
) -> Tuple[float, List[str]]:
    if not required_scenes:
        return 60.0, []
    matched = set(required_scenes) & set(candidate.get("scenes") or [])
    if matched:
        return clamp(70.0 + 15.0 * len(matched)), [f"场景适配：{'、'.join(sorted(matched))}"]
    return 30.0, []


def _score_candidate(
    owned: List[Dict[str, Any]],
    candidate: Dict[str, Any],
    nreq: Dict[str, Any],
) -> Dict[str, Any]:
    color_score, color_reasons, color_details, color_cautions = _color_score(owned, candidate)

    if nreq["avoid_vivid"] and is_vivid(candidate.get("color")):
        color_score = min(color_score, 40.0)
        color_cautions.append(
            f"{candidate.get('color')}饱和度较高，与「颜色不要太鲜艳」的要求有冲突"
        )
    style_score, style_reasons = _style_score(owned, candidate, nreq["styles"])
    season_score, season_reasons = _season_score(owned, candidate, nreq["seasons"])
    scene_score, scene_reasons = _scene_score(candidate, nreq["scenes"])

    pair_scores = []
    pair_reasons: List[str] = []
    pair_cautions: List[str] = []
    for item in owned:
        score, reasons, cautions = _role_pair_score(item, candidate)
        pair_scores.append(score)
        pair_reasons.extend(reasons)
        pair_cautions.extend(cautions)

    pairing_score = sum(pair_scores) / len(pair_scores) if pair_scores else 60.0

    components = {
        "color": color_score,
        "style": style_score,
        "season": season_score,
        "scene": scene_score,
        "pairing": pairing_score,
    }

    active = {
        "color": True,
        "style": bool(nreq["styles"]) or any(item.get("styles") for item in owned),
        "season": bool(nreq["seasons"]) or any(item.get("seasons") for item in owned),
        "scene": bool(nreq["scenes"]),
        "pairing": True,
    }

    total_weight = sum(PAIRING_WEIGHTS[key] for key in components if active[key])
    total = sum(
        components[key] * PAIRING_WEIGHTS[key] for key in components if active[key]
    ) / total_weight if total_weight else 0.0

    reasons = unique_list(color_reasons + style_reasons + season_reasons + scene_reasons + pair_reasons)
    cautions = unique_list(pair_cautions + color_cautions)

    return {
        "score": round2(total),
        "score_breakdown": {key: round2(value) for key, value in components.items()},
        "reasons": reasons,
        "cautions": cautions,
        "color_details": color_details,
    }


# ============================================================
# 主函数
# ============================================================

def recommend_complementary(
    owned_items: Iterable[Any],
    db: WardrobeDB,
    requirements: Optional[Dict[str, Any]] = None,
    top_k_per_role: int = 3,
    include_image_base64: bool = False,
) -> Dict[str, Any]:
    owned, missing = coerce_owned_items(owned_items, db)
    if not owned:
        raise ValueError("没有可用的已有服装，请先上传图片或选择数据库单品")

    nreq = normalize_requirements(requirements or {})

    needed_roles, available_roles, unsupported = _needed_roles(owned, db, nreq["scenes"])

    excluded_categories = set(nreq["excluded_categories"])
    excluded_colors = set(nreq["excluded_colors"])

    grouped: Dict[str, List[Dict[str, Any]]] = {role: [] for role in needed_roles}

    for role in needed_roles:
        for item in db.items():
            if item.get("role") != role:
                continue
            if item.get("category") in excluded_categories:
                continue
            if item.get("color") in excluded_colors:
                continue

            scored = _score_candidate(owned, item, nreq)
            grouped[role].append({
                "id": item["id"],
                "name": item["name"],
                "category": item["category"],
                "role": item["role"],
                "role_label": ROLE_LABEL.get(item["role"], item["role"]),
                "color": item["color"],
                "pattern": item["pattern"],
                "summary": item["summary"],
                "styles": item.get("styles", []),
                "seasons": item.get("seasons", []),
                "scenes": item.get("scenes", []),
                "image": {"available": bool(item.get("image_available"))},
                "score": scored["score"],
                "score_breakdown": scored["score_breakdown"],
                "reasons": scored["reasons"],
                "cautions": scored["cautions"],
                "color_details": scored["color_details"],
                "base64": (
                    db.item_image_base64(item["id"]) if include_image_base64 else None
                ),
            })

        grouped[role].sort(key=lambda x: (-x["score"], x["id"]))
        grouped[role] = _diversify(grouped[role], max(1, int(top_k_per_role)))

    flat = [
        dict(record, suggested_role=role)
        for role in needed_roles
        for record in grouped[role]
    ]

    notes: List[str] = []
    if not needed_roles:
        notes.append("根据已有服装判断当前衣橱已覆盖主要角色，暂未发现必须补充的类别")
    if unsupported:
        notes.append(f"数据库未收录以下角色品类：{'、'.join(unsupported)}")
    if missing:
        notes.append(f"以下单品未在数据库中找到，已忽略：{'、'.join(missing)}")
    if not any(item.get("user_confirmed", True) for item in owned):
        notes.append("部分已有服装来自图片识别且尚未确认，建议先确认识别结果")
    if nreq["excluded_categories"]:
        notes.append(f"已按需求排除品类：{'、'.join(nreq['excluded_categories'])}")

    return {
        "module": "基于用户已有服装的互补单品推荐模块",
        "algorithm_version": f"complementary-{ALGORITHM_VERSION}",
        "owned_items": [_public_owned(item) for item in owned],
        "owned_summary": {
            "roles": unique_list([item["role"] for item in owned]),
            "categories": unique_list([item.get("category") for item in owned if item.get("category")]),
            "colors": unique_list([item.get("color") for item in owned if item.get("color")]),
            "styles": unique_list([s for item in owned for s in item.get("styles", [])]),
            "seasons": unique_list([s for item in owned for s in item.get("seasons", [])]),
        },
        "available_roles": available_roles,
        "missing_roles": needed_roles,
        "missing_role_labels": [ROLE_LABEL.get(role, role) for role in needed_roles],
        "requirements_context": {
            "scenes": nreq["scenes"],
            "styles": nreq["styles"],
            "seasons": nreq["seasons"],
            "excluded_categories": nreq["excluded_categories"],
            "excluded_colors": nreq["excluded_colors"],
        },
        "recommendations": grouped,
        "flat_recommendations": flat,
        "notes": unique_list(notes),
        "limitations": [
            "互补关系基于数据库品类角色与颜色/风格/季节标签推断，不是真实穿着验证。",
            "数据库没有鞋、包、帽等品类，相关建议不会凭空生成。",
            "上传服装若未经确认，其品类/颜色误差会影响互补结果的准确性。",
        ],
    }


def _diversify(records: List[Dict[str, Any]], top_k: int) -> List[Dict[str, Any]]:
    """同类同色的单品只保留一条，避免三条推荐看起来完全一样。"""
    selected: List[Dict[str, Any]] = []
    seen: set = set()

    for record in records:
        key = (record.get("category"), record.get("color"))
        if key in seen:
            continue
        seen.add(key)
        selected.append(record)
        if len(selected) >= top_k:
            break

    if len(selected) < top_k:
        for record in records:
            if record in selected:
                continue
            selected.append(record)
            if len(selected) >= top_k:
                break

    return selected


def _public_owned(item: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": item.get("id"),
        "name": item.get("name"),
        "category": item.get("category"),
        "role": item.get("role"),
        "color": item.get("color"),
        "styles": item.get("styles", []),
        "seasons": item.get("seasons", []),
        "fit": item.get("fit"),
        "source": item.get("source"),
        "user_confirmed": item.get("user_confirmed", True),
        "confidence": item.get("confidence", 1.0),
    }