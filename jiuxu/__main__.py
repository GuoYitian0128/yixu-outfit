# -*- coding: utf-8 -*-
"""命令行入口：

python -m jiuxu stats
python -m jiuxu text --query "我想找一套适合冬季城市通勤的穿搭..."
python -m jiuxu wardrobe --owned ITEM_000 ITEM_100 --scene 日常通勤
python -m jiuxu image --image path/to/photo.jpg
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

from . import pipeline
from .requirements import parse_requirements_offline


def _requirements_from_args(args: argparse.Namespace) -> Dict[str, Any]:
    if getattr(args, "requirements", None):
        return json.loads(Path(args.requirements).read_text(encoding="utf-8"))
    if getattr(args, "query", None):
        return parse_requirements_offline(args.query)

    data: Dict[str, Any] = {}
    if getattr(args, "scene", None):
        data["occasion"] = args.scene
    if getattr(args, "style", None):
        data["style_preferences"] = args.style
    if getattr(args, "season", None):
        data["season"] = args.season
    return data


def _write(result: Dict[str, Any], out: str) -> None:
    path = Path(out)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"结果已写入：{path}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jiuxu", description="衣序智能穿搭推荐算法 V4.0")
    parser.add_argument("--db", default=None, help="SQLite 数据库路径")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("stats", help="查看数据库统计")

    text = sub.add_parser("text", help="能力1：文字需求推荐")
    text.add_argument("--query", default=None)
    text.add_argument("--requirements", default=None, help="已解析的需求 JSON 文件")
    text.add_argument("--scene", nargs="*", default=None)
    text.add_argument("--style", nargs="*", default=None)
    text.add_argument("--season", default=None)
    text.add_argument("--top-k", type=int, default=10)
    text.add_argument("--out", default=None)

    wardrobe = sub.add_parser("wardrobe", help="能力3+4：基于已有服装推荐")
    wardrobe.add_argument("--owned", nargs="+", required=True, help="单品 ID 或 JSON 文件")
    wardrobe.add_argument("--query", default=None)
    wardrobe.add_argument("--requirements", default=None)
    wardrobe.add_argument("--scene", nargs="*", default=None)
    wardrobe.add_argument("--style", nargs="*", default=None)
    wardrobe.add_argument("--season", default=None)
    wardrobe.add_argument("--top-k-per-role", type=int, default=3)
    wardrobe.add_argument("--top-k-outfits", type=int, default=5)
    wardrobe.add_argument("--out", default=None)

    image = sub.add_parser("image", help="能力2：图片识别")
    image.add_argument("--image", required=True)
    image.add_argument("--garment-id", default=None)
    image.add_argument("--edits", default=None, help="用户修改 JSON 字符串")
    image.add_argument("--out", default=None)

    return parser


def _load_owned(values: List[str]) -> List[Any]:
    items: List[Any] = []
    for value in values:
        path = Path(value)
        if path.suffix.lower() == ".json" and path.exists():
            items.append(json.loads(path.read_text(encoding="utf-8")))
        else:
            items.append(value)
    return items


def main(argv: List[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "stats":
        print(json.dumps(pipeline.database_stats(args.db), ensure_ascii=False, indent=2))
        return 0

    if args.command == "text":
        if args.query:
            result = pipeline.recommend_by_text(
                query=args.query, db_path=args.db, top_k=args.top_k
            )
        else:
            result = pipeline.recommend_by_text(
                requirements=_requirements_from_args(args),
                db_path=args.db,
                top_k=args.top_k,
            )
        _print_text_result(result)
        if args.out:
            _write(result, args.out)
        return 0

    if args.command == "wardrobe":
        requirements = _requirements_from_args(args) if (
            args.query or args.requirements or args.scene or args.style or args.season
        ) else None
        result = pipeline.recommend_for_wardrobe(
            _load_owned(args.owned),
            requirements=requirements,
            db_path=args.db,
            top_k_per_role=args.top_k_per_role,
            top_k_outfits=args.top_k_outfits,
        )
        _print_wardrobe_result(result)
        if args.out:
            _write(result, args.out)
        return 0

    if args.command == "image":
        edits = json.loads(args.edits) if args.edits else None
        result = pipeline.recognize_garment(
            args.image, garment_id=args.garment_id, edits=edits
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.out:
            _write(result, args.out)
        return 0

    return 1


def _print_text_result(result: Dict[str, Any]) -> None:
    summary = result["requirements_summary"]
    print("=" * 62)
    print("能力1 文字需求推荐")
    print("=" * 62)
    print(f"解析方式：{result['parse_meta'].get('parser')}")
    print(f"场景：{summary['scenes']}  风格：{summary['styles']}  季节：{summary['seasons']}")
    print(f"品类：{summary['preferred_categories']}")
    print(f"动态权重：{result['scoring_weights']}")
    print(f"硬排除：{result['excluded_count']} 件，候选：{result['candidate_count']} 件\n")

    for rank, item in enumerate(result["recommendations"], 1):
        print(
            f"{rank:>2}. {item['score']:>6.2f}分  {item['id']}  "
            f"{item['name']}（{item['category']}/{item['color']}）"
        )
        if item["recommendation"]["matched_reasons"]:
            print("    理由：" + "；".join(item["recommendation"]["matched_reasons"][:3]))
        if item["recommendation"]["compatibility_notes"]:
            print("    提醒：" + "；".join(item["recommendation"]["compatibility_notes"][:2]))


def _print_wardrobe_result(result: Dict[str, Any]) -> None:
    comp = result["complementary"]
    outfits = result["outfits"]

    print("=" * 62)
    print("能力3 基于已有服装的互补单品推荐")
    print("=" * 62)
    print("已有服装：" + "、".join(item["name"] for item in comp["owned_items"]))
    print(f"需要补充的角色：{comp['missing_role_labels']}\n")

    for role, records in comp["recommendations"].items():
        print(f"[{role}]")
        for record in records:
            print(f"  {record['score']:>6.2f}分  {record['id']}  {record['name']}（{record['color']}）")
            if record["reasons"]:
                print("       " + "；".join(record["reasons"][:2]))
        print()

    print("=" * 62)
    print("能力4 基于已有服装的完整穿搭方案推荐")
    print("=" * 62)
    print(f"扫描方案：{outfits['outfits_scanned']} 套，命中：{outfits['outfit_match_count']} 套\n")

    for rank, outfit in enumerate(outfits["recommendations"], 1):
        print(f"{rank}. {outfit['score']:>6.2f}分  {outfit['id']}  {outfit['title']}（{outfit['scene']}）")
        for item in outfit["items"]:
            tag = item["status"]
            extra = ""
            if item["matched_owned_item"]:
                extra = f" ← {item['matched_owned_item']['owned_item_name']}"
            print(f"     {tag}：{item['name']}（{item['category']}/{item['color']}）{extra}")
        print()


if __name__ == "__main__":
    sys.exit(main())