# -*- coding: utf-8 -*-
"""用户需求解析：Qwen Plus 优先，离线规则解析作为降级方案。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import get_api_key, get_base_url, get_text_model
from .taxonomy import (
    COLOR_WORDS,
    FUNCTION_ALIASES,
    OCCASION_SCENE_MAP,
    SEASON_MAP,
    STYLE_MAP,
    category_aliases_of,
)
from .text import as_list, unique_list

PROMPT_PATH = Path(__file__).resolve().parent.parent / "requirement_parser" / "system_prompt.txt"

DEFAULT_RESULT: Dict[str, Any] = {
    "body_type": None,
    "body_features": [],
    "destination": None,
    "occasion": [],
    "travel_date": None,
    "season": None,
    "style_preferences": [],
    "functional_requirements": [],
    "budget": {"amount": None, "currency": "CNY"},
    "preferred_categories": [],
    "excluded_categories": [],
    "color_preferences": [],
    "excluded_colors": [],
    "fit_preferences": [],
    "explicit_requirements": [],
    "inferred_requirements": [],
    "missing_information": [],
}

ARRAY_FIELDS = [
    "body_features", "occasion", "style_preferences", "functional_requirements",
    "preferred_categories", "excluded_categories", "color_preferences",
    "excluded_colors", "fit_preferences", "explicit_requirements",
    "inferred_requirements", "missing_information",
]

_NEGATION_MARKERS = ["不要", "不喜欢", "不想", "不用", "避免", "排除", "忌"]


def normalize_parsed(data: Dict[str, Any]) -> Dict[str, Any]:
    """补齐字段并统一类型，兼容旧版解析结果。"""
    result = json.loads(json.dumps(DEFAULT_RESULT, ensure_ascii=False))
    if not isinstance(data, dict):
        return result

    for key, default in DEFAULT_RESULT.items():
        if key not in data or data[key] is None:
            continue
        if isinstance(default, list):
            value = data[key]
            if isinstance(value, str):
                result[key] = [value] if value.strip() else []
            elif isinstance(value, list):
                result[key] = [str(x).strip() for x in value if str(x).strip()]
        elif isinstance(default, dict):
            if isinstance(data[key], dict):
                result[key].update(data[key])
        else:
            result[key] = data[key]

    return result


# ============================================================
# Qwen 解析
# ============================================================

def _load_prompt() -> str:
    if not PROMPT_PATH.exists():
        raise FileNotFoundError(f"缺少提示词文件：{PROMPT_PATH}")
    return PROMPT_PATH.read_text(encoding="utf-8")


def parse_requirements(
    user_input: str,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """调用 Qwen Plus 把自然语言需求转成结构化 JSON。"""
    if not user_input or not user_input.strip():
        raise ValueError("用户输入不能为空")

    api_key = get_api_key()
    if not api_key:
        raise RuntimeError(
            "未配置 DASHSCOPE_API_KEY，无法调用 Qwen 解析需求。"
            "可改用 parse_requirements_auto(..., allow_offline=True) 的规则解析。"
        )

    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("缺少 openai 依赖，请运行：pip install openai") from exc

    client = OpenAI(api_key=api_key, base_url=get_base_url())
    response = client.chat.completions.create(
        model=model or get_text_model(),
        messages=[
            {"role": "system", "content": _load_prompt()},
            {"role": "user", "content": user_input},
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )
    content = response.choices[0].message.content
    if not content:
        raise ValueError("模型没有返回有效内容")

    return normalize_parsed(json.loads(content))


# ============================================================
# 离线规则解析（无 API Key / 单元测试时使用）
# ============================================================

def _split_requirements(text: str, vocabulary: List[str]) -> Tuple[List[str], List[str]]:
    """在文本中区分「想要」与「不想要」的词。"""
    wanted: List[str] = []
    excluded: List[str] = []
    lowered = text.lower()

    for word in vocabulary:
        position = lowered.find(word)
        if position < 0:
            continue
        window = lowered[max(0, position - 6): position]
        if any(marker in window for marker in _NEGATION_MARKERS):
            excluded.append(word)
        else:
            wanted.append(word)

    return unique_list(wanted), unique_list(excluded)


def parse_requirements_offline(user_input: str) -> Dict[str, Any]:
    text = user_input or ""
    result = json.loads(json.dumps(DEFAULT_RESULT, ensure_ascii=False))

    # 季节
    for token in sorted(SEASON_MAP, key=len, reverse=True):
        if token in text:
            result["season"] = token
            break

    # 场景
    scenes: List[str] = []
    for token, mapped in OCCASION_SCENE_MAP.items():
        if token in text:
            scenes.extend(mapped)
    result["occasion"] = unique_list(scenes)

    # 风格
    styles: List[str] = []
    for token, mapped in STYLE_MAP.items():
        if token in text:
            styles.extend(mapped)
    result["style_preferences"] = unique_list(styles)

    # 功能
    functions: List[str] = []
    for token, canonical in FUNCTION_ALIASES.items():
        if token in text:
            functions.append(canonical)
    for token in ["保暖", "透气", "防晒", "防风", "防水", "速干", "舒适", "轻薄"]:
        if token in text:
            functions.append(token)
    result["functional_requirements"] = unique_list(functions)

    # 颜色
    colors: List[str] = []
    excluded_colors: List[str] = []
    for canonical, words in COLOR_WORDS.items():
        for word in words:
            index = text.find(word)
            if index < 0:
                continue
            window = text[max(0, index - 6): index]
            if any(marker in window for marker in _NEGATION_MARKERS):
                excluded_colors.append(canonical)
            else:
                colors.append(canonical)
    if any(needle in text for needle in ["不要太鲜艳", "不鲜艳", "素色", "低调"]):
        result["explicit_requirements"].append("颜色不要太鲜艳")
    result["color_preferences"] = unique_list(colors)
    result["excluded_colors"] = unique_list(excluded_colors)

    # 品类
    categories: List[str] = []
    excluded_categories: List[str] = []
    for word in CATEGORY_WORDS:
        index = text.find(word)
        if index < 0:
            continue
        window = text[max(0, index - 6): index]
        if any(marker in window for marker in _NEGATION_MARKERS):
            excluded_categories.append(word)
        else:
            categories.append(word)
    result["preferred_categories"] = unique_list(categories)
    result["excluded_categories"] = unique_list(excluded_categories)

    # 版型
    if "宽松" in text:
        result["fit_preferences"].append("宽松")
    if "修身" in text or "显瘦" in text:
        result["fit_preferences"].append("修身")

    # 目的地
    for marker in ["去", "到"]:
        index = text.find(marker)
        if index >= 0:
            tail = text[index + 1: index + 8]
            for suffix in ["旅行", "旅游", "出差", "上班"]:
                if suffix in tail:
                    result["destination"] = tail.split(suffix)[0] or None
                    break
            if result["destination"]:
                break

    if result["fit_preferences"]:
        result["explicit_requirements"].extend(result["fit_preferences"])
    if not result["preferred_categories"]:
        result["missing_information"].append("希望推荐的服装品类")

    return result


CATEGORY_WORDS = [
    "连衣裙", "衬衫裙", "半身裙", "裙子", "牛仔裤", "西裤", "工装裤", "运动裤",
    "紧身裤", "打底裤", "长裤", "裤子", "短裤", "连体裤", "连裤袜", "袜子",
    "衬衫", "针织衫", "毛衣", "卫衣", "T恤", "短袖", "背心", "吊带", "马甲",
    "夹克", "大衣", "羽绒服", "棉服", "西装", "开衫", "外套", "上衣", "鞋",
]


def parse_requirements_auto(
    user_input: str,
    allow_offline: bool = True,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """优先调用 Qwen；失败或未配置 Key 时按需降级为规则解析。

    返回 (需求字典, 解析元信息)。
    """
    try:
        data = parse_requirements(user_input)
        return data, {"parser": "qwen", "model": get_text_model(), "fallback": False}
    except Exception as exc:
        if not allow_offline:
            raise
        data = parse_requirements_offline(user_input)
        return data, {
            "parser": "offline_rules",
            "model": None,
            "fallback": True,
            "reason": str(exc),
        }


def categories_from_text(text: str) -> List[str]:
    found = []
    for word in CATEGORY_WORDS:
        if word in text and category_aliases_of(word):
            found.append(word)
    return unique_list(found)