# -*- coding: utf-8 -*-
"""SQLite 数据库适配层。

把「衣序_穿搭数据库.sqlite」转换为算法内部统一的单品/穿搭结构，
替代原 V3.4.2 中依赖 fashion_features.json 的读取方式。
"""

from __future__ import annotations

import base64
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .config import resolve_db_path
from .text import split_cn_list, unique_list

TAG_FIELDS = ["fabrics", "fibers", "details", "performance", "scenes", "seasons", "styles"]


class WardrobeDB:
    """服装数据库访问器（只读）。"""

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = resolve_db_path(path)
        # Web 服务/多线程环境下会跨线程访问只读连接
        self._conn = sqlite3.connect(str(self.path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._items: Optional[List[Dict[str, Any]]] = None
        self._item_map: Dict[str, Dict[str, Any]] = {}
        self._outfits: Optional[List[Dict[str, Any]]] = None
        self._outfit_map: Dict[str, Dict[str, Any]] = {}

    # --------------------------------------------------------
    # 单品
    # --------------------------------------------------------
    def _load_items(self) -> None:
        if self._items is not None:
            return

        rows = self._conn.execute(
            """
            SELECT i.id, i.name, i.role, i.category, i.color, i.pattern,
                   i.summary, i.description, i.image_path, i.origin,
                   (SELECT 1 FROM item_images ii WHERE ii.item_id = i.id) AS has_image
            FROM items i
            ORDER BY i.source_index
            """
        ).fetchall()

        tag_rows = self._conn.execute(
            "SELECT item_id, field, value FROM tags"
        ).fetchall()

        tags_map: Dict[str, Dict[str, List[str]]] = {}
        for row in tag_rows:
            bucket = tags_map.setdefault(
                row["item_id"], {field: [] for field in TAG_FIELDS}
            )
            if row["field"] in bucket:
                bucket[row["field"]].append(row["value"])

        feature_map: Dict[str, Dict[str, Any]] = {}
        for row in self._conn.execute(
            "SELECT item_id, features_json FROM feature_evidence"
        ):
            try:
                feature_map[row["item_id"]] = json.loads(row["features_json"])
            except json.JSONDecodeError:
                feature_map[row["item_id"]] = {}

        items: List[Dict[str, Any]] = []
        for row in rows:
            item_id = row["id"]
            tags = tags_map.get(item_id) or {field: [] for field in TAG_FIELDS}
            feature = feature_map.get(item_id) or {}

            categories = [row["category"]] if row["category"] else list(
                feature.get("categories") or []
            )
            performance = tags.get("performance", [])
            explicit = unique_list(
                list(feature.get("explicit_features") or []) + performance
            )
            structural = list(feature.get("structural_features") or [])
            fabrics = list(feature.get("fabric_types") or []) + tags.get("fabrics", [])
            weather = feature.get("potential_weather_suitability") or {}
            season_suggestions = unique_list(
                list(tags.get("seasons", [])) + list(weather.get("season_suggestions") or [])
            )

            item = {
                "id": item_id,
                "name": row["name"] or "",
                "role": row["role"] or "",
                "category": row["category"] or "",
                "color": row["color"] or "",
                "pattern": row["pattern"] or "",
                "summary": row["summary"] or "",
                "description": row["description"] or "",
                "image_path": row["image_path"],
                "image_available": bool(row["has_image"]),
                "origin": row["origin"] or "",
                "tags": {
                    "fabrics": unique_list(tags.get("fabrics", [])),
                    "fibers": unique_list(tags.get("fibers", [])),
                    "details": unique_list(tags.get("details", [])),
                    "performance": unique_list(performance),
                    "scenes": unique_list(tags.get("scenes", [])),
                    "seasons": unique_list(tags.get("seasons", [])),
                    "styles": unique_list(tags.get("styles", [])),
                },
                "styles": unique_list(tags.get("styles", [])),
                "scenes": unique_list(tags.get("scenes", [])),
                "seasons": season_suggestions,
                "features": feature,
                # 与原 V3.4.2 特征库兼容的字段
                "categories": categories,
                "structural_features": structural,
                "fabric_types": unique_list(fabrics),
                "explicit_features": explicit,
                "potential_weather_suitability": weather,
                "unknown_or_unverified": list(
                    feature.get("unknown_or_unverified") or []
                ),
            }

            item["search_text"] = self._build_search_text(item)
            items.append(item)

        self._items = items
        self._item_map = {item["id"]: item for item in items}

    @staticmethod
    def _build_search_text(item: Dict[str, Any]) -> str:
        tags = item["tags"]
        parts: List[str] = [
            item["name"],
            item["category"],
            item["role"],
            item["color"],
            item["pattern"],
            item["summary"],
            item["description"],
        ]
        for field in TAG_FIELDS:
            parts.extend(tags.get(field, []))
        parts.extend(item["structural_features"])
        parts.extend(item["fabric_types"])
        parts.extend(item["explicit_features"])
        return " ".join(x for x in parts if x)

    def items(self) -> List[Dict[str, Any]]:
        self._load_items()
        return self._items or []

    def get_item(self, item_id: str) -> Optional[Dict[str, Any]]:
        self._load_items()
        return self._item_map.get(item_id)

    def item_ids(self) -> List[str]:
        self._load_items()
        return list(self._item_map.keys())

    # --------------------------------------------------------
    # 穿搭方案
    # --------------------------------------------------------
    def _load_outfits(self) -> None:
        if self._outfits is not None:
            return

        self._load_items()

        rows = self._conn.execute(
            """
            SELECT o.*, (SELECT 1 FROM outfit_images oi WHERE oi.look_id = o.id) AS has_image
            FROM outfits o
            ORDER BY o.id
            """
        ).fetchall()

        link_rows = self._conn.execute(
            "SELECT look_id, display_order, item_id FROM look_items ORDER BY look_id, display_order"
        ).fetchall()

        links: Dict[str, List[Dict[str, Any]]] = {}
        for row in link_rows:
            item = self._item_map.get(row["item_id"]) or {}
            links.setdefault(row["look_id"], []).append({
                "display_order": row["display_order"],
                "item_id": row["item_id"],
                "name": item.get("name", ""),
                "category": item.get("category", ""),
                "role": item.get("role", ""),
                "color": item.get("color", ""),
                "pattern": item.get("pattern", ""),
                "styles": item.get("styles", []),
                "seasons": item.get("seasons", []),
                "scenes": item.get("scenes", []),
                "image_available": item.get("image_available", False),
            })

        outfits: List[Dict[str, Any]] = []
        for row in rows:
            outfit = {
                "id": row["id"],
                "scene": row["scene"] or "",
                "title": row["title"] or "",
                "seasons": split_cn_list(row["seasons"]),
                "styles": split_cn_list(row["styles"]),
                "palette": row["palette"] or "",
                "color_reason": row["color_reason"] or "",
                "fit_advice": row["fit_advice"] or "",
                "scene_reason": row["scene_reason"] or "",
                "accessories": row["accessories"] or "",
                "caution": row["caution"] or "",
                "image_available": bool(row["has_image"]),
                "items": links.get(row["id"], []),
            }
            outfits.append(outfit)

        self._outfits = outfits
        self._outfit_map = {outfit["id"]: outfit for outfit in outfits}

    def outfits(self) -> List[Dict[str, Any]]:
        self._load_outfits()
        return self._outfits or []

    def get_outfit(self, look_id: str) -> Optional[Dict[str, Any]]:
        self._load_outfits()
        return self._outfit_map.get(look_id)

    # --------------------------------------------------------
    # 图片
    # --------------------------------------------------------
    def _fetch_image(self, table: str, key_column: str, key: str) -> Optional[Dict[str, Any]]:
        row = self._conn.execute(
            f"SELECT mime, image FROM {table} WHERE {key_column} = ?", (key,)
        ).fetchone()
        if not row:
            return None
        return {"mime": row["mime"], "data": bytes(row["image"])}

    def item_image(self, item_id: str) -> Optional[Dict[str, Any]]:
        return self._fetch_image("item_images", "item_id", item_id)

    def outfit_image(self, look_id: str) -> Optional[Dict[str, Any]]:
        return self._fetch_image("outfit_images", "look_id", look_id)

    def item_image_base64(self, item_id: str) -> Optional[str]:
        image = self.item_image(item_id)
        if not image:
            return None
        return base64.b64encode(image["data"]).decode("ascii")

    def outfit_image_base64(self, look_id: str) -> Optional[str]:
        image = self.outfit_image(look_id)
        if not image:
            return None
        return base64.b64encode(image["data"]).decode("ascii")

    def export_item_image(self, item_id: str, out_dir: Path) -> Optional[Path]:
        image = self.item_image(item_id)
        if not image:
            return None
        return self._write_image(image, out_dir, item_id)

    def export_outfit_image(self, look_id: str, out_dir: Path) -> Optional[Path]:
        image = self.outfit_image(look_id)
        if not image:
            return None
        return self._write_image(image, out_dir, look_id)

    @staticmethod
    def _write_image(image: Dict[str, Any], out_dir: Path, stem: str) -> Path:
        out_dir.mkdir(parents=True, exist_ok=True)
        mime = image["mime"] or "image/jpeg"
        suffix = ".png" if "png" in mime else (".svg" if "svg" in mime else ".jpg")
        path = out_dir / f"{stem}{suffix}"
        path.write_bytes(image["data"])
        return path

    # --------------------------------------------------------
    # 兼容接口
    # --------------------------------------------------------
    def feature_bundle(self) -> Dict[str, Any]:
        """生成与原 V3.4.2 兼容的特征库结构，供检索算法复用。"""
        return {
            "algorithm_version": "wardrobe-db-v4",
            "source": str(self.path.name),
            "items": self.items(),
        }

    def stats(self) -> Dict[str, Any]:
        self._load_items()
        self._load_outfits()
        role_counts: Dict[str, int] = {}
        for item in self.items():
            role_counts[item["role"]] = role_counts.get(item["role"], 0) + 1
        return {
            "db_path": str(self.path),
            "items": len(self.items()),
            "outfits": len(self.outfits()),
            "roles": role_counts,
            "available_roles": sorted(role_counts.keys()),
        }

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "WardrobeDB":
        return self

    def __exit__(self, *exc_info: Any) -> None:
        self.close()


def item_ids_missing(db: WardrobeDB, ids: Iterable[str]) -> List[str]:
    return [item_id for item_id in ids if db.get_item(item_id) is None]