"""文本清洗：去控制字符 + HTML 转义，防止存储型 XSS。"""

import html
import re

# 保留 \n \t \r，其余 C0 控制字符统一剔除
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def mask_phone(value: str | None) -> str | None:
    """手机号脱敏为 `138****1234`，只用于对外展示。

    非 11 位数字一律返回 None，避免把脏数据当成号码展示；
    调用方据此判断“未绑定”，不接触也无法拼出完整号码。
    """
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    if len(digits) != 11:
        return None
    return f"{digits[:3]}****{digits[7:]}"


def clean_text(value: str | None, *, max_length: int | None = None) -> str | None:
    """去首尾空白、移除控制字符、转义 HTML 特殊字符。

    Args:
        value: 原始文本；None 原样返回。
        max_length: 可选的二次长度保护（清洗后仍超长则截断）。
    """
    if value is None:
        return None
    cleaned = _CONTROL_RE.sub("", value).strip()
    cleaned = html.escape(cleaned, quote=True)
    if max_length is not None and len(cleaned) > max_length:
        cleaned = cleaned[:max_length]
    return cleaned
