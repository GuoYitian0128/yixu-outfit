"""成员 B · 用户需求解析模块（大模型调用封装）。

改编自成员 B 提供的 ``算法端/requirement_parser/parse_requirements.py``：
调用阿里云 DashScope（百炼）OpenAI 兼容接口的 ``qwen-plus`` 模型，
把用户的一段自然语言穿搭需求解析为结构化 JSON，供后续服装检索使用。

与成员 B 原实现的差异：
    1. 使用项目已预装的 ``requests`` 直接发起 HTTP 请求，无需额外安装 openai、python-dotenv；
    2. API Key 与 Base URL 只从环境变量或项目根目录的 ``.env`` 文件读取，不写入代码；
    3. 增加请求超时、HTTP 错误信息提取与返回内容校验，统一抛出 RequirementParserError，
       由界面层转换为友好的聊天回复。

安全提示：
    - 不要把真实 API Key 写进本文件或任何会被提交的代码里；
    - 在项目根目录创建 ``.env``（已列入 ``.gitignore``），内容参考 ``.env.example``。
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
SYSTEM_PROMPT_FILE = Path(__file__).resolve().parent / "system_prompt.txt"

DASHSCOPE_API_KEY_ENV = "DASHSCOPE_API_KEY"
DASHSCOPE_BASE_URL_ENV = "DASHSCOPE_BASE_URL"
DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
MODEL_NAME = "qwen-plus"
REQUEST_TIMEOUT_SECONDS = 30

# .env.example 中的占位值，视为尚未配置真实 Key
PLACEHOLDER_KEYS = {"your_api_key_here", "sk-xxx", "sk-your-api-key"}

# 与算法 V4.0 的 system_prompt.txt 保持一致的字段校验规则
REQUIRED_FIELDS = [
    "body_type",
    "body_features",
    "destination",
    "occasion",
    "travel_date",
    "season",
    "style_preferences",
    "functional_requirements",
    "budget",
    "preferred_categories",
    "excluded_categories",
    "color_preferences",
    "excluded_colors",
    "fit_preferences",
    "explicit_requirements",
    "inferred_requirements",
    "missing_information",
]

ARRAY_FIELDS = [
    "body_features",
    "occasion",
    "style_preferences",
    "functional_requirements",
    "preferred_categories",
    "excluded_categories",
    "color_preferences",
    "excluded_colors",
    "fit_preferences",
    "explicit_requirements",
    "inferred_requirements",
    "missing_information",
]

# V4 新增字段：模型偶发缺失时补空数组即可，不因此判定整次解析失败
OPTIONAL_ARRAY_FIELDS = ["color_preferences", "excluded_colors", "fit_preferences"]

_CODE_FENCE_PATTERN = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class RequirementParserError(RuntimeError):
    """需求解析过程中的可预期错误（配置缺失、网络异常、模型返回非法等）。"""


def _load_dotenv(path: Path = ENV_FILE) -> None:
    """读取简单的 ``KEY=VALUE`` 形式 ``.env`` 文件。

    已存在的环境变量优先，不会被 ``.env`` 覆盖（与 python-dotenv 默认行为一致）。
    文件不存在或无法读取时静默跳过，由后续配置检查给出提示。
    """
    if not path.is_file():
        return
    try:
        content = path.read_text(encoding="utf-8-sig")
    except OSError:
        return

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key and not os.environ.get(key):
            os.environ[key] = value


def _resolve_config() -> tuple[str, str]:
    """读取并校验接口配置；返回 ``(api_key, base_url)``。

    每次调用时读取，便于修改 ``.env`` 后无需改动代码即可生效。
    """
    _load_dotenv()

    api_key = (os.getenv(DASHSCOPE_API_KEY_ENV) or "").strip()
    base_url = (os.getenv(DASHSCOPE_BASE_URL_ENV) or "").strip() or DEFAULT_BASE_URL

    if not api_key or api_key.lower() in PLACEHOLDER_KEYS:
        raise RequirementParserError(
            f"未配置 {DASHSCOPE_API_KEY_ENV}（请在项目根目录 .env 中填写真实 Key，"
            f"或设置同名环境变量；可参考 .env.example）"
        )
    return api_key, base_url


def _load_system_prompt() -> str:
    """读取成员 B 提供的 system_prompt.txt。"""
    try:
        prompt = SYSTEM_PROMPT_FILE.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise RequirementParserError(
            f"无法读取系统提示词文件 modules/{SYSTEM_PROMPT_FILE.name}"
        ) from exc
    if not prompt:
        raise RequirementParserError("系统提示词文件 system_prompt.txt 内容为空")
    return prompt


def _extract_error_message(response: requests.Response) -> str:
    """从失败响应中提取可读的错误说明（不包含请求头或凭证）。"""
    try:
        payload = response.json()
    except ValueError:
        return ""
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = error.get("message") or error.get("code")
            if message:
                return f"：{str(message)[:200]}"
        message = payload.get("message")
        if message:
            return f"：{str(message)[:200]}"
    return ""


def _parse_json_content(content: str) -> dict[str, Any]:
    """解析模型返回的 JSON 文本，兼容偶发的 Markdown 代码块包裹。"""
    text = content.strip()
    if text.startswith("```"):
        text = _CODE_FENCE_PATTERN.sub("", text).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise RequirementParserError("模型返回的内容不是有效 JSON") from exc
    if not isinstance(data, dict):
        raise RequirementParserError("模型返回的 JSON 顶层必须是对象")
    return data


def _validate_result(data: dict[str, Any]) -> None:
    """按算法 V4.0 的规则校验解析结果结构。"""
    for field in OPTIONAL_ARRAY_FIELDS:
        if data.get(field) is None:
            data[field] = []
        elif isinstance(data[field], str):
            data[field] = [data[field]] if data[field].strip() else []

    missing_fields = [field for field in REQUIRED_FIELDS if field not in data]
    if missing_fields:
        raise RequirementParserError(f"模型返回结果缺少字段：{missing_fields}")

    if not isinstance(data["budget"], dict):
        raise RequirementParserError("模型返回的 budget 必须是 JSON 对象")
    if "amount" not in data["budget"]:
        raise RequirementParserError("模型返回的 budget 缺少 amount 字段")
    if "currency" not in data["budget"]:
        raise RequirementParserError("模型返回的 budget 缺少 currency 字段")

    for field in ARRAY_FIELDS:
        if not isinstance(data[field], list):
            raise RequirementParserError(f"模型返回的 {field} 必须是数组")


def parse_requirements(user_input: str) -> dict[str, Any]:
    """调用 Qwen Plus 解析用户的自然语言穿搭需求。

    Args:
        user_input: 用户输入的一段自然语言穿搭需求。

    Returns:
        结构化需求字典，字段与成员 B ``latest_result.json`` 一致。

    Raises:
        RequirementParserError: 配置缺失、网络异常、接口报错或返回内容不合法时。
    """
    if not isinstance(user_input, str) or not user_input.strip():
        raise RequirementParserError("用户输入不能为空")

    api_key, base_url = _resolve_config()
    system_prompt = _load_system_prompt()
    endpoint = f"{base_url.rstrip('/')}/chat/completions"

    payload = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input.strip()},
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
    }

    try:
        response = requests.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
    except requests.Timeout as exc:
        raise RequirementParserError("大模型接口请求超时，请稍后重试") from exc
    except requests.RequestException as exc:
        raise RequirementParserError(
            f"无法连接大模型接口（{type(exc).__name__}），请检查网络或 Base URL"
        ) from exc

    if response.status_code != 200:
        detail = _extract_error_message(response)
        raise RequirementParserError(f"大模型接口返回错误（HTTP {response.status_code}）{detail}")

    try:
        body = response.json()
        content = body["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise RequirementParserError("大模型接口返回格式异常，未找到回复内容") from exc

    if not isinstance(content, str) or not content.strip():
        raise RequirementParserError("模型没有返回有效内容")

    data = _parse_json_content(content)
    _validate_result(data)
    return data


def _format_list(value: Any) -> str:
    """把字符串数组格式化为顿号分隔的文本；空值统一显示“未提及”。"""
    if not isinstance(value, list):
        return "未提及"
    items = [str(item).strip() for item in value if str(item).strip()]
    return "、".join(items) if items else "未提及"


def _format_text(value: Any) -> str:
    if value is None:
        return "未提及"
    text = str(value).strip()
    return text if text else "未提及"


def _format_budget(budget: Any) -> str:
    if not isinstance(budget, dict) or budget.get("amount") is None:
        return "未提及"
    currency = str(budget.get("currency") or "").strip()
    amount = budget.get("amount")
    return f"{amount} {currency}".strip()


def format_requirements(data: dict[str, Any]) -> str:
    """把需求解析结果整理成适合在聊天区展示的 Markdown 回复。"""
    body_parts = [_format_text(data.get("body_type")), _format_list(data.get("body_features"))]
    body_parts = [part for part in body_parts if part != "未提及"]

    lines = [
        f"- **目的地**：{_format_text(data.get('destination'))}",
        f"- **场合 / 场景**：{_format_list(data.get('occasion'))}",
        f"- **出行时间 / 季节**：{_format_text(data.get('travel_date'))} / {_format_text(data.get('season'))}",
        f"- **身材信息**：{'、'.join(body_parts) if body_parts else '未提及'}",
        f"- **风格偏好**：{_format_list(data.get('style_preferences'))}",
        f"- **功能需求**：{_format_list(data.get('functional_requirements'))}",
        f"- **颜色偏好**：{_format_list(data.get('color_preferences'))}",
        f"- **排除颜色**：{_format_list(data.get('excluded_colors'))}",
        f"- **版型偏好**：{_format_list(data.get('fit_preferences'))}",
        f"- **预算**：{_format_budget(data.get('budget'))}",
        f"- **优先品类**：{_format_list(data.get('preferred_categories'))}",
        f"- **排除品类**：{_format_list(data.get('excluded_categories'))}",
        f"- **明确要求**：{_format_list(data.get('explicit_requirements'))}",
        f"- **模型推断**：{_format_list(data.get('inferred_requirements'))}",
        f"- **待补充信息**：{_format_list(data.get('missing_information'))}",
    ]

    return (
        f"**已通过 Qwen Plus 解析你的穿搭需求**\n\n"
        + "\n".join(lines)
        +         "\n\n> 以上为 Qwen Plus 对本次需求的解析结果；右侧已按该需求检索排序，生成三套造型方案。"
    )
