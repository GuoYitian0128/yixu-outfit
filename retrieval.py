
# -*- coding: utf-8 -*-
"""
智能服装检索系统 V3.4.2

核心方法：
1. TF-IDF 文本相似度
2. 多维动态加权评分
3. 中英文品类映射与分级匹配
4. 硬排除机制
5. 版型偏好识别与适度惩罚
6. 天气、面料、结构证据分层
7. 运动品类精细匹配
8. 结果解释与未知性能标注

输入：
    test_results/latest_result.json
    test_results/fashion_features.json

输出：
    test_results/retrieval_result_v3_4_2.json

依赖：
    pip install scikit-learn
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except ImportError as exc:
    raise SystemExit(
        "缺少 scikit-learn，请运行：pip install scikit-learn"
    ) from exc


# ============================================================
# 1. 默认路径
# ============================================================

DEFAULT_FEATURES = Path("test_results/fashion_features.json")
DEFAULT_REQUIREMENTS = Path("test_results/latest_result.json")
DEFAULT_OUTPUT = Path("test_results/retrieval_result_v3_4_2.json")


# ============================================================
# 2. 品类映射
# ============================================================

CATEGORY_ALIASES = {
    "上衣": ["上衣"],
    "运动上衣": ["上衣"],
    "运动t恤": ["上衣", "T恤"],
    "运动t恤衫": ["上衣", "T恤"],
    "t恤": ["上衣", "T恤"],
    "短袖上衣": ["上衣", "T恤"],
    "长袖上衣": ["上衣"],
    "运动长袖": ["上衣"],
    "打底衫": ["上衣"],
    "背心": ["背心", "运动背心"],
    "运动背心": ["背心", "运动背心"],
    "无袖上衣": ["背心", "运动背心"],
    "卫衣": ["卫衣"],
    "连帽卫衣": ["卫衣"],
    "夹克": ["夹克"],
    "运动夹克": ["夹克"],
    "外套": ["夹克", "开衫", "大衣"],
    "运动外套": ["夹克", "开衫"],
    "羽绒服": ["夹克"],
    "棉服": ["夹克"],
    "大衣": ["大衣"],
    "毛呢大衣": ["大衣"],
    "长裤": ["长裤"],
    "裤子": ["长裤", "牛仔裤", "紧身裤/打底裤"],
    "休闲裤": ["长裤"],
    "运动裤": ["长裤"],
    "运动长裤": ["长裤"],
    "跑步裤": ["长裤"],
    "阔腿裤": ["长裤"],
    "直筒裤": ["长裤", "牛仔裤"],
    "牛仔裤": ["牛仔裤"],
    "紧身裤": ["紧身裤/打底裤"],
    "打底裤": ["紧身裤/打底裤"],
    "瑜伽裤": ["紧身裤/打底裤"],
    "leggings": ["紧身裤/打底裤"],
    "压缩裤": ["紧身裤/打底裤"],
    "短裤": ["短裤"],
    "运动短裤": ["短裤"],
    "跑步短裤": ["短裤"],
    "衬衫": ["衬衫"],
    "开衫": ["开衫"],
    "毛衣": ["毛衣/针织衫"],
    "针织衫": ["毛衣/针织衫"],
    "连衣裙": ["连衣裙"],
    "半身裙": ["半身裙"],
    "裙子": ["半身裙", "连衣裙"],
    "马甲": ["马甲"],
}


CATEGORY_ENGLISH = {
    "上衣": [
        "top", "shirt", "tee", "t-shirt", "jersey",
        "sweatshirt", "blouse"
    ],
    "T恤": ["t-shirt", "tee", "t shirt"],
    "背心": ["vest", "tank top", "sleeveless top"],
    "运动背心": ["sports vest", "running vest", "tank top"],
    "卫衣": ["sweatshirt", "hoodie"],
    "夹克": ["jacket", "bomber", "shell jacket"],
    "大衣": ["coat", "overcoat"],
    "长裤": [
        "trousers", "pants", "joggers", "track pants",
        "sports trousers", "leggings"
    ],
    "牛仔裤": ["jeans", "denim"],
    "紧身裤/打底裤": ["leggings", "tights", "compression pants"],
    "短裤": ["shorts", "short trousers"],
    "衬衫": ["shirt", "button-down"],
    "开衫": ["cardigan"],
    "毛衣/针织衫": ["sweater", "knitwear", "jumper"],
    "连衣裙": ["dress"],
    "半身裙": ["skirt"],
    "马甲": ["bodywarmer", "waistcoat", "vest"],
}


CATEGORY_NEAR_MATCH = {
    "运动t恤": ["上衣", "T恤"],
    "运动上衣": ["上衣", "T恤", "背心", "运动背心"],
    "运动背心": ["背心", "运动背心"],
    "运动短裤": ["短裤"],
    "跑步短裤": ["短裤"],
    "运动长裤": ["长裤"],
    "运动裤": ["长裤"],
    "休闲裤": ["长裤"],
    "阔腿裤": ["长裤"],
    "直筒裤": ["长裤", "牛仔裤"],
    "运动外套": ["夹克"],
    "羽绒服": ["夹克"],
    "棉服": ["夹克"],
}


# ============================================================
# 3. 功能、场景和风格词典
# ============================================================

FEATURE_ALIASES = {
    "保暖": ["保暖功能", "保暖"],
    "保暖功能": ["保暖功能", "保暖"],
    "防风": ["防风"],
    "防水": ["防水"],
    "透气": ["透气", "通风"],
    "速干": ["速干"],
    "快速干燥": ["速干"],
    "弹性": ["弹性"],
    "舒适": ["舒适", "柔软"],
    "轻薄": ["轻薄"],
    "轻便": ["轻薄", "轻便"],
    "通风": ["通风", "透气"],
    "反光": ["反光细节"],
}


TERM_EXPANSIONS = {
    "寒冷天气": "cold weather winter warm thermal fleece brushed lining padded insulated",
    "冬季": "winter cold weather warm thermal fleece brushed lining padded",
    "炎热天气": "hot weather summer lightweight breathable short sleeve sleeveless",
    "夏季": "summer lightweight breathable cool clothing",
    "多风天气": "windy weather windproof wind resistant",
    "雨天": "rain waterproof water resistant",
    "运动出汗场景": "sports running workout activewear breathable quick drying fast drying moisture wicking",
    "旅游": "travel casual comfortable versatile everyday outfit",
    "通勤": "commuting smart casual comfortable everyday",
    "休闲": "casual relaxed everyday comfortable",
    "运动": "sports activewear running workout",
    "保暖": "warm thermal fleece brushed lining padded insulated",
    "防风": "windproof wind resistant",
    "防水": "waterproof water resistant",
    "透气": "breathable ventilating mesh",
    "速干": "quick drying fast drying moisture wicking",
    "舒适": "comfortable soft stretch flexible",
    "宽松": "loose relaxed fit roomy",
    "阔腿": "wide leg loose fit",
    "直筒": "straight leg regular fit",
    "修身": "fitted slim fit",
    "弹性": "stretch elasticated elastication",
    "轻便": "lightweight",
}


STYLE_TERMS = {
    "休闲": ["casual", "relaxed", "everyday", "comfortable"],
    "运动": ["sports", "running", "activewear", "workout"],
    "简约": ["simple", "plain", "minimal", "solid"],
    "正式": ["formal", "smart", "tailored"],
    "户外": ["outdoor", "functional", "windproof"],
}


OCCASION_TERMS = {
    "旅游": ["casual", "comfortable", "versatile", "everyday"],
    "运动": ["sports", "running", "workout", "activewear"],
    "跑步": ["running", "breathable", "quick drying"],
    "健身": ["workout", "training", "sports", "activewear"],
    "通勤": ["commuting", "smart", "casual", "everyday"],
    "日常": ["everyday", "casual", "comfortable"],
}


# ============================================================
# 4. 通用工具函数
# ============================================================

def load_json(path: Path) -> Any:
    if not path.exists():
        raise FileNotFoundError(
            f"找不到文件：{path.resolve()}"
        )

    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(data: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as f:
        json.dump(
            data,
            f,
            ensure_ascii=False,
            indent=2
        )


def as_list(value: Any) -> List[str]:
    if value is None:
        return []

    if isinstance(value, list):
        return [
            str(x).strip()
            for x in value
            if str(x).strip()
        ]

    if isinstance(value, str):
        return [value.strip()] if value.strip() else []

    return []


def normalize_text(value: Any) -> str:
    if value is None:
        return ""

    if isinstance(value, list):
        return " ".join(
            normalize_text(x) for x in value
        )

    if isinstance(value, dict):
        return " ".join(
            normalize_text(x) for x in value.values()
        )

    return str(value).lower()


def contains_any(text: str, terms: List[str]) -> bool:
    text = text.lower()
    return any(term.lower() in text for term in terms)


def unique_list(values: List[str]) -> List[str]:
    return list(dict.fromkeys(
        x for x in values if x
    ))


def has_phrase(text: str, phrase: str) -> bool:
    """
    英文词组匹配。
    将连字符、下划线等统一为空格，降低描述格式差异的影响。
    """
    text = re.sub(r"[-_/]+", " ", text.lower())
    phrase = re.sub(r"[-_/]+", " ", phrase.lower())

    text = re.sub(r"\s+", " ", text)
    phrase = re.sub(r"\s+", " ", phrase)

    pattern = r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])"

    return bool(re.search(pattern, text))


# ============================================================
# 5. 需求文本构建
# ============================================================

def get_requirement_text(req: Dict[str, Any]) -> str:
    fields = [
        "destination",
        "season",
        "travel_date",
        "occasion",
        "style_preferences",
        "functional_requirements",
        "preferred_categories",
        "explicit_requirements",
        "inferred_requirements",
    ]

    parts = []

    for key in fields:
        value = req.get(key)
        if value:
            parts.append(normalize_text(value))

    joined = " ".join(parts)

    expansions = []

    for zh, en in TERM_EXPANSIONS.items():
        if zh in joined:
            expansions.append(en)

    for item in as_list(req.get("occasion")):
        expansions.extend(
            OCCASION_TERMS.get(item, [])
        )

    for item in as_list(req.get("style_preferences")):
        expansions.extend(
            STYLE_TERMS.get(item, [])
        )

    for category in as_list(req.get("preferred_categories")):
        key = category.lower()

        for actual in CATEGORY_ALIASES.get(key, []):
            expansions.extend(
                CATEGORY_ENGLISH.get(actual, [])
            )

    return joined + " " + " ".join(expansions)


def item_search_text(item: Dict[str, Any]) -> str:
    fields = [
        item.get("description", ""),
        item.get("categories", []),
        item.get("structural_features", []),
        item.get("additional_attributes", []),
        item.get("composition_materials", []),
        item.get("fabric_types", []),
        item.get("explicit_features", []),
        item.get("potential_weather_suitability", {}),
    ]

    return normalize_text(fields)


# ============================================================
# 6. V3.4.2：运动品类精细匹配
# ============================================================

SPORTS_CATEGORY_RULES = {
    "运动t恤": {
        "exact": [
            "sports top",
            "sport top",
            "running top",
            "training top",
            "running t shirt",
            "running t-shirt",
            "sports t shirt",
            "sports t-shirt",
            "training t shirt",
            "training t-shirt",
            "sports tee",
            "running tee",
        ],
        "ordinary": [
            "t-shirt",
            "t shirt",
            "tee",
        ],
        "base_layer": [
            "base layer top",
            "base layer shirt",
            "thermal base layer",
        ],
    },

    "运动上衣": {
        "exact": [
            "sports top",
            "sport top",
            "running top",
            "training top",
            "workout top",
            "activewear top",
            "sports t-shirt",
            "running t-shirt",
        ],
        "ordinary": [
            "t-shirt",
            "t shirt",
            "tee",
            "shirt",
        ],
        "base_layer": [
            "base layer top",
            "base layer shirt",
            "thermal base layer",
        ],
    },

    "运动背心": {
        "exact": [
            "sports vest",
            "sport vest",
            "running vest",
            "training vest",
            "workout vest",
            "running tank",
            "sports tank",
            "training tank",
        ],
        "ordinary": [
            "vest",
            "tank top",
            "sleeveless top",
        ],
        "base_layer": [
            "base layer vest",
        ],
    },

     "运动长裤": {
        "exact": [
            "running trousers",
            "running pants",
            "sports trousers",
            "sports pants",
            "training pants",
            "training trousers",
            "track pants",
            "running joggers",
        ],
        "ordinary": [
            "trousers",
            "pants",
        ],
        "base_layer": [
            "base layer leggings",
            "thermal leggings",
        ],
    },

    "运动裤": {
        "exact": [
            "running trousers",
            "running pants",
            "sports trousers",
            "sports pants",
            "training pants",
            "training trousers",
            "track pants",
            "running joggers",
        ],
        "ordinary": [
            "trousers",
            "pants",
        ],
        "base_layer": [
            "base layer leggings",
            "thermal leggings",
        ],
    },

    "跑步裤": {
        "exact": [
            "running trousers",
            "running pants",
            "running joggers",
            "track pants",
        ],
        "ordinary": [
            "trousers",
            "pants",
        ],
        "base_layer": [],
    },

    "运动短裤": {
        "exact": [
            "running shorts",
            "sports shorts",
            "training shorts",
            "workout shorts",
            "athletic shorts",
        ],
        "ordinary": [
            "shorts",
            "short trousers",
        ],
        "base_layer": [],
    },

    "跑步短裤": {
        "exact": [
            "running shorts",
            "athletic running shorts",
        ],
        "ordinary": [
            "shorts",
        ],
        "base_layer": [],
    },

    "运动外套": {
        "exact": [
            "running jacket",
            "sports jacket",
            "training jacket",
            "workout jacket",
            "running shell",
        ],
        "ordinary": [
            "jacket",
            "shell jacket",
            "bomber jacket",
        ],
        "base_layer": [],
    },

    "运动夹克": {
        "exact": [
            "running jacket",
            "sports jacket",
            "training jacket",
            "workout jacket",
        ],
        "ordinary": [
            "jacket",
        ],
        "base_layer": [],
    },
}


SPORTS_FUNCTION_TERMS = [
    "quick drying",
    "quick-drying",
    "fast drying",
    "fast-drying",
    "moisture wicking",
    "moisture-wicking",
    "breathable",
    "ventilating mesh",
    "sports fabric",
    "performance fabric",
    "technical fabric",
    "running",
    "workout",
    "training",
    "activewear",
]


def get_sports_evidence_text(item: Dict[str, Any]) -> str:
    return normalize_text([
        item.get("description", ""),
        item.get("structural_features", []),
        item.get("additional_attributes", []),
        item.get("fabric_types", []),
        item.get("explicit_features", []),
    ])


def has_sports_function(item: Dict[str, Any]) -> bool:
    text = get_sports_evidence_text(item)
    return contains_any(text, SPORTS_FUNCTION_TERMS)


def get_special_sports_category_match(
    item: Dict[str, Any],
    requested: str
) -> Optional[Dict[str, Any]]:
    """
    对运动类需求使用专门规则，避免普通服装被误判为运动服。

    exact：明确运动品类描述
    strong：普通品类描述 + 明确运动功能
    related：普通品类或功能型基础层
    weak：只有宽泛上衣描述
    """

    key = requested.lower().strip()

    rule = SPORTS_CATEGORY_RULES.get(key)

    if not rule:
        return None

    text = get_sports_evidence_text(item)

    actual_categories = set(
        as_list(item.get("categories"))
    )

    # 1. 明确运动品类词组：精确匹配
    exact_hits = [
        phrase for phrase in rule["exact"]
        if has_phrase(text, phrase)
    ]

    if exact_hits:
        return {
            "requested_category": requested,
            "score": 100.0,
            "match_level": "exact",
            "evidence": exact_hits,
        }
    # 1.5 joggers 专项判断
    # joggers 只说明裤型，不能单独证明其属于运动服装。
    # 只有同时存在明确运动用途或运动功能证据，
    # 才将其提升为 strong 匹配。

    if (
        key in {"运动长裤", "运动裤", "跑步裤"}
        and has_phrase(text, "joggers")
    ):
        if has_sports_function(item):
            return {
                "requested_category": requested,
                "score": 80.0,
                "match_level": "strong",
                "evidence": [
                    "joggers 裤型",
                    "同时存在明确运动用途或运动功能证据",
                ],
            }

        return {
            "requested_category": requested,
            "score": 55.0,
            "match_level": "related",
            "evidence": [
                "识别到 joggers 裤型",
                "缺少明确运动用途或运动功能证据",
            ],
        }

    # 2. 功能型基础层：不直接视为运动T恤或运动上衣
    base_hits = [
        phrase for phrase in rule["base_layer"]
        if has_phrase(text, phrase)
    ]

    if base_hits:
        if has_sports_function(item):
            score = 72.0
            level = "strong"
        else:
            score = 65.0
            level = "related"

        return {
            "requested_category": requested,
            "score": score,
            "match_level": level,
            "evidence": base_hits,
        }

    # 3. 普通服装品类词
    ordinary_hits = [
        phrase for phrase in rule["ordinary"]
        if has_phrase(text, phrase)
    ]

    if ordinary_hits:
        if has_sports_function(item):
            score = 80.0
            level = "strong"
        else:
            score = 55.0
            level = "related"

        return {
            "requested_category": requested,
            "score": score,
            "match_level": level,
            "evidence": ordinary_hits,
        }

    # 4. 只有泛化 top / fitted top 等描述
    # 不再仅凭 top 这个词判定为运动上衣
    if (
        key in {"运动t恤", "运动上衣"}
        and "上衣" in actual_categories
    ):
        if has_sports_function(item):
            score = 65.0
            level = "related"
        else:
            score = 30.0
            level = "weak"

        return {
            "requested_category": requested,
            "score": score,
            "match_level": level,
            "evidence": ["仅识别到泛化上衣品类"],
        }

    # 5. 普通实际品类可以作为弱相关候选
    ordinary_category_map = {
        "运动背心": {"背心", "运动背心"},
        "运动长裤": {"长裤"},
        "运动裤": {"长裤"},
        "跑步裤": {"长裤"},
        "运动短裤": {"短裤"},
        "跑步短裤": {"短裤"},
        "运动外套": {"夹克"},
        "运动夹克": {"夹克"},
    }

    if actual_categories.intersection(
        ordinary_category_map.get(key, set())
    ):
        return {
            "requested_category": requested,
            "score": 45.0,
            "match_level": "related",
            "evidence": ["实际品类相关，但缺少明确运动描述"],
        }

    return {
        "requested_category": requested,
        "score": 0.0,
        "match_level": "none",
        "evidence": [],
    }


# ============================================================
# 7. 常规品类匹配
# ============================================================

def get_category_match(
    item: Dict[str, Any],
    preferred: List[str]
) -> Dict[str, Any]:

    if not preferred:
        return {
            "best_match": None,
            "match_level": "none",
            "matches": []
        }

    actual_categories = as_list(
        item.get("categories")
    )

    description = normalize_text(
        item.get("description", "")
    )

    matches = []

    for requested in preferred:
        key = requested.strip().lower()

        # V3.4.2：运动品类优先进入专门匹配逻辑
        sports_result = get_special_sports_category_match(
            item,
            requested
        )

        if sports_result is not None:
            if sports_result["score"] > 0:
                matches.append({
                    "requested_category": requested,
                    "score": sports_result["score"],
                    "match_level": sports_result["match_level"],
                    "evidence": sports_result.get("evidence", []),
                })
            continue

        aliases = CATEGORY_ALIASES.get(
            key,
            CATEGORY_ALIASES.get(requested.strip(), [])
        )

        # 1. 完全品类匹配
        exact_hits = [
            x for x in aliases
            if x in actual_categories
        ]

        if exact_hits:
            score = 100.0
            level = "exact"

        else:
            # 2. 近似品类匹配
            near_targets = CATEGORY_NEAR_MATCH.get(
                key, []
            )

            near_hits = [
                x for x in near_targets
                if x in actual_categories
            ]

            if near_hits:
                score = 82.0
                level = "near"

            else:
                # 3. 英文描述辅助匹配
                english_terms = []

                for alias in aliases:
                    english_terms.extend(
                        CATEGORY_ENGLISH.get(alias, [])
                    )

                english_hits = [
                    term for term in english_terms
                    if term.lower() in description
                ]

                if english_hits:
                    score = 72.0
                    level = "description"

                else:
                    score = 0.0
                    level = "none"

        if score > 0:
            matches.append({
                "requested_category": requested,
                "score": score,
                "match_level": level,
                "evidence": [],
            })

    matches.sort(
        key=lambda x: x["score"],
        reverse=True
    )

    if not matches:
        return {
            "best_match": None,
            "match_level": "none",
            "matches": []
        }

    best = matches[0]

    return {
        "best_match": best["requested_category"],
        "match_level": best["match_level"],
        "matches": matches
    }


def score_category(
    item: Dict[str, Any],
    preferred: List[str]
) -> Tuple[float, List[str], Dict[str, Any]]:

    result = get_category_match(item, preferred)

    if not result["matches"]:
        return 0.0, [], result

    best_score = result["matches"][0]["score"]

    reasons = []

    for match in result["matches"]:
        evidence_text = ""

        if match.get("evidence"):
            evidence_text = (
                "；证据：" + ", ".join(match["evidence"])
            )

        reasons.append(
            f"品类{match['match_level']}匹配："
            f"{match['requested_category']}（{match['score']:.0f}分）"
            f"{evidence_text}"
        )

    return best_score, reasons, result


# ============================================================
# 8. 排除品类冲突处理
# ============================================================

def resolve_category_conflicts(
    preferred: List[str],
    excluded: List[str]
) -> Tuple[List[str], List[str]]:

    preferred_clean = []
    conflicts = []

    tight_terms = {
        "紧身裤", "打底裤", "瑜伽裤",
        "leggings", "压缩裤"
    }

    excluded_lower = {
        x.lower().strip() for x in excluded
    }

    explicitly_excludes_tight = bool(
        excluded_lower.intersection(
            {x.lower() for x in tight_terms}
        )
    )

    for category in preferred:
        key = category.lower().strip()

        is_tight_preference = (
            key in {x.lower() for x in tight_terms}
            or "leggings" in key
            or "压缩裤" in key
        )

        if explicitly_excludes_tight and is_tight_preference:
            conflicts.append(
                f"需求冲突：偏好品类“{category}”与排除条件中的紧身/压缩裤冲突，"
                "本次检索优先遵循明确排除条件。"
            )
            continue

        preferred_clean.append(category)

    return unique_list(preferred_clean), conflicts


# ============================================================
# 9. 硬排除判断
# ============================================================

def is_tight_bottom(item: Dict[str, Any]) -> bool:
    cats = set(as_list(item.get("categories")))
    return "紧身裤/打底裤" in cats


def is_short_bottom(item: Dict[str, Any]) -> bool:
    cats = set(as_list(item.get("categories")))
    return "短裤" in cats


def is_excluded(
    item: Dict[str, Any],
    excluded_names: List[str]
) -> Tuple[bool, List[str]]:

    cats = set(as_list(item.get("categories")))

    description = normalize_text(
        item.get("description", "")
    )

    reasons = []

    for name in excluded_names:
        n = name.strip()
        lower = n.lower()

        if lower in {
            "紧身裤", "打底裤", "瑜伽裤",
            "leggings", "压缩裤"
        }:
            if is_tight_bottom(item):
                reasons.append(
                    f"命中排除品类：{n}"
                )
            continue

        if lower == "牛仔紧身裤":
            if (
                "牛仔裤" in cats
                and contains_any(
                    description,
                    ["skinny", "slim fit", "tight fit"]
                )
            ):
                reasons.append(
                    "命中排除品类：牛仔紧身裤"
                )
            continue

        aliases = CATEGORY_ALIASES.get(
            lower,
            CATEGORY_ALIASES.get(n, [])
        )

        if aliases and cats.intersection(aliases):
            reasons.append(
                f"命中排除品类：{n}"
            )
            continue

        if n and n.lower() in description:
            reasons.append(
                f"描述命中排除词：{n}"
            )

    return bool(reasons), reasons


# ============================================================
# 10. 功能评分
# ============================================================

def score_features(
    item: Dict[str, Any],
    requested: List[str]
) -> Tuple[float, List[str]]:

    if not requested:
        return 0.0, []

    explicit = set(
        as_list(item.get("explicit_features"))
    )

    structure = set(
        as_list(item.get("structural_features"))
    )

    fabric = set(
        as_list(item.get("fabric_types"))
    )

    additional = set(
        as_list(item.get("additional_attributes"))
    )

    description = normalize_text(
        item.get("description", "")
    )

    matched = []
    scores = []

    english_map = {
        "透气": ["breathable", "ventilating"],
        "通风": ["ventilating", "mesh"],
        "速干": [
            "quick drying", "quick-drying",
            "fast drying", "fast-drying",
            "moisture wicking"
        ],
        "弹性": ["stretch", "elastic"],
        "保暖": ["thermal", "fleece", "warm"],
        "防风": ["windproof", "wind resistant"],
        "防水": ["waterproof", "water resistant"],
        "轻薄": ["lightweight", "light"],
        "轻便": ["lightweight", "light"],
        "舒适": ["comfortable", "soft"],
    }

    for need in requested:
        aliases = FEATURE_ALIASES.get(
            need, [need]
        )

        hit = any(
            alias in explicit
            or alias in structure
            or alias in fabric
            or alias in additional
            for alias in aliases
        )

        if not hit:
            hit = contains_any(
                description,
                english_map.get(need, [])
            )

        if hit:
            scores.append(1.0)
            matched.append(
                f"明确特征匹配：{need}"
            )
        else:
            scores.append(0.0)

    score = (
        sum(scores) / len(scores) * 100.0
        if scores else 0.0
    )

    return score, matched


# ============================================================
# 11. 版型识别与惩罚
# ============================================================

def analyze_fit(
    item: Dict[str, Any],
    requirements: Dict[str, Any]
) -> Tuple[float, List[str], List[str]]:

    description = normalize_text(
        item.get("description", "")
    )

    categories = set(
        as_list(item.get("categories"))
    )

    is_bottom = bool(
        categories.intersection({
            "长裤", "短裤", "牛仔裤",
            "紧身裤/打底裤"
        })
    )

    notes = []
    conflicts = []
    penalty = 0.0

    fit_types = [
        ("loose fit", "宽松版型"),
        ("relaxed fit", "宽松版型"),
        ("regular fit", "常规版型"),
        ("straight fit", "直筒版型"),
        ("wide leg", "阔腿结构"),
        ("slim fit", "修身版型"),
        ("fitted", "贴身版型"),
        ("tight fit", "偏紧身版型"),
        ("skinny fit", "紧身版型"),
    ]

    for english, chinese in fit_types:
        if has_phrase(description, english):
            notes.append(
                f"描述标注为 {english}（{chinese}）。"
            )

    all_requirements = normalize_text([
        requirements.get("functional_requirements", []),
        requirements.get("explicit_requirements", []),
        requirements.get("inferred_requirements", []),
        requirements.get("preferred_categories", []),
    ])

    wants_loose_bottom = (
        is_bottom
        and any(
            term in all_requirements
            for term in [
                "不喜欢太紧身",
                "不要太紧身",
                "不紧身",
                "宽松",
                "loose"
            ]
        )
    )

    if wants_loose_bottom:
        if contains_any(
            description,
            ["tight fit", "skinny fit", "compression"]
        ) or "紧身裤/打底裤" in categories:
            penalty += 12.0
            conflicts.append(
                "裤装版型与用户不喜欢紧身裤的要求存在冲突。"
            )

        elif contains_any(
            description,
            ["slim fit", "fitted"]
        ):
            penalty += 6.0
            conflicts.append(
                "裤装偏修身，可能不完全符合用户希望宽松的要求。"
            )

        elif contains_any(
            description,
            [
                "regular fit", "straight fit",
                "loose fit", "relaxed fit", "wide leg"
            ]
        ):
            notes.append(
                "裤装版型与不偏好紧身裤的要求基本兼容。"
            )

    if is_short_bottom(item) and contains_any(
        description,
        [
            "lined with short tights",
            "built-in tights",
            "inner tights",
            "integrated tights"
        ]
    ):
        penalty += 3.0
        notes.append(
            "该短裤带有紧身内衬，主体仍属于短裤；建议留意内衬贴身感。"
        )
        conflicts.append(
            "短裤包含贴身内衬，可能与不喜欢紧身穿着的偏好略有冲突。"
        )

    return penalty, unique_list(notes), unique_list(conflicts)


# ============================================================
# 12. 面料厚重程度与季节冲突
# ============================================================

def analyze_fabric_conflict(
    item: Dict[str, Any],
    requirements: Dict[str, Any]
) -> Tuple[float, List[str], List[str]]:

    description = normalize_text(
        item.get("description", "")
    )

    fabrics = normalize_text(
        item.get("fabric_types", [])
    )

    structure = normalize_text(
        item.get("structural_features", [])
    )

    all_text = normalize_text([
        requirements.get("season"),
        requirements.get("destination"),
        requirements.get("functional_requirements", []),
        requirements.get("explicit_requirements", []),
    ])

    wants_lightweight = any(
        term in all_text
        for term in [
            "轻薄", "轻便", "不闷热",
            "凉爽", "透气", "炎热", "夏季",
            "lightweight", "summer"
        ]
    )

    wants_warm = any(
        term in all_text
        for term in [
            "保暖", "寒冷", "冬季",
            "warm", "thermal", "winter"
        ]
    )

    notes = []
    conflicts = []
    penalty = 0.0

    heavy_terms = [
        "sturdy cotton-blend jersey",
        "sweatshirt fabric",
        "brushed thermal inside",
        "fleece lining",
        "thick fabric",
        "heavyweight",
        "padded",
        "insulated",
        "wool blend",
    ]

    all_fabric_text = description + " " + fabrics + " " + structure

    has_heavy_evidence = contains_any(
        all_fabric_text,
        heavy_terms
    )

    has_thermal_lining = contains_any(
        description + " " + fabrics,
        [
            "brushed thermal inside",
            "fleece lining",
            "thermal lining"
        ]
    )

    has_light_evidence = contains_any(
        description + " " + fabrics,
        [
            "lightweight",
            "light fabric",
            "thin fabric",
            "breathable mesh"
        ]
    )

    if wants_lightweight and has_heavy_evidence:
        penalty += 8.0
        notes.append(
            "面料或结构存在偏厚实线索。"
        )
        conflicts.append(
            "面料厚实程度可能与轻薄、凉爽或不闷热需求存在冲突。"
        )

    if wants_lightweight and has_thermal_lining:
        penalty += 5.0
        notes.append(
            "商品描述包含刷毛或保暖内里。"
        )
        conflicts.append(
            "保暖内里可能不适合炎热天气或高强度运动。"
        )

    if wants_warm and has_heavy_evidence:
        notes.append(
            "面料或结构存在一定保暖线索。"
        )

    if wants_lightweight and has_light_evidence:
        notes.append(
            "描述包含轻薄面料或开放式通风结构线索。"
        )

    return penalty, unique_list(notes), unique_list(conflicts)


# ============================================================
# 13. 天气与运动适配评分
# ============================================================

def score_weather(
    item: Dict[str, Any],
    req: Dict[str, Any]
) -> Tuple[float, List[str], Dict[str, Any]]:

    all_text = normalize_text([
        req.get("explicit_requirements", []),
        req.get("functional_requirements", []),
        req.get("inferred_requirements", []),
        req.get("destination", ""),
        req.get("season", ""),
        req.get("occasion", []),
    ])

    needs = []

    if any(x in all_text for x in [
        "寒冷", "冬季", "冷", "哈尔滨"
    ]):
        needs.append("寒冷天气")

    if any(x in all_text for x in [
        "多风", "大风", "防风"
    ]):
        needs.append("多风天气")

    if any(x in all_text for x in [
        "炎热", "夏季", "高温", "轻薄", "不闷热"
    ]):
        needs.append("炎热天气")

    if any(x in all_text for x in [
        "运动", "跑步", "健身", "出汗"
    ]):
        needs.append("运动出汗场景")

    if not needs:
        return 0.0, [], {}

    suitability = (
        item.get("potential_weather_suitability") or {}
    )

    explicit = set(
        as_list(item.get("explicit_features"))
    )

    structure = set(
        as_list(item.get("structural_features"))
    )

    fabrics = set(
        as_list(item.get("fabric_types"))
    )

    description = normalize_text(
        item.get("description", "")
    )

    evidence_text = (
        description + " "
        + normalize_text(structure) + " "
        + normalize_text(fabrics)
    )

    scores = []
    reasons = []
    evidence_detail = {}

    for need in unique_list(needs):

        score = 0.0
        evidence_label = "无明确线索"

        if need == "寒冷天气":

            if (
                "保暖功能" in explicit
                or contains_any(
                    evidence_text,
                    [
                        "thermal", "fleece",
                        "brushed lining", "padded",
                        "insulated", "wool"
                    ]
                )
                or "填充结构" in structure
            ):
                score = 85.0
                evidence_label = "存在保暖材料或结构线索"

            elif need in suitability:
                score = 45.0
                evidence_label = "仅有潜在天气适配线索"

        elif need == "多风天气":

            if (
                "防风" in explicit
                or contains_any(
                    evidence_text,
                    ["windproof", "wind resistant"]
                )
            ):
                score = 100.0
                evidence_label = "存在明确防风线索"

            elif need in suitability:
                score = 40.0
                evidence_label = "仅有潜在天气适配线索"

        elif need == "炎热天气":

            if (
                "透气" in explicit
                or "通风" in explicit
                or contains_any(
                    evidence_text,
                    [
                        "breathable",
                        "ventilating",
                        "quick drying",
                        "mesh"
                    ]
                )
            ):
                score = 85.0
                evidence_label = "存在透气或通风结构线索"

            elif contains_any(
                evidence_text,
                ["short sleeve", "sleeveless"]
            ):
                score = 35.0
                evidence_label = "仅有短袖或无袖开放式结构线索"

            elif need in suitability:
                score = 35.0
                evidence_label = "仅有潜在天气适配线索"

        elif need == "运动出汗场景":

            if (
                "速干" in explicit
                or "透气" in explicit
                or "通风" in explicit
                or contains_any(
                    evidence_text,
                    [
                        "quick drying",
                        "quick-drying",
                        "fast drying",
                        "fast-drying",
                        "breathable",
                        "moisture wicking",
                        "ventilating"
                    ]
                )
            ):
                score = 100.0
                evidence_label = "存在运动排汗或透气相关线索"

            elif contains_any(
                evidence_text,
                ["mesh", "stretch", "elastic"]
            ):
                score = 45.0
                evidence_label = "存在通风或弹性结构线索"

        if need in {"炎热天气", "运动出汗场景"}:
            if contains_any(
                evidence_text,
                [
                    "brushed thermal inside",
                    "fleece lining",
                    "thermal lining",
                    "heavyweight",
                    "padded",
                    "insulated"
                ]
            ):
                score = max(0.0, score - 35.0)
                evidence_label += "；存在厚重或保暖内里冲突"

        scores.append(score)

        evidence_detail[need] = {
            "score": round(score, 2),
            "evidence": evidence_label
        }

        if score > 0:
            reasons.append(
                f"{need}适配线索：{evidence_label}"
            )

    final_score = (
        sum(scores) / len(scores)
        if scores else 0.0
    )

    return final_score, unique_list(reasons), evidence_detail


# ============================================================
# 14. V3.4.2：判断天气维度是否真正启用
# ============================================================

def is_weather_dimension_active(
    req: Dict[str, Any]
) -> bool:
    """
    天气维度只在存在季节、目的地或明确天气需求时启用。

    单纯的运动、透气、速干、弹性等需求，
    不会自动让天气维度参与总分。
    """

    if req.get("season") or req.get("destination"):
        return True

    weather_terms = [
        "寒冷", "天气冷", "很冷", "低温",
        "炎热", "天气热", "高温",
        "冬季", "夏季", "春季", "秋季",
        "防风", "多风", "大风",
        "防水", "雨天", "下雨",
        "轻薄", "不闷热",
        "cold weather", "hot weather",
        "winter", "summer", "windproof",
        "waterproof", "rainy",
    ]

    requirement_text = normalize_text([
        req.get("functional_requirements", []),
        req.get("explicit_requirements", []),
        req.get("inferred_requirements", []),
    ])

    return contains_any(
        requirement_text,
        weather_terms
    )


# ============================================================
# 15. 场景与风格评分
# ============================================================

def score_occasion(
    item: Dict[str, Any],
    occasions: List[str]
) -> Tuple[float, List[str]]:

    if not occasions:
        return 0.0, []

    text = item_search_text(item)
    sports_text = get_sports_evidence_text(item)

    scores = []
    reasons = []

    for occasion in occasions:

        if occasion in {"运动", "跑步", "健身"}:
            # 明确运动服装：高分
            explicit_sports_phrases = [
                "sports top", "running top", "training top",
                "sports t-shirt", "running t-shirt",
                "sports vest", "running vest",
                "training vest", "running trousers",
                "running pants", "sports trousers",
                "sports pants", "training pants",
                "running shorts", "sports shorts",
                "training shorts", "running jacket",
                "sports jacket", "training jacket",
                "activewear", "workout",
            ]

            explicit_hits = [
                term for term in explicit_sports_phrases
                if has_phrase(sports_text, term)
            ]

            if explicit_hits:
                scores.append(100.0)
                reasons.append(
                    f"明确运动服装描述与{occasion}场景高度匹配"
                )
                continue

            # 功能型基础层：中等匹配
            base_layer_hits = [
                "base layer",
                "thermal base layer",
                "base layer top",
                "base layer shirt",
            ]

            if contains_any(sports_text, base_layer_hits):
                if has_sports_function(item):
                    scores.append(72.0)
                    reasons.append(
                        f"功能型基础层与{occasion}场景具有一定适配性"
                    )
                else:
                    scores.append(60.0)
                    reasons.append(
                        f"基础层服装可用于分层穿着，但缺少明确运动功能证据"
                    )
                continue

            # 普通服装：不能只因为 stretch 就获得高分
            ordinary_sports_features = [
                "quick drying",
                "quick-drying",
                "moisture wicking",
                "breathable",
                "sports fabric",
                "performance fabric",
            ]

            if contains_any(sports_text, ordinary_sports_features):
                scores.append(65.0)
                reasons.append(
                    f"具备部分运动功能线索，但未识别到明确运动服装品类"
                )
            elif contains_any(sports_text, ["stretch", "elastic"]):
                scores.append(30.0)
                reasons.append(
                    f"仅有弹性或柔软线索，不能据此认定为专业运动服装"
                )
            else:
                scores.append(15.0)

            continue

        terms = OCCASION_TERMS.get(
            occasion,
            [occasion]
        )

        hits = [
            term for term in terms
            if term.lower() in text
        ]

        if hits:
            scores.append(
                min(100.0, 50.0 + len(hits) * 15.0)
            )
            reasons.append(
                f"场景兼容线索：{occasion}"
            )
        else:
            if occasion in {"旅游", "日常"}:
                if contains_any(
                    text,
                    [
                        "casual", "comfortable",
                        "relaxed", "everyday"
                    ]
                ):
                    scores.append(65.0)
                    reasons.append(
                        f"日常穿着属性与{occasion}场景兼容"
                    )
                else:
                    scores.append(25.0)
            else:
                scores.append(0.0)

    return (
        sum(scores) / len(scores),
        unique_list(reasons)
    )


def score_style(
    item: Dict[str, Any],
    styles: List[str]
) -> Tuple[float, List[str]]:

    if not styles:
        return 0.0, []

    text = item_search_text(item)

    scores = []
    reasons = []

    for style in styles:
        terms = STYLE_TERMS.get(
            style,
            [style]
        )

        hits = [
            term for term in terms
            if term.lower() in text
        ]

        if hits:
            scores.append(
                min(100.0, 50.0 + len(hits) * 15.0)
            )
            reasons.append(
                f"风格兼容线索：{style}"
            )
        else:
            scores.append(0.0)

    return (
        sum(scores) / len(scores),
        unique_list(reasons)
    )


# ============================================================
# 16. 动态权重
# ============================================================

def build_weights(
    req: Dict[str, Any]
) -> Dict[str, float]:

    candidates = {
        "text_similarity": 0.20,
        "weather": 0.25,
        "category": 0.20,
        "function": 0.15,
        "occasion": 0.10,
        "style": 0.10,
    }

    active = {
        "text_similarity": True,
        "weather": is_weather_dimension_active(req),
        "category": bool(
            as_list(req.get("preferred_categories"))
        ),
        "function": bool(
            as_list(req.get("functional_requirements"))
        ),
        "occasion": bool(
            as_list(req.get("occasion"))
        ),
        "style": bool(
            as_list(req.get("style_preferences"))
        ),
    }

    total = sum(
        value
        for key, value in candidates.items()
        if active[key]
    )

    return {
        key: (
            value / total
            if active[key] and total
            else 0.0
        )
        for key, value in candidates.items()
    }


# ============================================================
# 17. 证据提取
# ============================================================

def explain_item(
    item: Dict[str, Any],
    matched_reasons: List[str],
    fit_notes: List[str],
    compatibility_notes: List[str],
    category_match: Dict[str, Any],
    weather_evidence: Dict[str, Any],
    weather_status: str,
) -> Dict[str, Any]:

    evidence = {}

    for key in (
        "category_evidence",
        "structure_evidence",
        "additional_attribute_evidence",
        "composition_evidence",
        "fabric_type_evidence",
        "feature_evidence",
    ):
        if item.get(key):
            evidence[key] = item[key]

    return {
        "matched_reasons": unique_list(matched_reasons),
        "evidence": evidence,

        "unknown_or_unverified": as_list(
            item.get("unknown_or_unverified")
        ),

        "category_match": category_match,

        "weather_evidence": weather_evidence,

        "weather_status": weather_status,

        "fit_notes": unique_list(fit_notes),

        "compatibility_notes": unique_list(
            compatibility_notes
        ),

        "note": (
            "未知/未验证性能不代表产品不具备该性能；"
            "本算法不据此扣分。品类近似匹配仅代表候选相关程度，"
            "不代表产品具有该品类的全部属性。"
        ),
    }


# ============================================================
# 18. 主推荐函数
# ============================================================

def recommend(
    requirements: Dict[str, Any],
    feature_data: Dict[str, Any],
    top_k: int = 10,
) -> Dict[str, Any]:

    items = feature_data.get("items", [])

    if not isinstance(items, list) or not items:
        raise ValueError(
            "特征库中没有有效的 items 列表。"
        )

    preferred_original = as_list(
        requirements.get("preferred_categories")
    )

    excluded = as_list(
        requirements.get("excluded_categories")
    )

    preferred, category_conflicts = (
        resolve_category_conflicts(
            preferred_original,
            excluded
        )
    )

    functions = as_list(
        requirements.get("functional_requirements")
    )

    occasions = as_list(
        requirements.get("occasion")
    )

    styles = as_list(
        requirements.get("style_preferences")
    )

    query = get_requirement_text(requirements)

    corpus = [
        item_search_text(item)
        for item in items
    ]

    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        stop_words="english",
        sublinear_tf=True,
        max_features=20000,
        token_pattern=r"(?u)\b\w+\b"
    )

    matrix = vectorizer.fit_transform(
        corpus + [query]
    )

    text_scores = (
        cosine_similarity(
            matrix[-1],
            matrix[:-1]
        ).flatten() * 100.0
    )

    weights = build_weights(requirements)

    weather_status = (
        "active"
        if weights["weather"] > 0
        else "not_applicable"
    )

    ranked = []
    excluded_records = []

    for idx, item in enumerate(items):

        rejected, reject_reasons = is_excluded(
            item,
            excluded
        )

        if rejected:
            excluded_records.append({
                "id": item.get("id"),
                "categories": as_list(
                    item.get("categories")
                ),
                "reasons": reject_reasons,
            })
            continue

        # 各维度评分
        text_score = float(text_scores[idx])

        weather_score, weather_reasons, weather_detail = (
            score_weather(item, requirements)
        )

        category_score, category_reasons, category_match = (
            score_category(item, preferred)
        )

        function_score, function_reasons = (
            score_features(item, functions)
        )

        occasion_score, occasion_reasons = (
            score_occasion(item, occasions)
        )

        style_score, style_reasons = (
            score_style(item, styles)
        )

        # 版型惩罚
        fit_penalty, fit_notes, fit_conflicts = (
            analyze_fit(item, requirements)
        )

        # 面料/季节冲突惩罚
        fabric_penalty, fabric_notes, fabric_conflicts = (
            analyze_fabric_conflict(
                item,
                requirements
            )
        )

        total_penalty = (
            fit_penalty + fabric_penalty
        )

        components = {
            "text_similarity": text_score,
            "weather": weather_score,
            "category": category_score,
            "function": function_score,
            "occasion": occasion_score,
            "style": style_score,
        }

        # 权重为0的维度不会参与总分
        raw_total = sum(
            components[key] * weights[key]
            for key in components
        )

        final_total = max(
            0.0,
            raw_total - total_penalty
        )

        reasons = []

        reasons.extend(category_reasons)
        reasons.extend(function_reasons)
        reasons.extend(weather_reasons)
        reasons.extend(occasion_reasons)
        reasons.extend(style_reasons)

        if text_score >= 3:
            reasons.append(
                "英文服装描述与需求具有文本相关性"
            )

        compatibility_notes = (
            fit_conflicts + fabric_conflicts
        )

        for note in compatibility_notes:
            reasons.append(
                "适配提醒：" + note
            )

        if not reasons:
            reasons.append(
                "主要依据文本相似度排序，结构化匹配证据较少"
            )

        fit_notes = unique_list(
            fit_notes + fabric_notes
        )

        recommendation = explain_item(
            item=item,
            matched_reasons=reasons,
            fit_notes=fit_notes,
            compatibility_notes=compatibility_notes,
            category_match=category_match,
            weather_evidence=weather_detail,
            weather_status=weather_status,
        )

        # V3.4.2：
        # 天气权重为0时，保留字段但不显示一个容易误解的评分。
        breakdown = {
            "text_similarity": round(text_score, 2),
            "weather": (
                round(weather_score, 2)
                if weights["weather"] > 0
                else None
            ),
            "category": round(category_score, 2),
            "function": round(function_score, 2),
            "occasion": round(occasion_score, 2),
            "style": round(style_score, 2),
            "weather_status": weather_status,
        }

        ranked.append({
            "id": item.get("id"),
            "description": item.get("description", ""),
            "image_path": item.get("image_path"),
            "image_exists": bool(
                item.get("image_exists", False)
            ),

            "categories": as_list(
                item.get("categories")
            ),

            "score": round(final_total, 2),

            "score_before_penalty": round(
                raw_total, 2
            ),

            "fit_penalty": round(
                fit_penalty, 2
            ),

            "fabric_penalty": round(
                fabric_penalty, 2
            ),

            "score_breakdown": breakdown,

            "weights": {
                key: round(value, 4)
                for key, value in weights.items()
            },

            "weather_status": weather_status,

            "recommendation": recommendation,
        })

    ranked.sort(
        key=lambda x: (
            -x["score"],
            x["id"] or ""
        )
    )

    recommendations = ranked[
        :max(1, int(top_k))
    ]

    return {
        "algorithm_version": "V3.4.2",

        "algorithm": (
    "TF-IDF + 多维动态加权评分 + "
    "运动品类精细匹配 + 品类分级匹配 + "
    "裤型与运动属性区分 + "
    "版型与面料冲突分析"
),

        "database_version": feature_data.get(
            "algorithm_version"
        ),

        "database_total_items": len(items),

        "requirements_summary": {
            "destination": requirements.get("destination"),
            "season": requirements.get("season"),
            "occasion": occasions,
            "style_preferences": styles,
            "functional_requirements": functions,
            "preferred_categories": preferred,
            "original_preferred_categories": preferred_original,
            "excluded_categories": excluded,
        },

        "category_conflicts": category_conflicts,

        "scoring_weights": {
            key: round(value, 4)
            for key, value in weights.items()
        },

        "weather_status": weather_status,

        "weather_scoring_note": (
            "天气维度参与总分计算。"
            if weather_status == "active"
            else "当前需求未启用天气维度，天气权重为0，不参与最终总分；"
                 "运动出汗相关线索仍可保留在 weather_evidence 中作为解释信息。"
        ),

        "excluded_count": len(excluded_records),

        "excluded_items": excluded_records,

        "recommendation_count": len(recommendations),

        "recommendations": recommendations,

        "limitations": [
            "数据库仅包含现有服装；未收录的品类不会被虚构或补充。",
            "TF-IDF 衡量文本相关性，不等同于面料性能测试。",
            "品类近似匹配只表示候选相关程度，不代表服装具有该品类的全部属性。",
            "运动品类精确匹配需要明确的运动服装描述；普通服装不会仅因弹性或柔软自动被认定为专业运动服。",
            "天气适配分数依据特征库和描述线索分层估计，不是实验性能等级。",
            "天气权重为0时，天气评分不参与最终总分。",
            "未知/未验证性能不作负向判断。",
            "版型和面料惩罚是基于文本描述的适配判断，不等同于实际穿着测试。",
            "短裤内置紧身内衬不会被当作紧身裤硬排除，但会给出提示。",
            "图片路径是否存在以 image_exists 字段为准。",
        ],
    }


# ============================================================
# 19. 文件调用接口
# ============================================================

def recommend_from_files(
    requirements_path: Path = DEFAULT_REQUIREMENTS,
    features_path: Path = DEFAULT_FEATURES,
    output_path: Optional[Path] = DEFAULT_OUTPUT,
    top_k: int = 10,
) -> Dict[str, Any]:

    requirements = load_json(
        Path(requirements_path)
    )

    feature_data = load_json(
        Path(features_path)
    )

    result = recommend(
        requirements,
        feature_data,
        top_k=top_k
    )

    if output_path is not None:
        save_json(
            result,
            Path(output_path)
        )

    return result


# ============================================================
# 20. 主程序
# ============================================================

def main() -> None:

    parser = argparse.ArgumentParser(
        description="智能服装检索系统 V3.4.2"
    )

    parser.add_argument(
        "--requirements",
        default=str(DEFAULT_REQUIREMENTS)
    )

    parser.add_argument(
        "--features",
        default=str(DEFAULT_FEATURES)
    )

    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT)
    )

    parser.add_argument(
        "--top-k",
        type=int,
        default=10
    )

    args = parser.parse_args()

    result = recommend_from_files(
        requirements_path=Path(
            args.requirements
        ),

        features_path=Path(
            args.features
        ),

        output_path=Path(
            args.output
        ),

        top_k=args.top_k
    )

    print("=" * 60)
    print("智能服装检索系统 V3.4.2")
    print("=" * 60)

    print(
        f"数据库服装数量："
        f"{result['database_total_items']}"
    )

    print(
        f"硬排除数量："
        f"{result['excluded_count']}"
    )

    print(
        f"推荐结果数量："
        f"{result['recommendation_count']}"
    )

    print(
        f"天气维度状态："
        f"{result['weather_status']}"
    )

    print(
        f"天气维度说明："
        f"{result['weather_scoring_note']}"
    )

    print("\n需求品类：")

    print(
        result["requirements_summary"][
            "preferred_categories"
        ]
    )

    if result["category_conflicts"]:
        print("\n需求冲突提醒：")

        for conflict in result["category_conflicts"]:
            print("-", conflict)

    print("\n动态权重：")

    for key, value in result["scoring_weights"].items():
        print(f"  {key}: {value}")

    print("\nTop 推荐：")

    for rank, item in enumerate(
        result["recommendations"],
        1
    ):

        print(
            f"\n{rank:>2}. "
            f"{item['id']} | "
            f"{item['score']:.2f}分 | "
            f"{', '.join(item['categories'])}"
        )

        print(
            f"    {item['description']}"
        )

        print(
            f"    品类分数："
            f"{item['score_breakdown']['category']:.2f}"
        )

        print(
            f"    天气分数："
            f"{item['score_breakdown']['weather']}"
        )

        print(
            f"    版型惩罚："
            f"{item['fit_penalty']:.2f}"
        )

        print(
            f"    面料惩罚："
            f"{item['fabric_penalty']:.2f}"
        )

        print(
            "    理由："
            + "；".join(
                item["recommendation"][
                    "matched_reasons"
                ][:4]
            )
        )

        notes = item["recommendation"].get(
            "compatibility_notes", []
        )

        if notes:
            print(
                "    适配提醒："
                + "；".join(notes)
            )

    print(
        f"\n完整 JSON 已保存至："
        f"{Path(args.output).resolve()}"
    )


if __name__ == "__main__":
    main()
