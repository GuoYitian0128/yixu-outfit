"""服装数据集加载模块（V4 · 衣序 SQLite 数据库版）。

数据来源：``data/衣序_穿搭数据库_v2.sqlite``（1000 件真实单品，图片以 BLOB 形式入库）。
本模块把数据库记录转换成界面层直接可用的画册条目：

    - ``id``            单品编号（ITEM_100 …），与算法 V4.0 完全一致
    - ``name``          中文名称（如「深灰色修身上衣」）
    - ``description``   原始英文描述（保留用于详情弹窗对照）
    - ``description_cn`` 中文摘要，卡片上展示的中文说明
    - ``image_file``    图片被导出到 ``.cache/catalog_images/<ID>.jpg`` 后的本地路径

图片按需从数据库导出到本地缓存目录，避免每次运行重复解码 BLOB；
``load_catalog()`` 的签名与返回结构保持与旧版一致，界面层无需改动即可复用。
"""

from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

from jiuxu.db import WardrobeDB

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_FILE = DATA_DIR / "衣序_穿搭数据库_v2.sqlite"
IMAGE_CACHE_DIR = PROJECT_ROOT / ".cache" / "catalog_images"


class CatalogError(RuntimeError):
    """服装数据缺失或格式异常时抛出，由界面层给出可读提示。"""


_db_lock = threading.Lock()
_shared_db: WardrobeDB | None = None


def get_db() -> WardrobeDB:
    """返回全项目共享的只读数据库连接（已开启跨线程访问）。"""
    global _shared_db
    with _db_lock:
        if _shared_db is None:
            if not DB_FILE.is_file():
                raise CatalogError(
                    f"未找到服装数据库：{DB_FILE.name}。请把衣序_穿搭数据库_v2.sqlite 放入 data/ 目录。"
                )
            _shared_db = WardrobeDB(str(DB_FILE))
        return _shared_db


def _cached_image_path(item_id: str) -> str:
    """只检查缓存文件是否已导出，不触发数据库读取（保证画册加载足够快）。"""
    for suffix in (".jpg", ".png", ".webp"):
        cached = IMAGE_CACHE_DIR / f"{item_id}{suffix}"
        if cached.is_file():
            return str(cached)
    return ""


def _export_image(item_id: str) -> str:
    """把数据库中的单品图片导出到本地缓存，返回可直接用于 st.image 的路径。

    没有图片记录时返回空字符串，界面层会回退到占位图。
    """
    cached = _cached_image_path(item_id)
    if cached:
        return cached

    image = get_db().item_image(item_id)
    if not image:
        return ""
    mime = str(image.get("mime") or "image/jpeg").lower()
    suffix = ".png" if "png" in mime else (".webp" if "webp" in mime else ".jpg")
    try:
        IMAGE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = IMAGE_CACHE_DIR / f"{item_id}{suffix}"
        path.write_bytes(image["data"])
    except OSError:
        return ""
    return str(path)


def _to_catalog_item(record: dict[str, Any]) -> dict[str, Any]:
    """把数据库单品记录转换为画册条目（兼容旧版字段名）。"""
    item_id = str(record.get("id", ""))
    category = str(record.get("category") or "").strip()
    summary = str(record.get("summary") or "").strip()
    description = str(record.get("description") or "").strip()
    tags = record.get("tags") or {}

    return {
        "id": item_id,
        "name": str(record.get("name") or "").strip(),
        "description": description,
        "description_cn": summary or str(record.get("name") or "").strip(),
        "summary": summary,
        "category": category,
        "categories": list(record.get("categories") or ([category] if category else [])),
        "role": str(record.get("role") or ""),
        "color": str(record.get("color") or ""),
        "pattern": str(record.get("pattern") or ""),
        "styles": list(record.get("styles") or []),
        "scenes": list(record.get("scenes") or []),
        "seasons": list(record.get("seasons") or []),
        "tags": dict(tags) if isinstance(tags, dict) else {},
        "origin": str(record.get("origin") or ""),
        "image_path": str(record.get("image_path") or ""),
        "image_file": _cached_image_path(item_id),
    }


@lru_cache(maxsize=2)
def _load_catalog_cached(db_path: str, mtime_ns: int) -> tuple[dict[str, Any], ...]:
    try:
        records = get_db().items()
    except Exception as exc:  # 数据库损坏 / 表结构不一致
        raise CatalogError(f"读取服装数据库失败（{type(exc).__name__}）：{exc}") from exc
    if not records:
        raise CatalogError("服装数据库中没有任何单品记录。")
    return tuple(_to_catalog_item(record) for record in records)


def load_catalog(db_path: Path | str = DB_FILE) -> list[dict[str, Any]]:
    """读取服装数据库，返回可直接用于界面渲染的画册条目列表。"""
    path = Path(db_path)
    if not path.is_file():
        raise CatalogError(
            f"未找到服装数据库：{path}。请确认 衣序_穿搭数据库_v2.sqlite 已放入 data/ 目录。"
        )
    try:
        mtime_ns = path.stat().st_mtime_ns
    except OSError as exc:
        raise CatalogError(f"无法访问服装数据库：{path}") from exc
    return list(_load_catalog_cached(str(path), mtime_ns))


def catalog_index() -> dict[str, dict[str, Any]]:
    """返回 {单品编号: 画册条目} 映射。"""
    return {str(item.get("id", "")): item for item in load_catalog()}


def image_for(item_id: str) -> str:
    """按单品编号返回本地图片路径（供造型卡 / 衣橱推荐复用）。"""
    if not item_id:
        return ""
    return _export_image(str(item_id))


def catalog_stats() -> dict[str, Any]:
    """数据库统计信息（画册页与调试信息共用）。"""
    try:
        return get_db().stats()
    except Exception:
        return {}