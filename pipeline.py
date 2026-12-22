# -*- coding: utf-8 -*-
"""四项能力的统一编排入口。"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from .complementary import recommend_complementary
from .config import ALGORITHM_VERSION, resolve_db_path
from .db import WardrobeDB
from .outfit import recommend_outfits
from .requirements import parse_requirements_auto
from .scoring import recommend as recommend_by_requirements
from .vision import (
    apply_user_edits,
    build_features_from_manual_input,
    recognize_image,
)


def _db(db: Optional[WardrobeDB], db_path: Optional[str]) -> WardrobeDB:
    return db or WardrobeDB(db_path)


def recommend_by_text(
    query: Optional[str] = None,
    requirements: Optional[Dict[str, Any]] = None,
    db_path: Optional[str] = None,
    top_k: int = 10,
    include_image_base64: bool = False,
    allow_offline: bool = True,
) -> Dict[str, Any]:
    """能力 1：文字输入推荐。

    可以直接传 query（自动调用 Qwen 解析），也可以传已解析好的 requirements。
    """
    parse_meta: Dict[str, Any] = {"parser": "provided_requirements", "fallback": False}

    if requirements is None:
        if not query:
            raise ValueError("必须提供 query 或 requirements")
        requirements, parse_meta = parse_requirements_auto(query, allow_offline=allow_offline)

    with _db(None, db_path) as database:
        result = recommend_by_requirements(
            requirements,
            database,
            top_k=top_k,
            include_image_base64=include_image_base64,
        )

    result["module"] = "文字输入推荐模块"
    result["input"] = {"query": query, "requirements": requirements}
    result["parse_meta"] = parse_meta
    return result


def recognize_garment(
    image_path: str,
    garment_id: Optional[str] = None,
    edits: Optional[Dict[str, Any]] = None,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """能力 2：图片识别，可附带用户修改。"""
    features = recognize_image(
        image_path=image_path,
        garment_id=garment_id,
        model=model,
    )
    if edits:
        features = apply_user_edits(features, edits)
    return {
        "module": "图片上传识别模块",
        "algorithm_version": f"vision-{ALGORITHM_VERSION}",
        "features": features,
        "notes": [
            "识别结果需要用户确认后才能进入推荐流程。",
            "材质成分、防水、保暖等性能无法从图片判断，已标记为未验证。",
        ],
    }


def features_from_manual(
    data: Dict[str, Any],
    garment_id: str = "upload_manual_001",
) -> Dict[str, Any]:
    """能力 2 的补充入口：用户直接填写服装特征。"""
    features = build_features_from_manual_input(data, garment_id)
    return {
        "module": "图片上传识别模块",
        "algorithm_version": f"vision-{ALGORITHM_VERSION}",
        "features": features,
        "notes": ["该结果由用户手动填写，视为已确认。"],
    }


def recommend_for_wardrobe(
    owned_items: Iterable[Any],
    requirements: Optional[Dict[str, Any]] = None,
    db_path: Optional[str] = None,
    top_k_per_role: int = 3,
    top_k_outfits: int = 5,
    include_image_base64: bool = False,
) -> Dict[str, Any]:
    """能力 3 + 能力 4：基于已有服装的互补单品与整套方案。"""
    with _db(None, db_path) as database:
        complementary = recommend_complementary(
            owned_items,
            database,
            requirements=requirements,
            top_k_per_role=top_k_per_role,
            include_image_base64=include_image_base64,
        )
        outfits = recommend_outfits(
            owned_items,
            database,
            requirements=requirements,
            top_k=top_k_outfits,
            include_image_base64=include_image_base64,
        )

    return {
        "algorithm_version": ALGORITHM_VERSION,
        "owned_items": complementary["owned_items"],
        "requirements_context": complementary["requirements_context"],
        "complementary": complementary,
        "outfits": outfits,
    }


def recommend_from_uploads(
    image_paths: List[str],
    requirements: Optional[Dict[str, Any]] = None,
    edits_list: Optional[List[Dict[str, Any]]] = None,
    db_path: Optional[str] = None,
    top_k_per_role: int = 3,
    top_k_outfits: int = 5,
) -> Dict[str, Any]:
    """完整链路：上传图片 → 识别 → 用户确认 → 互补单品 + 整套方案。"""
    if not image_paths:
        raise ValueError("至少需要一张图片")

    edits_list = edits_list or []
    recognized: List[Dict[str, Any]] = []

    for index, image_path in enumerate(image_paths):
        edits = edits_list[index] if index < len(edits_list) else None
        result = recognize_garment(
            image_path=image_path,
            garment_id=f"upload_{index + 1:03d}",
            edits=edits,
        )
        recognized.append(result["features"])

    from .vision import to_owned_item

    owned_items = [to_owned_item(features) for features in recognized]
    wardrobe = recommend_for_wardrobe(
        owned_items,
        requirements=requirements,
        db_path=db_path,
        top_k_per_role=top_k_per_role,
        top_k_outfits=top_k_outfits,
    )

    return {
        "algorithm_version": ALGORITHM_VERSION,
        "recognized_garments": recognized,
        "requires_user_confirmation": any(
            not features.get("user_confirmed") for features in recognized
        ),
        **wardrobe,
    }


def database_stats(db_path: Optional[str] = None) -> Dict[str, Any]:
    with _db(None, db_path) as database:
        return database.stats()


def check_database(db_path: Optional[str] = None) -> Dict[str, Any]:
    path = resolve_db_path(db_path)
    return {"db_path": str(path), "exists": path.exists()}