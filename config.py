# -*- coding: utf-8 -*-
"""全局配置：路径、模型、环境变量。"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

ALGORITHM_VERSION = "V4.0"

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

DB_FILENAME = "衣序_穿搭数据库.sqlite"
DB_V2_FILENAME = "衣序_穿搭数据库_v2.sqlite"

# 依次尝试的数据库位置，避免把绝对路径写死在代码里
# 新版数据集（1000 件单品）构建的库优先
DB_CANDIDATES = [
    BASE_DIR / "data" / DB_V2_FILENAME,
    BASE_DIR / DB_V2_FILENAME,
    BASE_DIR / DB_FILENAME,
    BASE_DIR / "data" / DB_FILENAME,
    Path.cwd() / DB_V2_FILENAME,
    Path.cwd() / DB_FILENAME,
    Path.cwd().parent / DB_V2_FILENAME,
    Path.home() / "Desktop" / DB_V2_FILENAME,
    Path("D:/Desktop") / DB_V2_FILENAME,
]

DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def load_env_file(path: Path = ENV_FILE) -> None:
    """读取项目 .env（不覆盖已存在的环境变量）。"""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def get_api_key() -> Optional[str]:
    load_env_file()
    return os.getenv("DASHSCOPE_API_KEY") or None


def get_base_url() -> str:
    load_env_file()
    return os.getenv("DASHSCOPE_BASE_URL") or DASHSCOPE_BASE_URL


def get_text_model() -> str:
    load_env_file()
    return os.getenv("QWEN_TEXT_MODEL") or "qwen-plus"


def get_vision_model() -> str:
    load_env_file()
    return os.getenv("QWEN_VISION_MODEL") or "qwen-vl-max"


def resolve_db_path(explicit: Optional[str] = None) -> Path:
    if explicit:
        path = Path(explicit)
        if not path.exists():
            raise FileNotFoundError(f"找不到数据库：{path}")
        return path

    env_path = os.getenv("JIXU_DB_PATH")
    if env_path:
        path = Path(env_path)
        if path.exists():
            return path

    for candidate in DB_CANDIDATES:
        if candidate.exists():
            return candidate

    raise FileNotFoundError(
        "找不到衣序_穿搭数据库.sqlite，请放在项目根目录，"
        "或通过 --db 参数 / JIXU_DB_PATH 环境变量指定路径。"
    )


BASE_DIR_STR = str(BASE_DIR)