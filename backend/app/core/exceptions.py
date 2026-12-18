"""统一错误码与业务异常。

Alpha 阶段错误响应体统一为 ``{"code": int, "msg": str, "data": Any}``，
由 ``app.core.exception_handler`` 中的全局处理器负责转换。

错误码分段约定：

- ``0``：成功
- ``4xx / 5xx``：与 HTTP 状态码同值的通用错误
- ``40001 - 49999``：参数与通用业务错误
- ``42001 - 42999``：邀约业务错误（不存在、已满、重复加入……）
- ``50001``：服务端未捕获异常
"""

from enum import Enum


class ErrorCode(int, Enum):
    """业务错误码：0 表示成功，其余按段划分，避免与 HTTP 状态码混淆。"""

    SUCCESS = 0

    # --- 通用 ---
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    PARAM_VALIDATE_ERROR = 40001
    INTERNAL_ERROR = 50001

    # --- 邀约业务（issue #69 / #70 / #88 / #90）---
    INVITATION_NOT_FOUND = 42001
    INVITATION_FULL = 42002
    ALREADY_JOINED = 42003
    NOT_JOINED = 42004
    ILLEGAL_TRANSITION = 42005
    INVITATION_FINISHED = 42006
    NOT_PUBLISHER = 42007


#: 业务码 → 默认 HTTP 状态码；未登记的码按 400 处理。
#: 这样 ``42002`` 这类业务码不会被直接当成非法 HTTP 状态写进响应。
_DEFAULT_HTTP_STATUS: dict[ErrorCode, int] = {
    ErrorCode.BAD_REQUEST: 400,
    ErrorCode.UNAUTHORIZED: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.PARAM_VALIDATE_ERROR: 422,
    ErrorCode.INTERNAL_ERROR: 500,
    ErrorCode.INVITATION_NOT_FOUND: 404,
    ErrorCode.INVITATION_FULL: 409,
    ErrorCode.ALREADY_JOINED: 409,
    ErrorCode.NOT_JOINED: 400,
    ErrorCode.ILLEGAL_TRANSITION: 409,
    ErrorCode.INVITATION_FINISHED: 409,
    ErrorCode.NOT_PUBLISHER: 403,
}


def default_http_status(code: ErrorCode) -> int:
    """返回业务码对应的默认 HTTP 状态码。"""
    return _DEFAULT_HTTP_STATUS.get(code, 400)


class BusinessException(Exception):
    """业务侧可预期异常，抛出后由全局异常处理器转成标准错误响应。

    Args:
        code: 业务错误码。
        msg: 面向用户的错误提示。
        status_code: 响应 HTTP 状态码；缺省时按 ``default_http_status`` 推导。
        data: 附加数据，缺省为 ``None``。
        headers: 需要透传给客户端的响应头（例如 401 的 ``WWW-Authenticate``）。
    """

    def __init__(
        self,
        code: ErrorCode,
        msg: str,
        status_code: int | None = None,
        data: object = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.code = code
        self.msg = msg
        self.status_code = (
            status_code if status_code is not None else default_http_status(code)
        )
        self.data = data
        self.headers = headers or None
        super().__init__(msg)
