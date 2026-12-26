"""校园账号输入约定。学号始终以字符串保存，保留前导零。"""

import re

USERNAME_PATTERN = re.compile(r"[A-Za-z0-9_]{3,20}")
PHONE_PATTERN = re.compile(r"1[3-9][0-9]{9}")
STUDENT_ID_PATTERN = re.compile(r"[0-9]{8,20}")


def is_student_id(value: str) -> bool:
    """学号采用 8–20 位 ASCII 数字，排除手机号形状以消除登录歧义。"""
    return bool(STUDENT_ID_PATTERN.fullmatch(value) and not PHONE_PATTERN.fullmatch(value))
