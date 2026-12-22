"""「我的衣橱」适配层：图片识别 → 已有服装 → 互补单品 / 整套方案。

封装算法 V4.0 的三项能力，并把结果整理成界面层可直接渲染的结构（补上本地图片路径）：

    能力 2  jiuxu.vision.recognize_image / apply_user_edits  图片识别与用户确认
    能力 3  jiuxu.complementary.recommend_complementary       基于已有服装的互补单品
    能力 4  jiuxu.outfit.recommend_outfits                    基于已有服装的整套方案

约束（来自算法升级要求）：
    - 视觉只识别品类、颜色、图案、风格、版型、季节；
    - 材质成分与防水/防风/保暖等性能不由图片猜测，统一标记为「未验证」；
    - 识别结果必须先经用户确认或修改，才参与后续推荐。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from jiuxu.complementary import recommend_complementary
from jiuxu.outfit import recommend_outfits
from jiuxu.taxonomy import DB_CATEGORIES, SEASONS, STYLES
from jiuxu.vision import (
    apply_user_edits,
    build_features_from_manual_input,
    recognize_image,
    to_owned_item,
)

from modules.catalog import image_for

UPLOAD_CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "uploads"

__all__ = [
    "DB_CATEGORIES",
    "SEASONS",
    "STYLES",
    "add_catalog_item_to_wardrobe",
    "add_features_to_wardrobe",
    "complementary_for",
    "confirm_features",
    "manual_features",
    "outfits_for",
    "recognize_upload",
]


def _save_upload(image_bytes: bytes, garment_id: str) -> str:
    """把用户上传的图片保存到本地缓存，供衣橱卡片回显。"""
    UPLOAD_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_CACHE_DIR / f"{garment_id}.jpg"
    try:
        path.write_bytes(image_bytes)
    except OSError:
        return ""
    return str(path)


def recognize_upload(
    image_bytes: bytes,
    mime: str,
    garment_id: str = "upload_001",
) -> dict[str, Any]:
    """调用 Qwen-VL 识别一件上传的服装，返回待确认的统一特征结构。"""
    features = recognize_image(
        image_bytes=image_bytes,
        mime=mime,
        garment_id=garment_id,
    )
    features["image_file"] = _save_upload(image_bytes, garment_id)
    return features


def manual_features(
    data: dict[str, Any],
    garment_id: str = "upload_manual_001",
) -> dict[str, Any]:
    """不调用视觉模型，由用户直接填写特征（无 API Key 时的降级路径）。"""
    features = build_features_from_manual_input(data, garment_id=garment_id)
    features["image_file"] = ""
    return features


def confirm_features(features: dict[str, Any], edits: dict[str, Any] | None = None) -> dict[str, Any]:
    """应用用户的确认 / 修改，返回已确认的特征结构。"""
    confirmed = apply_user_edits(features, edits or {"confirm": True})
    confirmed["image_file"] = features.get("image_file", "")
    return confirmed


def add_features_to_wardrobe(
    features: dict[str, Any],
    wardrobe: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """把已确认的识别结果加入衣橱列表（同 ID 覆盖，避免重复堆积）。"""
    owned = to_owned_item(features)
    owned["image_file"] = features.get("image_file", "")
    owned["user_confirmed"] = bool(features.get("user_confirmed", True))
    return [item for item in wardrobe if str(item.get("id")) != str(owned["id"])] + [owned]


def add_catalog_item_to_wardrobe(
    item: dict[str, Any],
    wardrobe: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """把画册里的数据库单品加入衣橱（作为「已有单品」参与搭配）。"""
    item_id = str(item.get("id", ""))
    if not item_id:
        return wardrobe
    owned = {
        "id": item_id,
        "name": str(item.get("name") or ""),
        "category": str(item.get("category") or ""),
        "role": str(item.get("role") or ""),
        "color": str(item.get("color") or ""),
        "styles": list(item.get("styles") or []),
        "scenes": list(item.get("scenes") or []),
        "seasons": list(item.get("seasons") or []),
        "source": "db",
        "user_confirmed": True,
        "confidence": 1.0,
        "image_file": item.get("image_file") or image_for(item_id),
    }
    return [item for item in wardrobe if str(item.get("id")) != item_id] + [owned]


def _with_image(record: dict[str, Any]) -> dict[str, Any]:
    record = dict(record)
    record["image_file"] = image_for(str(record.get("id", "")))
    return record


def complementary_for(
    owned: list[dict[str, Any]],
    requirements: dict[str, Any] | None = None,
    top_k_per_role: int = 3,
) -> dict[str, Any]:
    """能力 3：按缺失角色给出互补单品推荐。"""
    from modules.catalog import get_db

    result = recommend_complementary(
        owned,
        get_db(),
        requirements or {},
        top_k_per_role=top_k_per_role,
    )
    result["recommendations"] = {
        role: [_with_image(record) for record in records]
        for role, records in (result.get("recommendations") or {}).items()
    }
    result["flat_recommendations"] = [
        _with_image(record) for record in (result.get("flat_recommendations") or [])
    ]
    return result


def outfits_for(
    owned: list[dict[str, Any]],
    requirements: dict[str, Any] | None = None,
    top_k: int = 3,
) -> dict[str, Any]:
    """能力 4：基于已有服装给出整套穿搭方案（区分已有单品与推荐单品）。"""
    from modules.catalog import get_db

    result = recommend_outfits(
        owned,
        get_db(),
        requirements or {},
        top_k=top_k,
    )
    owned_images = {
        str(item.get("id") or ""): str(item.get("image_file") or "")
        for item in owned
        if item.get("id")
    }
    for record in result.get("recommendations") or []:
        for entry in record.get("items") or []:
            item_id = str(entry.get("item_id") or "")
            entry["image_file"] = owned_images.get(item_id) or image_for(item_id)
    return result