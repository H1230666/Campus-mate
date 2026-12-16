"""统一错误码与业务异常（issue #31）。

错误响应体统一为 ``{"code": int, "msg": str, "data": Any}``，由
``app.core.exception_handler`` 中的全局处理器负责转换：

- ``code`` 是**业务错误码**，前端按码映射中文提示，不解析文案；
- ``msg`` 是可直接展示给用户的中文提示；
- ``data`` 只在参数校验失败时返回字段级明细，其余为 ``null``。

错误码分段：
    0            成功
    4xx / 5xx    HTTP 语义错误（便于前端区分登录失效、资源不存在）
    40001        参数校验失败
    420xx        邀约模块业务错误
    50001        服务器内部错误
"""

from enum import Enum


class ErrorCode(int, Enum):
    """业务错误码全量枚举，新增业务错误时在这里补一项。"""

    SUCCESS = 0

    # ---------- 通用 ----------
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    PARAM_VALIDATE_ERROR = 40001

    # ---------- 邀约模块 420xx ----------
    INVITATION_NOT_FOUND = 42001
    INVITATION_FULL = 42002
    INVITATION_ALREADY_JOINED = 42003
    INVITATION_NOT_JOINED = 42004
    INVITATION_ILLEGAL_TRANSITION = 42005
    INVITATION_FINISHED = 42006
    INVITATION_FORBIDDEN = 42007

    # ---------- 兜底 ----------
    INTERNAL_ERROR = 50001


#: 业务错误码 → 默认 HTTP 状态码；未登记的错误码按 400 处理
_DEFAULT_STATUS: dict[ErrorCode, int] = {
    ErrorCode.BAD_REQUEST: 400,
    ErrorCode.UNAUTHORIZED: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.PARAM_VALIDATE_ERROR: 422,
    ErrorCode.INVITATION_NOT_FOUND: 404,
    ErrorCode.INVITATION_FULL: 409,
    ErrorCode.INVITATION_ALREADY_JOINED: 409,
    ErrorCode.INVITATION_NOT_JOINED: 400,
    ErrorCode.INVITATION_ILLEGAL_TRANSITION: 409,
    ErrorCode.INVITATION_FINISHED: 409,
    ErrorCode.INVITATION_FORBIDDEN: 403,
    ErrorCode.INTERNAL_ERROR: 500,
}


def http_status_of(code: ErrorCode) -> int:
    """返回错误码对应的 HTTP 状态码。"""
    return _DEFAULT_STATUS.get(code, 400)


class BusinessException(Exception):
    """业务侧可预期异常，抛出后由全局异常处理器转成标准错误响应。

    Args:
        code: 业务错误码。
        msg: 面向用户的错误提示。
        status_code: 覆盖默认 HTTP 状态码；多数字段不需要传。
    """

    def __init__(
        self,
        code: ErrorCode,
        msg: str,
        status_code: int | None = None,
        data: object = None,
    ) -> None:
        super().__init__(msg)
        self.code = code
        self.msg = msg
        self.data = data
        self.status_code = status_code if status_code is not None else http_status_of(code)
