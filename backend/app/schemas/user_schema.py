"""用户模块 Pydantic 模型。"""

import re
from datetime import datetime

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")
PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")


class UserCreate(BaseModel):
    """用户注册入参：长度与格式统一在此校验，避免脏数据入库。

    password 只在本次请求内用于加密，落库一律写 `User.password_hash`，
    任何位置（日志、响应、数据库）都不出现明文密码。
    """

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=20, description="用户名，3-20 个字符，仅字母/数字/下划线")
    password: str = Field(min_length=6, max_length=32, description="密码，6-32 个字符，首尾不能有空格")
    nickname: str | None = Field(default=None, max_length=32, description="昵称")
    phone: str | None = Field(default=None, description="手机号，11 位，1 开头")
    avatar: str | None = Field(default=None, max_length=255, description="头像链接")

    @field_validator("username")
    @classmethod
    def check_username(cls, v: str) -> str:
        if not USERNAME_PATTERN.fullmatch(v):
            raise ValueError("用户名只能包含字母、数字和下划线")
        return v

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        if v != v.strip():
            raise ValueError("密码首尾不能包含空格")
        return v

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if not PHONE_PATTERN.fullmatch(v):
            raise ValueError("手机号格式不正确，应为 11 位且以 1 开头")
        return v

    @field_validator("nickname")
    @classmethod
    def check_nickname(cls, v: str | None) -> str | None:
        if v is not None and not re.fullmatch(r"[一-鿿a-zA-Z0-9_-]{1,32}", v):
            raise ValueError("昵称限1至32个汉字、字母、数字、下划线或短横线")
        return v

    @field_validator("avatar")
    @classmethod
    def validate_image_url(cls, value: str | None) -> str | None:
        if value and not re.fullmatch(r"https://[A-Za-z0-9.-]+/[^\s<>]+", value):
            raise ValueError("请填写 HTTPS 图片链接")
        return value or None


class UserUpdate(BaseModel):
    """用户自助修改入参：只允许改资料字段。

    管理态字段（is_active 等）不在此暴露，避免普通用户自行解封/停用账号。
    """

    # 完善资料页提交数组，数据库按逗号分隔保存。输入不得覆盖账号状态。
    interest_tags: list[str] | None = Field(default=None, max_length=5, exclude=True)

    @field_validator("interest_tags")
    @classmethod
    def validate_tags(cls, tags: list[str] | None) -> list[str]:
        if tags is None or len(",".join(tags)) > 128:
            raise ValueError("兴趣标签格式或长度不正确")
        if any(not tag.strip() or "," in tag or "，" in tag for tag in tags):
            raise ValueError("每项须为有效的单个标签")
        return [tag.strip() for tag in tags]

    nickname: str | None = Field(default=None, max_length=32, description="昵称")
    phone: str | None = Field(default=None, description="手机号，11 位，1 开头")
    avatar: str | None = Field(default=None, max_length=255, description="头像链接")

    @field_validator("nickname")
    @classmethod
    def validate_display_name(cls, value: str | None) -> str:
        if not value or not re.fullmatch(r"[一-鿿a-zA-Z0-9_-]{1,32}", value):
            raise ValueError("昵称限1至32个汉字、字母、数字、下划线或短横线")
        return value

    @field_validator("avatar")
    @classmethod
    def validate_image_url(cls, value: str | None) -> str | None:
        if value and not re.fullmatch(r"https://[A-Za-z0-9.-]+/[^\s<>]+", value):
            raise ValueError("请填写 HTTPS 图片链接")
        return value or None

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if not PHONE_PATTERN.fullmatch(v):
            raise ValueError("手机号格式不正确，应为 11 位且以 1 开头")
        return v


class ProfileUpdateRequest(UserUpdate):
    """HTTP 边界拒绝未知字段，内部 UserUpdate 仍按白名单提取资料。"""

    model_config = ConfigDict(extra="forbid")


class AdminUserUpdate(UserUpdate):
    """管理员修改用户入参：在自助字段基础上追加管理态字段。"""

    is_active: bool | None = Field(default=None, description="是否启用，仅管理员可改")


class UserResponse(BaseModel):
    """用户信息出参：字段与 `models.user.User` 的列一一对应，可直接由 ORM 对象转换。"""

    id: int
    username: str
    nickname: str | None
    phone: str | None
    avatar: str | None
    create_time: datetime
    update_time: datetime

    model_config = {"from_attributes": True}

    interest_tags: list[str] = Field(default_factory=list, validation_alias=AliasChoices("interest_tag", "interest_tags"))

    @field_validator("interest_tags", mode="before")
    @classmethod
    def read_tags(cls, value):
        """将数据库的标签字符串转换为小程序所需的数组。"""
        if isinstance(value, str):
            return [item for item in value.split(",") if item]
        return value or []
