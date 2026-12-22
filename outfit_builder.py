"""个性化造型生成：把需求解析结果交给算法 V4.0 检索排序，组成三套造型。

数据流：
    parse_requirements() 的结构化需求
        -> jiuxu.scoring.recommend()      （算法 V4.0 · 文字需求推荐）
        -> 按单品角色划分（上装 / 下装 / 外搭 / 连身）
        -> 组合成 3 套互不重复的造型，供右侧「穿搭推荐方案」展示

说明：
    - 检索排序完全复用 ``jiuxu``（V4.0）的 TF-IDF + 多维动态加权评分；
    - 算法输出的是「单品排序」，本模块只负责把高分单品按服装结构组合成完整造型，
      不修改任何单品评分；
    - 排除品类 / 排除颜色 / 版型与面料惩罚 / 场景权重等均由算法本身处理；
    - 对外暴露的函数名与返回结构与旧版保持一致，界面层无需改动即可复用。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jiuxu.scoring import recommend as _score_recommend
from jiuxu.taxonomy import ROLE_LABEL as _V4_ROLE_LABEL
from jiuxu.taxonomy import color_harmony, role_of_category

from modules.catalog import get_db, image_for, load_catalog

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 算法 V4.0 的五个角色 -> 前端造型角色 key（沿用旧版 key，保证渲染层不改）
ROLE_KEY_BY_V4: dict[str, str] = {
    "上装": "top",
    "下装": "bottom",
    "外搭": "outer",
    "连身": "dress",
    "袜类": "legwear",
}

ROLE_LABELS = {
    "top": "上装",
    "bottom": "下装",
    "outer": "外套",
    "dress": "连衣裙",
    "legwear": "袜类",
}

# 每套造型最多展示的单品数量（上装 + 下装 + 可能的叠穿外套）
MAX_ITEMS_PER_LOOK = 3

# 参与造型组合的角色（袜类单品不进入整身造型，仅在互补推荐里出现）
LOOK_ROLES = ("dress", "outer", "top", "bottom")


class OutfitError(RuntimeError):
    """特征库缺失、检索失败或无法组成造型时抛出，由界面层转为可读提示。"""


def classify_role(categories: list[str] | tuple[str, ...]) -> str | None:
    """按品类把单品归入造型角色；无法归类的返回 None。"""
    for raw in categories or []:
        text = str(raw).strip()
        if not text:
            continue
        key = ROLE_KEY_BY_V4.get(text)
        if key:
            return key
        key = ROLE_KEY_BY_V4.get(role_of_category(text) or "")
        if key:
            return key
    return None


def load_features() -> dict[str, Any]:
    """读取 V4 数据库的特征库结构（含品类、结构特征、面料、标签）。"""
    try:
        return get_db().feature_bundle()
    except Exception as exc:
        raise OutfitError(
            f"无法读取服装数据库（{type(exc).__name__}）：{exc}"
        ) from exc


def recommend(
    requirements: dict[str, Any],
    features: dict[str, Any] | None = None,
    top_k: int = 100,
) -> dict[str, Any]:
    """执行算法 V4.0 的单品检索排序（保持旧版三参数签名）。"""
    return _score_recommend(requirements or {}, get_db(), top_k=max(1, int(top_k)))


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(v for v in values if v))


def _build_candidates(ranked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把算法排序结果整理为带造型角色、本地图片路径的候选单品（保持原排序）。"""
    candidates: list[dict[str, Any]] = []
    for rec in ranked:
        category = str(rec.get("category") or "").strip()
        role = classify_role([category] or list(rec.get("categories") or []))
        if role is None:
            continue
        recommendation = rec.get("recommendation") or {}
        reasons = [
            str(reason).strip()
            for reason in (recommendation.get("matched_reasons") or [])
            if str(reason).strip()
        ]
        notes = [
            str(note).strip()
            for note in (recommendation.get("compatibility_notes") or [])
            if str(note).strip()
        ]
        item_id = str(rec.get("id", ""))
        candidates.append(
            {
                "id": item_id,
                "name": str(rec.get("name") or "").strip(),
                "description": str(rec.get("summary") or rec.get("description") or "").strip(),
                "description_cn": str(rec.get("summary") or "").strip(),
                "description_en": str(rec.get("description") or "").strip(),
                "categories": [category] if category else [],
                "category_text": category,
                "color": str(rec.get("color") or ""),
                "pattern": str(rec.get("pattern") or ""),
                "role": role,
                "role_label": ROLE_LABELS[role],
                "score": float(rec.get("score", 0.0)),
                "image_file": image_for(item_id),
                "reasons": reasons[:3],
                "cautions": notes[:2],
            }
        )
    return candidates


def _pick_items(
    roles: list[str],
    pools: dict[str, list[dict[str, Any]]],
    used: set[str],
) -> list[dict[str, Any]] | None:
    """按角色顺序取当前排名最高且未使用过的单品。"""
    chosen: list[dict[str, Any]] = []
    for role in roles:
        pool = pools.get(role, [])
        pick = next((c for c in pool if c["id"] not in used), None)
        if pick is None:
            return None
        chosen.append(pick)
        used.add(pick["id"])
    return chosen


def _summarize_reasons(items: list[dict[str, Any]]) -> str:
    """把算法 V4.0 的单品匹配理由整理成一段适合界面展示的推荐说明。"""
    matched: list[str] = []
    cautions: list[str] = []
    for item in items:
        for reason in item.get("reasons") or []:
            text = str(reason).strip()
            if not text or text in matched:
                continue
            if text.startswith("品类为近似匹配") or text.startswith("主要依据文本相似度"):
                continue
            matched.append(text)
        for note in item.get("cautions") or []:
            text = str(note).strip()
            if text and text not in cautions:
                cautions.append(text)

    colors = [item.get("color") for item in items if item.get("color")]
    color_note = ""
    if len(colors) >= 2:
        pairs = [
            color_harmony(colors[i], colors[j])
            for i in range(len(colors))
            for j in range(i + 1, len(colors))
        ]
        if pairs:
            best = max(pairs, key=lambda pair: pair[0])
            color_note = f"整体配色：{best[1]}"

    parts = _unique(matched)[:4]
    if color_note:
        parts.append(color_note)
    summary = "；".join(parts) if parts else "主要依据与需求的文本相关性排序。"
    if cautions:
        caution_text = "；".join(c.rstrip("。；; ") for c in _unique(cautions)[:2])
        summary = summary.rstrip("。；; ") + "。注意：" + caution_text
    return summary


def _look_tags(requirements: dict[str, Any]) -> list[str]:
    """从需求里提炼造型标签（风格 / 场景 / 目的地或季节），最多 3 个。"""
    tags: list[str] = []
    for key in ("style_preferences", "occasion"):
        values = requirements.get(key) or []
        if isinstance(values, list):
            for value in values:
                if str(value).strip():
                    tags.append(str(value).strip())
                    break
    for key in ("destination", "season"):
        value = requirements.get(key)
        if isinstance(value, str) and value.strip():
            tags.append(value.strip())
            break
    return _unique(tags)[:3]


def _look_title(theme: str, items: list[dict[str, Any]]) -> str:
    roles = [item["role"] for item in items]
    if "dress" in roles:
        combo = "连衣裙"
    elif "outer" in roles:
        combo = "外套叠穿"
    else:
        top = next((i for i in items if i["role"] == "top"), None)
        bottom = next((i for i in items if i["role"] == "bottom"), None)
        top_cat = top["category_text"] if top and top.get("category_text") else "上装"
        bottom_cat = bottom["category_text"] if bottom and bottom.get("category_text") else "下装"
        combo = f"{top_cat} × {bottom_cat}"
    return f"{theme} · {combo}"


def build_looks(
    requirements: dict[str, Any],
    count: int = 3,
    top_k: int = 100,
) -> list[dict[str, Any]]:
    """按用户结构化需求输出三套造型。

    Args:
        requirements: ``parse_requirements()`` 返回的结构化需求字典。
        count: 期望的造型套数，默认 3。
        top_k: 参与组合的检索候选数量。

    Returns:
        造型列表，每套含 title / tags / score / reason / items。
    """
    if not isinstance(requirements, dict) or not requirements:
        raise OutfitError("缺少结构化需求，无法生成造型推荐。")

    try:
        result = recommend(requirements, load_features(), top_k=max(top_k, 1))
    except Exception as exc:  # 算法内部异常统一转成可读错误
        raise OutfitError(f"服装检索排序失败（{type(exc).__name__}）：{exc}") from exc

    ranked = result.get("recommendations") or []
    candidates = _build_candidates(ranked)
    if not candidates:
        raise OutfitError("排除条件下没有剩余可组合的单品，请适当放宽排除品类。")

    top_score = max(c["score"] for c in candidates)
    threshold = max(8.0, top_score * 0.45)

    pools: dict[str, list[dict[str, Any]]] = {role: [] for role in LOOK_ROLES}
    for candidate in candidates:
        if candidate["role"] in pools:
            pools[candidate["role"]].append(candidate)

    # 连衣裙 / 外套只在相关度达标时参与造型，避免把低分单品硬凑成一套
    strict_pools = {
        role: [c for c in pools[role] if c["score"] >= threshold]
        for role in ("dress", "outer")
    }
    # 上装 / 下装：先用达标单品，再按排名用其余单品补足三套
    base_pools = {
        role: [c for c in pools[role] if c["score"] >= threshold]
        + [c for c in pools[role] if c["score"] < threshold]
        for role in ("top", "bottom")
    }

    templates: list[dict[str, Any]] = []
    if strict_pools["dress"]:
        templates.append({"roles": ["dress"]})
    if strict_pools["outer"] and base_pools["top"] and base_pools["bottom"]:
        templates.append({"roles": ["outer", "top", "bottom"]})
    if base_pools["top"] and base_pools["bottom"]:
        templates.append({"roles": ["top", "bottom"]})

    if not templates:
        raise OutfitError("当前候选单品不足以组成完整造型（缺少上装或下装）。")

    styles = [str(s) for s in (requirements.get("style_preferences") or []) if str(s).strip()]
    occasions = [str(o) for o in (requirements.get("occasion") or []) if str(o).strip()]
    theme = (
        styles[0]
        if styles
        else occasions[0]
        if occasions
        else str(requirements.get("season") or "").strip() or "日常"
    )
    tags = _look_tags(requirements)

    used: set[str] = set()
    looks: list[dict[str, Any]] = []
    combined_pools = {
        **base_pools,
        "dress": strict_pools["dress"],
        "outer": strict_pools["outer"],
    }

    def _append_look(roles: list[str]) -> bool:
        chosen = _pick_items(roles, combined_pools, used)
        if not chosen:
            return False
        chosen = chosen[:MAX_ITEMS_PER_LOOK]
        score = round(sum(item["score"] for item in chosen) / len(chosen), 1)
        title = _look_title(theme, chosen)
        if any(look["title"] == title for look in looks):
            title = f"{title} · 方案{len(looks) + 1}"
        looks.append(
            {
                "title": title,
                "tags": tags,
                "score": score,
                "reason": _summarize_reasons(chosen),
                "items": chosen,
            }
        )
        return True

    # 第一轮：每个模板各出一套（连衣裙 / 外套叠穿 / 基础上下装）
    for template in templates:
        if len(looks) >= count:
            break
        _append_look(template["roles"])

    # 补足套数：优先重复基础/叠穿等非连衣裙模板，让三套造型的廓形更丰富
    fill_templates = [t for t in templates if "dress" not in t["roles"]] + [
        t for t in templates if "dress" in t["roles"]
    ]
    attempts = 0
    max_attempts = count * len(fill_templates) + count
    while len(looks) < count and attempts < max_attempts:
        template = fill_templates[attempts % len(fill_templates)]
        attempts += 1
        _append_look(template["roles"])

    if not looks:
        raise OutfitError("未能组合出完整造型，请尝试补充上装或下装相关需求。")
    return looks