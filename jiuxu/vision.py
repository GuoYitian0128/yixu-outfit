# -*- coding: utf-8 -*-
"""能力 2：图片上传识别。

设计约束（来自升级要求）：
1. 只识别视觉上可靠的属性：品类、颜色、图案、风格、版型、适用季节。
2. 材质成分、防水、防风、保暖、防晒等性能不允许由视觉模型猜测，一律留空并标注未验证。
3. 识别结果必须允许用户确认与修改（apply_user_edits）。
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import get_api_key, get_base_url, get_vision_model
from .taxonomy import (
    DB_CATEGORIES,
    SEASONS,
    STYLES,
    VISION_UNVERIFIABLE,
    role_of_category,
)
from .text import confidence_band, unique_list

UNIFIED_FIELDS = [
    "garment_id", "name", "category", "color", "pattern", "style",
    "fit", "season", "confidence", "user_confirmed",
]

EDITABLE_FIELDS = ["name", "category", "color", "pattern", "style", "fit", "season"]

FIT_VOCABULARY = ["宽松", "常规", "修身", "紧身"]

PATTERN_VOCABULARY = [
    "纯色", "条纹", "格纹", "波点", "印花", "刺绣", "拼接", "提花",
    "蕾丝", "牛仔", "肌理", "金属感", "亮片",
]

RECOGNITION_PROMPT = f"""你是一名服装图像识别助手。请只输出一个 JSON 对象，不要输出任何解释文字。

识别范围仅限图片中可直接观察到的属性：
- category：服装品类，必须从以下列表中选一个：{', '.join(DB_CATEGORIES)}；无法判断时填 null。
- name：一句简短中文名称，例如“米白色针织开衫”。
- color：主要颜色数组，使用中文颜色名，例如 ["米白色"]。
- pattern：图案或表面效果，建议从 {', '.join(PATTERN_VOCABULARY)} 中选；无法判断时填 null。
- style：风格数组，只能从 {', '.join(STYLES)} 中选，最多 2 个。
- fit：版型，只能从 {', '.join(FIT_VOCABULARY)} 中选；无法判断时填 null。
- season：适用季节数组，只能从 {', '.join(SEASONS)} 中选。
- confidence：0 到 1 之间的整体置信度。

严禁猜测或输出以下内容（必须不出现在结果中）：
{', '.join(VISION_UNVERIFIABLE)}。
这些属性无法从图片可靠判断，即使看起来“像”也不要填写。

输出格式：
{{
  "name": "...",
  "category": "...",
  "color": ["..."],
  "pattern": "...",
  "style": ["..."],
  "fit": "...",
  "season": ["..."],
  "confidence": 0.0
}}"""


# ============================================================
# 工具
# ============================================================

def _mime_of(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".png"}:
        return "image/png"
    if suffix in {".webp"}:
        return "image/webp"
    if suffix in {".bmp"}:
        return "image/bmp"
    return "image/jpeg"


def _to_data_uri(image_bytes: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(image_bytes).decode('ascii')}"


def _strip_json_block(text: str) -> str:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if fenced:
        return fenced.group(1)
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        return text[start: end + 1]
    return text


def _as_str(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"null", "none", "unknown", "不确定", "无法判断"}:
        return None
    return text


# ============================================================
# 统一特征结构
# ============================================================

def normalize_recognized(raw: Dict[str, Any], garment_id: str) -> Dict[str, Any]:
    """把模型输出规整成统一服装特征结构，并剔除不可验证属性。"""
    raw = raw or {}

    category = _as_str(raw.get("category"))
    if category and category not in DB_CATEGORIES:
        # 允许同义词落到数据库品类
        from .taxonomy import category_aliases_of

        aliases = category_aliases_of(category)
        category = aliases[0] if aliases else None

    colors = raw.get("color")
    if isinstance(colors, str):
        colors = [colors]
    colors = [str(c).strip() for c in (colors or []) if str(c).strip()]

    styles = [s for s in (raw.get("style") or []) if s in STYLES]
    seasons = [s for s in (raw.get("season") or []) if s in SEASONS]

    fit = _as_str(raw.get("fit"))
    if fit and fit not in FIT_VOCABULARY:
        fit = None

    pattern = _as_str(raw.get("pattern"))
    name = _as_str(raw.get("name")) or (f"{colors[0]}{category}" if colors and category else category or "")

    try:
        confidence = float(raw.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = max(0.0, min(1.0, confidence))

    features = {
        "garment_id": garment_id,
        "name": name,
        "category": category,
        "role": role_of_category(category),
        "color": colors,
        "pattern": pattern,
        "style": styles,
        "fit": fit,
        "season": seasons,
        "confidence": round(confidence, 3),
        "confidence_band": confidence_band(confidence),
        "user_confirmed": False,
        "source": "image_recognition",
        # 视觉无法判断，保留未知状态
        "composition_materials": None,
        "functional_attributes": None,
        "unknown_or_unverified": list(VISION_UNVERIFIABLE),
        "needs_review": True,
        "review_hint": "请确认品类、颜色、风格与版型，可修改后再参与推荐",
    }

    missing = [field for field in ["category", "color"] if not features[field]]
    features["missing_fields_vlm"] = missing
    if missing:
        features["needs_review"] = True
        features["review_hint"] = f"模型无法可靠判断 {'、'.join(missing)}，请手动补充"

    return features


def apply_user_edits(
    features: Dict[str, Any],
    edits: Dict[str, Any],
) -> Dict[str, Any]:
    """应用用户的确认/修改。

    edits 支持：
        {"category": "针织衫", "color": ["米白"], "style": ["简约"], ...}
    也支持逐字段确认：{"confirm": True}
    """
    result = json.loads(json.dumps(features, ensure_ascii=False))
    history: List[Dict[str, Any]] = []

    old_category = result.get("category")
    old_name = result.get("name") or ""

    for field, value in (edits or {}).items():
        if field == "confirm":
            continue
        if field not in EDITABLE_FIELDS:
            continue

        old = result.get(field)
        if field in {"color", "style", "season"}:
            if isinstance(value, str):
                value = [value]
            value = [str(v).strip() for v in value if str(v).strip()]

        if value == old:
            continue

        result[field] = value
        history.append({"field": field, "from": old, "to": value})

    if result.get("category"):
        aliases = [result["category"]] if result["category"] in DB_CATEGORIES else None
        if aliases is None:
            from .taxonomy import category_aliases_of

            aliases = category_aliases_of(result["category"])
            if aliases:
                history.append({
                    "field": "category",
                    "from": result["category"],
                    "to": aliases[0],
                    "reason": "映射到数据库品类",
                })
                result["category"] = aliases[0]
            else:
                result["category_out_of_vocabulary"] = True
        result["role"] = role_of_category(result["category"])

    if not result.get("name") and result.get("category"):
        colors = result.get("color") or []
        result["name"] = (colors[0] if colors else "") + result["category"]
    elif old_category and result.get("category") != old_category and old_category in old_name:
        result["name"] = old_name.replace(old_category, result["category"])

    result["user_confirmed"] = True
    result["needs_review"] = False
    result["edit_history"] = history
    # 用户确认后的结果视为确定值
    result["confidence"] = 1.0
    result["confidence_band"] = confidence_band(1.0)
    result["missing_fields_vlm"] = [
        field for field in ["category", "color"] if not result.get(field)
    ]
    return result


# ============================================================
# 调用 Qwen-VL
# ============================================================

def recognize_image(
    image_path: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    mime: Optional[str] = None,
    garment_id: Optional[str] = None,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """调用 Qwen-VL 识别单张服装图片，返回统一特征结构。"""
    if image_bytes is None:
        if not image_path:
            raise ValueError("必须提供 image_path 或 image_bytes")
        path = Path(image_path)
        if not path.exists():
            raise FileNotFoundError(f"找不到图片：{path}")
        image_bytes = path.read_bytes()
        mime = mime or _mime_of(path)
        if garment_id is None:
            garment_id = f"upload_{path.stem}"

    mime = mime or "image/jpeg"
    garment_id = garment_id or "upload_001"

    api_key = get_api_key()
    if not api_key:
        raise RuntimeError(
            "未配置 DASHSCOPE_API_KEY，无法调用 Qwen-VL。"
            "可改用 build_features_from_manual_input() 由用户直接填写特征。"
        )

    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("缺少 openai 依赖，请运行：pip install openai") from exc

    client = OpenAI(api_key=api_key, base_url=get_base_url())
    response = client.chat.completions.create(
        model=model or get_vision_model(),
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": _to_data_uri(image_bytes, mime)}},
                    {"type": "text", "text": RECOGNITION_PROMPT},
                ],
            }
        ],
        temperature=0.1,
    )

    content = response.choices[0].message.content or ""
    if isinstance(content, list):
        content = "".join(
            part.get("text", "") for part in content if isinstance(part, dict)
        )

    try:
        raw = json.loads(_strip_json_block(content))
    except json.JSONDecodeError as exc:
        raise ValueError(f"视觉模型返回内容无法解析为 JSON：{content[:200]}") from exc

    return normalize_recognized(raw, garment_id)


def build_features_from_manual_input(
    data: Dict[str, Any],
    garment_id: str = "upload_manual_001",
) -> Dict[str, Any]:
    """用户手动填写（或确认后）的服装特征，跳过视觉识别。"""
    features = normalize_recognized(data, garment_id)
    features["source"] = "manual_input"
    features["confidence"] = 1.0
    features["confidence_band"] = "high"
    return apply_user_edits(features, {"confirm": True})


def to_owned_item(features: Dict[str, Any]) -> Dict[str, Any]:
    """把上传特征转换为与数据库单品同构的「已有服装」结构，供能力 3/4 使用。"""
    category = features.get("category")
    colors = features.get("color")
    if isinstance(colors, str):
        colors = [colors]
    colors = [c for c in (colors or []) if c] or list(features.get("colors") or [])
    styles = features.get("style") or features.get("styles") or []
    seasons = features.get("season") or features.get("seasons") or []

    return {
        "id": features.get("garment_id") or features.get("id") or "upload_001",
        "name": features.get("name") or (f"{colors[0] if colors else ''}{category or ''}"),
        "category": category,
        "role": features.get("role") or role_of_category(category),
        "color": colors[0] if colors else "",
        "colors": colors,
        "pattern": features.get("pattern"),
        "styles": unique_list(styles),
        "scenes": unique_list(features.get("scenes") or []),
        "seasons": unique_list(seasons),
        "fit": features.get("fit"),
        "source": "upload",
        "user_confirmed": bool(features.get("user_confirmed")),
        "confidence": features.get("confidence", 0.0),
        "image_available": False,
    }