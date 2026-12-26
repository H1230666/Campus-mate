"""登录与用户信息相关入参。"""

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.user_identity import USERNAME_PATTERN


class LoginRequest(BaseModel):
    """账号密码登录请求。"""

    username: str | None = Field(default=None, min_length=3, max_length=20)
    account: str | None = Field(default=None, min_length=3, max_length=20)
    password: str = Field(min_length=6, max_length=32)

    @field_validator("username", "account")
    @classmethod
    def validate_identifier(cls, value: str | None) -> str | None:
        if value is not None and not USERNAME_PATTERN.fullmatch(value):
            raise ValueError("登录账号格式不正确")
        return value

    @model_validator(mode="after")
    def require_one_identifier(self):
        if (self.username is None) == (self.account is None):
            raise ValueError("请填写 account 或 username 中的一项")
        return self


class WxLoginRequest(BaseModel):
    """微信登录：前端通过 wx.login 拿到 code。"""

    code: str = Field(
        min_length=1, max_length=64,
        description="微信小程序前端拿到的 code，用于换取 openid",
    )
