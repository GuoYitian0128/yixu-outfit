# -*- coding: utf-8 -*-
"""能力 4：基于用户已有服装的完整穿搭方案推荐模块。

利用数据库 outfits + look_items 中的 1800 套方案：
1. 找出能容纳用户已有单品的方案；
2. 给出方案单品清单、匹配理由；
3. 明确区分「已有单品」与「建议替换」，不把用户自己的衣服说成方案自带。
"""

from __future__ import annotations

from itertools import combinations, product
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .complementary import coerce_owned_items, recommend_complementary
from .config import ALGORITHM_VERSION
from .db import WardrobeDB
from .scoring import SCENE_GROUPS, normalize_requirements
from .taxonomy import NEUTRAL_COLORS, ROLE_LABEL, color_harmony
from .text import clamp, round2, unique_list

OUTFIT_WEIGHTS = {
    "item_fit": 0.40,
    "scene": 0.20,
    "season": 0.15,
    "style": 0.15,
    "color_coherence": 0.10,
}

MATCH_THRESHOLD = 62.0
WEAK_MATCH_FLOOR = 45.0

STATUS_EXACT = "已有单品"
STATUS_REPLACE = "建议替换"
STATUS_INCLUDED = "方案自带"
STATUS_OWNED = STATUS_EXACT
STATUS_SUGGESTED = "推荐单品"


def _category_similarity(owned_category: str, look_category: str) -> Tuple[float, str]:
    if not owned_category or not look_category:
        return 50.0, "品类信息不完整"
    if owned_category == look_category:
        return 100.0, f"同为{owned_category}"
    from .taxonomy import CATEGORY_NEAR_MATCH, category_family

    if look_category in CATEGORY_NEAR_MATCH.get(owned_category, []):
        return 78.0, f"{owned_category}与{look_category}为近似品类"
    if category_family(owned_category) and category_family(owned_category) == category_family(look_category):
        return 70.0, f"{owned_category}与{look_category}同属一类"
    return 20.0, f"{owned_category}与{look_category}差异较大"


def _item_match(owned: Dict[str, Any], look_item: Dict[str, Any]) -> Dict[str, Any]:
    if owned.get("role") != look_item.get("role"):
        return {"score": 0.0, "reasons": [], "eligible": False}

    category_score, category_reason = _category_similarity(
        owned.get("category") or "", look_item.get("category") or ""
    )
    color_score, color_reason = color_harmony(owned.get("color"), look_item.get("color"))

    owned_styles = set(owned.get("styles") or [])
    look_styles = set(look_item.get("styles") or [])
    if owned_styles and look_styles:
        style_score = 100.0 if owned_styles & look_styles else 45.0
    else:
        style_score = 60.0

    total = 0.45 * category_score + 0.35 * color_score + 0.20 * style_score
    reasons = [category_reason, color_reason]
    if owned_styles & look_styles:
        reasons.append(f"风格一致：{'、'.join(sorted(owned_styles & look_styles))}")

    return {
        "score": round2(total),
        "reasons": unique_list(reasons),
        "eligible": total >= WEAK_MATCH_FLOOR,
    }


def _scene_score(outfit_scene: str, requested_scenes: List[str]) -> float:
    if not requested_scenes:
        return 60.0
    if outfit_scene in requested_scenes:
        return 100.0

    def group_of(scene: str) -> Optional[str]:
        for name, members in SCENE_GROUPS.items():
            if scene in members:
                return name
        return None

    outfit_group = group_of(outfit_scene)
    for scene in requested_scenes:
        if outfit_group and group_of(scene) == outfit_group:
            return 60.0
    return 25.0


def _season_score(outfit_seasons: List[str], target: List[str]) -> float:
    if not target:
        return 60.0
    if not outfit_seasons:
        return 50.0
    matched = set(target) & set(outfit_seasons)
    if matched:
        return clamp(60.0 + 20.0 * len(matched))
    return 25.0


def _style_score(outfit_styles: List[str], target: List[str]) -> float:
    if not target:
        return 60.0
    matched = set(target) & set(outfit_styles)
    if matched:
        return clamp(65.0 + 15.0 * len(matched))
    return 30.0


def _color_coherence(outfit: Dict[str, Any]) -> float:
    colors = [item.get("color") for item in outfit.get("items", []) if item.get("color")]
    if len(colors) < 2:
        return 80.0
    scores = [color_harmony(a, b)[0] for a, b in combinations(colors, 2)]
    return sum(scores) / len(scores)


def _match_outfit(
    outfit: Dict[str, Any],
    owned: List[Dict[str, Any]],
) -> Dict[str, Any]:
    used_look_items: Dict[str, Dict[str, Any]] = {}
    matches: List[Dict[str, Any]] = []
    unmatched: List[Dict[str, Any]] = []

    for item in owned:
        best: Optional[Tuple[Dict[str, Any], Dict[str, Any]]] = None
        for look_item in outfit.get("items", []):
            if look_item["item_id"] in used_look_items:
                continue
            result = _item_match(item, look_item)
            if not result["eligible"]:
                continue
            if best is None or result["score"] > best[0]["score"]:
                best = (result, look_item)

        if best is None:
            unmatched.append(item)
            continue

        result, look_item = best
        used_look_items[look_item["item_id"]] = look_item

        exact = item.get("id") == look_item["item_id"]
        status = STATUS_EXACT if exact else STATUS_REPLACE

        matches.append({
            "owned_item_id": item.get("id"),
            "owned_item_name": item.get("name"),
            "owned_category": item.get("category"),
            "owned_color": item.get("color"),
            "look_item_id": look_item["item_id"],
            "look_item_name": look_item.get("name"),
            "look_category": look_item.get("category"),
            "look_color": look_item.get("color"),
            "status": status,
            "match_score": result["score"],
            "approved": result["score"] >= MATCH_THRESHOLD,
            "reasons": result["reasons"],
            "note": (
                "数据库中该方案本身包含这件单品"
                if exact
                else "方案原本包含的是数据库中的同角色单品；你的这件属于相似单品，属于建议替换"
            ),
        })

    owned_count = max(1, len(owned))
    slot_count = max(1, len(outfit.get("items", [])))
    owned_coverage = len(matches) / owned_count
    slot_coverage = len(matches) / slot_count
    strong_coverage = sum(1 for m in matches if m["approved"]) / owned_count
    exact_count = sum(1 for m in matches if m["status"] == STATUS_EXACT)

    return {
        "matches": matches,
        "unmatched": unmatched,
        "owned_coverage": owned_coverage,
        "slot_coverage": slot_coverage,
        "strong_coverage": strong_coverage,
        "exact_count": exact_count,
        "used_look_items": used_look_items,
    }


def recommend_outfits(
    owned_items: Iterable[Any],
    db: WardrobeDB,
    requirements: Optional[Dict[str, Any]] = None,
    top_k: int = 5,
    include_image_base64: bool = False,
) -> Dict[str, Any]:
    owned, missing = coerce_owned_items(owned_items, db)
    if not owned:
        raise ValueError("没有可用的已有服装，请先上传图片或选择数据库单品")

    nreq = normalize_requirements(requirements or {})

    # 数据库没有 outfits 表时（如 fashion_dataset_1000），改为算法自动组合方案
    if not db.outfits():
        return _compose_outfits(owned, db, nreq, missing, top_k, include_image_base64)

    owned_seasons: set = set()
    owned_styles: set = set()
    for item in owned:
        owned_seasons |= set(item.get("seasons") or [])
        owned_styles |= set(item.get("styles") or [])

    season_target = nreq["seasons"] or sorted(owned_seasons)
    style_target = nreq["styles"] or sorted(owned_styles)

    scanned = 0
    skipped_no_role = 0
    candidates: List[Dict[str, Any]] = []

    for outfit in db.outfits():
        scanned += 1
        outfit_roles = {item.get("role") for item in outfit.get("items", [])}
        owned_roles = {item.get("role") for item in owned}
        if not (outfit_roles & owned_roles):
            skipped_no_role += 1
            continue

        matched = _match_outfit(outfit, owned)
        if not matched["matches"]:
            continue

        scene_score = _scene_score(outfit.get("scene", ""), nreq["scenes"])
        season_score = _season_score(outfit.get("seasons", []), season_target)
        style_score = _style_score(outfit.get("styles", []), style_target)
        coherence = _color_coherence(outfit)
        item_fit = 100.0 * (
            0.7 * matched["owned_coverage"] + 0.3 * matched["slot_coverage"]
        )

        components = {
            "item_fit": item_fit,
            "scene": scene_score,
            "season": season_score,
            "style": style_score,
            "color_coherence": coherence,
        }
        total = sum(components[key] * OUTFIT_WEIGHTS[key] for key in components)

        # 方案本身包含用户这件衣服时，优先展示，避免把「已有单品」排在「建议替换」后面
        if matched["exact_count"]:
            total = min(100.0, total + 3.0)

        reasons = []
        if nreq["scenes"] and outfit.get("scene") in nreq["scenes"]:
            reasons.append(f"方案场景为「{outfit['scene']}」，与需求一致")
        if set(season_target) & set(outfit.get("seasons", [])):
            reasons.append(f"适用季节：{'、'.join(outfit.get('seasons', []))}")
        if set(style_target) & set(outfit.get("styles", [])):
            reasons.append(f"方案风格：{'、'.join(outfit.get('styles', []))}")
        for match in matched["matches"]:
            prefix = "已有单品可直接沿用" if match["status"] == STATUS_EXACT else "可用你的单品替换"
            reasons.append(
                f"{prefix}：{match['owned_item_name']}（{match['reasons'][0]}）"
            )

        cautions = []
        if outfit.get("caution"):
            cautions.append(outfit["caution"])
        if matched["slot_coverage"] < 1:
            missing_slots = len(outfit.get("items", [])) - len(matched["matches"])
            cautions.append(
                f"方案中还有 {missing_slots} 件单品未被你的衣橱覆盖，需要补充或使用方案自带单品"
            )
        if matched["unmatched"]:
            cautions.append(
                "以下已有服装未能在本方案中找到对应位置："
                + "、".join(item.get("name") or item["id"] for item in matched["unmatched"])
            )

        items_view = []
        for look_item in outfit.get("items", []):
            status = STATUS_INCLUDED
            matched_owned = None
            for match in matched["matches"]:
                if match["look_item_id"] == look_item["item_id"]:
                    status = match["status"]
                    matched_owned = {
                        "owned_item_id": match["owned_item_id"],
                        "owned_item_name": match["owned_item_name"],
                    }
                    break
            items_view.append({
                "display_order": look_item.get("display_order"),
                "item_id": look_item["item_id"],
                "name": look_item.get("name"),
                "category": look_item.get("category"),
                "role": look_item.get("role"),
                "role_label": ROLE_LABEL.get(look_item.get("role"), look_item.get("role")),
                "color": look_item.get("color"),
                "status": status,
                "matched_owned_item": matched_owned,
                "image": {"available": bool(look_item.get("image_available"))},
            })

        candidates.append({
            "id": outfit["id"],
            "title": outfit.get("title"),
            "scene": outfit.get("scene"),
            "seasons": outfit.get("seasons", []),
            "styles": outfit.get("styles", []),
            "palette": outfit.get("palette"),
            "color_reason": outfit.get("color_reason"),
            "fit_advice": outfit.get("fit_advice"),
            "scene_reason": outfit.get("scene_reason"),
            "accessories": outfit.get("accessories"),
            "caution": outfit.get("caution"),
            "image": {
                "available": bool(outfit.get("image_available")),
                "mime": None,
            },
            "score": round2(total),
            "score_breakdown": {key: round2(value) for key, value in components.items()},
            "owned_coverage": round2(matched["owned_coverage"]),
            "slot_coverage": round2(matched["slot_coverage"]),
            "strong_coverage": round2(matched["strong_coverage"]),
            "exact_match": bool(matched["exact_count"]),
            "items": items_view,
            "matches": matched["matches"],
            "reasons": unique_list(reasons),
            "cautions": unique_list(cautions),
        })

    candidates.sort(key=lambda x: (-x["score"], x["id"]))
    selected = candidates[: max(1, int(top_k))]

    if include_image_base64:
        for record in selected:
            encoded = db.outfit_image_base64(record["id"])
            if encoded:
                record["image"]["mime"] = "image/jpeg"
                record["image"]["base64"] = encoded

    exact_count = sum(
        1 for record in selected for match in record["matches"] if match["status"] == STATUS_EXACT
    )
    replace_count = sum(
        1 for record in selected for match in record["matches"] if match["status"] == STATUS_REPLACE
    )

    notes = []
    if missing:
        notes.append(f"以下单品未在数据库中找到，已忽略：{'、'.join(missing)}")
    if not candidates:
        notes.append("没有找到能容纳已有服装的穿搭方案，可尝试减少上传单品或放宽场景条件")
    if replace_count:
        notes.append("标记为「建议替换」的单品并非原方案自带，而是用你的相似单品替换后的效果")
    if not any(item.get("user_confirmed", True) for item in owned):
        notes.append("部分已有服装来自图片识别且尚未确认，建议先确认后再看方案")

    return {
        "module": "基于用户已有服装的完整穿搭方案推荐模块",
        "algorithm_version": f"outfit-{ALGORITHM_VERSION}",
        "owned_items": [
            {
                "id": item.get("id"),
                "name": item.get("name"),
                "category": item.get("category"),
                "role": item.get("role"),
                "color": item.get("color"),
                "styles": item.get("styles", []),
                "source": item.get("source"),
                "user_confirmed": item.get("user_confirmed", True),
            }
            for item in owned
        ],
        "requirements_context": {
            "scenes": nreq["scenes"],
            "styles": nreq["styles"],
            "seasons": nreq["seasons"],
        },
        "outfits_scanned": scanned,
        "outfits_skipped_no_role_slot": skipped_no_role,
        "outfit_source": "curated",
        "outfit_match_count": len(candidates),
        "recommendation_count": len(selected),
        "exact_item_marks": exact_count,
        "replace_item_marks": replace_count,
        "recommendations": selected,
        "notes": unique_list(notes),
        "limitations": [
            "穿搭方案来自数据库已有的成套组合，不会凭空生成新方案。",
            "方案匹配基于品类角色、颜色、风格与季节标签的相似度，不是真实上身效果验证。",
            "「建议替换」表示你的单品与原方案单品属于相似但不同的单品，原方案并不包含你的这件衣服。",
            "数据库方案以 2-3 件单品为主，未包含鞋包配饰的单品记录。",
        ],
    }


def _tag_score(tags: Iterable[str], targets: List[str]) -> float:
    if not targets:
        return 60.0
    matched = set(targets) & set(tags)
    if matched:
        return clamp(70.0 + 15.0 * len(matched))
    return 30.0


def _compose_outfits(
    owned: List[Dict[str, Any]],
    db: WardrobeDB,
    nreq: Dict[str, Any],
    missing: List[str],
    top_k: int,
    include_image_base64: bool,
) -> Dict[str, Any]:
    """数据库没有成套搭配时，用互补单品自动组合方案。

    组合结果明确标注为「算法组合方案」，不会冒充数据库已有的搭配。
    """
    comp = recommend_complementary(
        owned, db, nreq["raw"], top_k_per_role=2, include_image_base64=False
    )
    roles = [role for role in comp["missing_roles"] if comp["recommendations"].get(role)]
    options = [[None] + list(comp["recommendations"][role]) for role in roles]
    combos = list(product(*options)) if roles else [()]

    owned_ids = {item.get("id") for item in owned}
    candidates: List[Dict[str, Any]] = []

    for index, combo in enumerate(combos):
        chosen = [record for record in combo if record]
        if not chosen and len(owned) < 2:
            continue

        items = list(owned) + chosen
        outfit_seasons = unique_list([s for item in items for s in item.get("seasons", [])])
        outfit_styles = unique_list([s for item in items for s in item.get("styles", [])])
        outfit_scenes = unique_list([s for item in items for s in item.get("scenes", [])])
        colors = [item.get("color") for item in items if item.get("color")]

        coherence = _color_coherence({"items": items})
        role_coverage = len(chosen) / len(roles) if roles else 1.0
        item_fit = (
            sum(record["score"] for record in chosen) / len(chosen) if chosen else 60.0
        ) * role_coverage
        season_target = nreq["seasons"] or unique_list(
            [s for item in owned for s in item.get("seasons", [])]
        )
        style_target = nreq["styles"] or unique_list(
            [s for item in owned for s in item.get("styles", [])]
        )

        components = {
            "item_fit": item_fit,
            "scene": _tag_score(outfit_scenes, nreq["scenes"]),
            "season": _season_score(outfit_seasons, season_target),
            "style": _style_score(outfit_styles, style_target),
            "color_coherence": coherence,
        }
        total = sum(components[key] * OUTFIT_WEIGHTS[key] for key in components)

        reasons: List[str] = []
        for item in owned:
            reasons.append(
                f"你的「{item.get('name')}」作为"
                f"{ROLE_LABEL.get(item.get('role'), item.get('role'))}保留在方案中"
            )
        for record in chosen:
            detail = record["reasons"][0] if record.get("reasons") else "与已有服装风格协调"
            reasons.append(
                f"补充{ROLE_LABEL.get(record['role'], record['role'])}："
                f"{record['name']}（{detail}）"
            )

        color_reason = ""
        if len(colors) >= 2:
            worst = min(
                combinations(colors, 2),
                key=lambda pair: color_harmony(pair[0], pair[1])[0],
            )
            color_reason = color_harmony(worst[0], worst[1])[1]
            reasons.append(f"整体配色：{color_reason}")

        cautions = ["该方案由算法基于数据库单品自动组合，不是数据库已有的搭配记录"]
        uncovered = [role for role in roles if role not in {record["role"] for record in chosen}]
        if uncovered:
            cautions.append(
                "该方案未覆盖："
                + "、".join(ROLE_LABEL.get(role, role) for role in uncovered)
            )

        items_view: List[Dict[str, Any]] = []
        for order, item in enumerate(items, 1):
            is_owned = item.get("id") in owned_ids
            entry: Dict[str, Any] = {
                "display_order": order,
                "item_id": item.get("id"),
                "name": item.get("name"),
                "category": item.get("category"),
                "role": item.get("role"),
                "role_label": ROLE_LABEL.get(item.get("role"), item.get("role")),
                "color": item.get("color"),
                "status": STATUS_OWNED if is_owned else STATUS_SUGGESTED,
                "matched_owned_item": None,
                "image": {"available": bool(item.get("image_available", False))},
            }
            if include_image_base64 and not is_owned:
                encoded = db.item_image_base64(item.get("id") or "")
                if encoded:
                    entry["image"]["base64"] = encoded
            items_view.append(entry)

        if len(set(colors)) == 1:
            palette = "同色分层"
        elif all(color in NEUTRAL_COLORS for color in colors):
            palette = "中性色叠搭"
        else:
            palette = "双色呼应"

        candidates.append({
            "id": f"AUTO_{index + 1:03d}",
            "title": " + ".join(item.get("name") or "" for item in items[:3]),
            "scene": nreq["scenes"][0] if nreq["scenes"] else (outfit_scenes[0] if outfit_scenes else ""),
            "seasons": outfit_seasons,
            "styles": outfit_styles,
            "palette": palette,
            "color_reason": color_reason,
            "fit_advice": "；".join(
                reason for record in chosen for reason in record.get("reasons", [])[1:2]
            ),
            "scene_reason": (
                "场景匹配：" + "、".join(sorted(set(nreq["scenes"]) & set(outfit_scenes)))
                if set(nreq["scenes"]) & set(outfit_scenes)
                else ""
            ),
            "accessories": "",
            "caution": "；".join(cautions),
            "image": {"available": False, "note": "算法组合方案没有成套图版"},
            "score": round2(total),
            "score_breakdown": {key: round2(value) for key, value in components.items()},
            "owned_coverage": 1.0,
            "slot_coverage": round2(len(owned) / max(1, len(items))),
            "strong_coverage": 1.0,
            "exact_match": False,
            "source": "auto_composed",
            "items": items_view,
            "matches": [
                {
                    "owned_item_id": item.get("id"),
                    "owned_item_name": item.get("name"),
                    "owned_category": item.get("category"),
                    "owned_color": item.get("color"),
                    "look_item_id": item.get("id"),
                    "look_item_name": item.get("name"),
                    "look_category": item.get("category"),
                    "look_color": item.get("color"),
                    "status": STATUS_OWNED,
                    "match_score": 100.0,
                    "approved": True,
                    "reasons": ["该单品来自你的衣橱"],
                    "note": "算法组合方案中直接沿用你的这件单品",
                }
                for item in owned
            ],
            "reasons": unique_list(reasons),
            "cautions": unique_list(cautions),
        })

    candidates.sort(key=lambda x: (-x["score"], x["id"]))
    selected = candidates[: max(1, int(top_k))]

    notes = ["数据库不含成套搭配方案，以下方案由算法基于互补单品自动组合生成"]
    if missing:
        notes.append(f"以下单品未在数据库中找到，已忽略：{'、'.join(missing)}")
    if not selected:
        notes.append("现有单品不足以组合出完整方案，建议再上传一件不同角色的服装")
    if not any(item.get("user_confirmed", True) for item in owned):
        notes.append("部分已有服装来自图片识别且尚未确认，建议先确认后再看方案")

    return {
        "module": "基于用户已有服装的完整穿搭方案推荐模块",
        "algorithm_version": f"outfit-{ALGORITHM_VERSION}",
        "outfit_source": "auto_composed",
        "owned_items": [
            {
                "id": item.get("id"),
                "name": item.get("name"),
                "category": item.get("category"),
                "role": item.get("role"),
                "color": item.get("color"),
                "styles": item.get("styles", []),
                "source": item.get("source"),
                "user_confirmed": item.get("user_confirmed", True),
            }
            for item in owned
        ],
        "requirements_context": {
            "scenes": nreq["scenes"],
            "styles": nreq["styles"],
            "seasons": nreq["seasons"],
        },
        "outfits_scanned": 0,
        "outfits_skipped_no_role_slot": 0,
        "outfit_match_count": len(candidates),
        "recommendation_count": len(selected),
        "exact_item_marks": 0,
        "replace_item_marks": 0,
        "owned_item_marks": sum(
            1 for record in selected for item in record["items"] if item["status"] == STATUS_OWNED
        ),
        "recommendations": selected,
        "notes": unique_list(notes),
        "limitations": [
            "当前数据库没有成套搭配方案，方案由算法按互补单品组合生成，不是买手既有搭配。",
            "组合依据为品类角色、颜色协调、风格与季节标签，不等于真实上身效果。",
            "数据库没有鞋包配饰类单品，方案不包含鞋包建议。",
            "方案中的单品均来自数据库现有单品，不会虚构不存在款式。",
        ],
    }