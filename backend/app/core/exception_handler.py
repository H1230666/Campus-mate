"""全局异常处理器注册（issue #31）。

把业务异常、参数校验异常、HTTP 异常与未捕获异常统一转换为
``{"code", "msg", "data"}`` 结构；未捕获异常记录日志后返回 500，
避免直接回显调试堆栈。任何分支都不允许把 Python 堆栈写进响应体。
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import BusinessException, ErrorCode

logger = logging.getLogger(__name__)

#: HTTP 状态码 → 业务错误码，保证前端拿到的 code 含义稳定
_HTTP_STATUS_TO_CODE: dict[int, ErrorCode] = {
    400: ErrorCode.BAD_REQUEST,
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    422: ErrorCode.PARAM_VALIDATE_ERROR,
}


def _error_body(code: int, msg: str, data: object = None) -> dict:
    return {"code": code, "msg": msg, "data": data}


def _sanitize_validation_errors(errors: list[dict]) -> list[dict]:
    """清洗 Pydantic 校验错误：剔除不可序列化的异常对象，ctx 一律转字符串。"""
    cleaned: list[dict] = []
    for err in errors:
        item: dict = {
            "loc": list(err.get("loc", [])),
            "msg": err.get("msg", ""),
            "type": err.get("type", ""),
        }
        ctx = err.get("ctx")
        if ctx:
            item["ctx"] = {key: str(value) for key, value in ctx.items()}
        cleaned.append(item)
    return cleaned


def _validation_message(errors: list[dict]) -> str:
    """把第一条字段级错误拼进提示，前端可直接 toast，不必再解析 data。"""
    if not errors:
        return "参数校验失败"
    first = errors[0]
    field = ".".join(str(part) for part in first.get("loc", []) if part != "body")
    detail = str(first.get("msg", "")).strip()
    if field and detail:
        return f"参数校验失败：{field} {detail}"
    return "参数校验失败"


def register_exception_handler(app: FastAPI) -> None:
    """在应用上注册四类全局异常处理器。"""

    @app.exception_handler(BusinessException)
    async def _business_exception_handler(
        _: Request, exc: BusinessException
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(exc.code.value, exc.msg, exc.data),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_exception_handler(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = _sanitize_validation_errors(exc.errors())
        return JSONResponse(
            status_code=422,
            content=_error_body(
                ErrorCode.PARAM_VALIDATE_ERROR.value,
                _validation_message(errors),
                errors,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(
        _: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = _HTTP_STATUS_TO_CODE.get(exc.status_code)
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(
                code.value if code is not None else exc.status_code,
                str(exc.detail),
            ),
        )

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(
        _: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("未捕获的服务器异常: %s", exc)
        return JSONResponse(
            status_code=500,
            content=_error_body(ErrorCode.INTERNAL_ERROR.value, "服务器内部异常"),
        )
