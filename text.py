# -*- coding: utf-8 -*-
"""通用文本工具与中英混合 TF-IDF 相似度。"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Sequence

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except ImportError as exc:  # pragma: no cover
    raise SystemExit("缺少 scikit-learn，请运行：pip install scikit-learn") from exc


def as_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, (tuple, set)):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    return [str(value)]


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(normalize_text(x) for x in value)
    if isinstance(value, dict):
        return " ".join(normalize_text(x) for x in value.values())
    return str(value).lower()


def unique_list(values: Iterable[str]) -> List[str]:
    return list(dict.fromkeys(x for x in values if x))


def contains_any(text: str, terms: Sequence[str]) -> bool:
    text = text.lower()
    return any(term.lower() in text for term in terms if term)


def has_phrase(text: str, phrase: str) -> bool:
    """英文/中文词组匹配，统一连字符与空白。"""
    text = re.sub(r"[-_/]+", " ", text.lower())
    phrase = re.sub(r"[-_/]+", " ", phrase.lower())
    text = re.sub(r"\s+", " ", text)
    phrase = re.sub(r"\s+", " ", phrase)
    if not phrase:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(phrase) + r"(?![a-z0-9])"
    return bool(re.search(pattern, text))


def split_cn_list(value: Any) -> List[str]:
    """把「春、夏」「通勤、简约」这类中文字符串拆成列表。"""
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    text = str(value or "").strip()
    if not text:
        return []
    return [x.strip() for x in re.split(r"[、,，/|；;]+", text) if x.strip()]


class TfidfSimilarity:
    """中英混合 TF-IDF。

    原 V3.4.2 只做英文词级匹配；新库同时包含中文名称、中文标签与英文描述，
    因此改为「英文词级 + 中文字符 n-gram」双通道余弦相似度加权。
    """

    def __init__(
        self,
        corpus: Sequence[str],
        query: str,
        word_weight: float = 0.55,
        char_weight: float = 0.45,
    ) -> None:
        self.corpus = list(corpus)
        self.query = query
        self.word_weight = word_weight
        self.char_weight = char_weight

    def _word_scores(self) -> List[float]:
        vectorizer = TfidfVectorizer(
            analyzer="word",
            token_pattern=r"(?u)\b[a-zA-Z][a-zA-Z]+\b",
            ngram_range=(1, 2),
            stop_words="english",
            sublinear_tf=True,
            max_features=30000,
        )
        try:
            matrix = vectorizer.fit_transform(self.corpus + [self.query])
        except ValueError:
            return [0.0] * len(self.corpus)
        sims = cosine_similarity(matrix[-1], matrix[:-1]).flatten() * 100.0
        return [float(x) for x in sims]

    def _char_scores(self) -> List[float]:
        vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(2, 3),
            sublinear_tf=True,
            min_df=1,
            max_features=60000,
        )
        try:
            matrix = vectorizer.fit_transform(self.corpus + [self.query])
        except ValueError:
            return [0.0] * len(self.corpus)
        sims = cosine_similarity(matrix[-1], matrix[:-1]).flatten() * 100.0
        return [float(x) for x in sims]

    def scores(self) -> List[float]:
        if not self.corpus:
            return []
        word = self._word_scores()
        char = self._char_scores()
        return [
            round(self.word_weight * w + self.char_weight * c, 4)
            for w, c in zip(word, char)
        ]


def confidence_band(value: float) -> str:
    if value >= 0.85:
        return "high"
    if value >= 0.6:
        return "medium"
    return "low"


def clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def round2(value: float) -> float:
    return round(float(value) + 0.0, 2)


def to_ratio_map(pairs: Dict[str, float]) -> Dict[str, float]:
    total = sum(pairs.values())
    if not total:
        return {key: 0.0 for key in pairs}
    return {key: value / total for key, value in pairs.items()}