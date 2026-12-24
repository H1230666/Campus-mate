"""登录与用户信息相关入参。"""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    """账号密码登录请求。"""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=20, pattern=r"^[A-Za-z0-9_]+$")
    password: str = Field(min_length=6, max_length=32)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if value != value.strip():
            raise ValueError("密码首尾不能包含空格")
        return value


class WxLoginRequest(BaseModel):
    """微信登录：前端通过 wx.login 拿到 code。"""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(
        min_length=1, max_length=64, pattern=r"^\S+$",
        description="微信小程序前端拿到的 code，用于换取 openid",
    )
