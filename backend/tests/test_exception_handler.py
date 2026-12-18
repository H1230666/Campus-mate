"""全局异常处理器统一错误响应测试。"""

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.exceptions import BusinessException, ErrorCode
from app.main import app


@app.get("/_test/business-error")
def _raise_business_error() -> None:
    raise BusinessException(ErrorCode.BAD_REQUEST, "业务失败提示")


@app.get("/_test/business-error-with-data")
def _raise_business_error_with_data() -> None:
    raise BusinessException(
        ErrorCode.ILLEGAL_TRANSITION,
        "已结束的邀约不能重新开启",
        data={"from": "finished", "to": "recruiting"},
    )


@app.get("/_test/auth-challenge")
def _raise_auth_challenge() -> None:
    raise HTTPException(
        status_code=401,
        detail="未携带 token",
        headers={"WWW-Authenticate": "Bearer"},
    )


@app.get("/_test/unhandled-error")
def _raise_unhandled_error() -> None:
    raise RuntimeError("boom-secret")


client = TestClient(app, raise_server_exceptions=False)


def test_business_exception_returns_unified_body():
    resp = client.get("/_test/business-error")
    assert resp.status_code == 400
    body = resp.json()
    assert body["code"] == ErrorCode.BAD_REQUEST.value
    assert body["msg"] == "业务失败提示"
    assert body["data"] is None


def test_business_exception_keeps_data_payload():
    resp = client.get("/_test/business-error-with-data")
    assert resp.status_code == 409
    body = resp.json()
    assert body["code"] == ErrorCode.ILLEGAL_TRANSITION.value
    assert body["data"] == {"from": "finished", "to": "recruiting"}


def test_missing_invitation_returns_unified_body():
    resp = client.get("/api/invitations/99999")
    assert resp.status_code == 404
    body = resp.json()
    assert body["code"] == ErrorCode.INVITATION_NOT_FOUND.value
    assert body["msg"] == "邀约不存在"
    assert body["data"] is None


def test_http_exception_keeps_auth_challenge_header():
    """401 必须保留 WWW-Authenticate，客户端才知道改用 Bearer 认证。"""
    resp = client.get("/_test/auth-challenge")
    assert resp.status_code == 401
    assert resp.headers.get("www-authenticate") == "Bearer"
    assert resp.json()["msg"] == "未携带 token"


def test_method_not_allowed_keeps_allow_header():
    """405 必须保留 Allow，业务方才能提示可用的请求方法。"""
    resp = client.post("/health")
    assert resp.status_code == 405
    assert "GET" in resp.headers.get("allow", "")
    body = resp.json()
    assert body["code"] == 405
    assert body["msg"]


def test_validation_error_returns_unified_body():
    resp = client.post("/api/invitations", json={}, headers={"X-User-Id": "9001"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == ErrorCode.PARAM_VALIDATE_ERROR.value
    assert body["msg"] == "参数校验失败"
    assert isinstance(body["data"], list)
    assert body["data"]
    assert body["data"][0]["loc"]


def test_unhandled_exception_returns_500_without_leak():
    resp = client.get("/_test/unhandled-error")
    assert resp.status_code == 500
    body = resp.json()
    assert body["code"] == ErrorCode.INTERNAL_ERROR.value
    assert body["msg"] == "服务器内部异常"
    assert "boom-secret" not in resp.text
