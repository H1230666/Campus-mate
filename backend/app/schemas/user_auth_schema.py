"""登录与用户信息相关入参。"""

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """账号密码登录请求。"""

    username: str = Field(min_length=3, max_length=20)
    password: str = Field(min_length=6, max_length=32)


class WxLoginRequest(BaseModel):
    """微信登录：前端通过 wx.login 拿到 code。"""

    code: str = Field(
        min_length=1, max_length=64,
        description="微信小程序前端拿到的 code，用于换取 openid",
    )
