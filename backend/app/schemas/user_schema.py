"""用户模块 Pydantic 模型。"""

import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator, model_validator

from app.services.sanitize import mask_phone

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")
PHONE_PATTERN = re.compile(r"^1[3-9]\d{9}$")
TAG_SPLIT = re.compile(r"[,，;；]")
TAG_LIMIT = 5
TAG_MAX_LENGTH = 12


def split_tags(raw: str | None) -> list[str]:
    """把 `interest_tag` 列（逗号分隔）还原成标签列表。"""

    if not raw:
        return []
    return [t.strip() for t in TAG_SPLIT.split(raw) if t.strip()]


class UserCreate(BaseModel):
    """用户注册入参：长度与格式统一在此校验，避免脏数据入库。

    password 只在本次请求内用于加密，落库一律写 `User.password_hash`，
    任何位置（日志、响应、数据库）都不出现明文密码。
    """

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
        if v is not None and v.strip() == "":
            raise ValueError("昵称不能为空白字符串")
        return v


class UserUpdate(BaseModel):
    """用户自助修改入参：只允许改资料字段。

    管理态字段（is_active 等）不在此暴露，避免普通用户自行解封/停用账号。
    """

    nickname: str | None = Field(default=None, max_length=32, description="昵称")
    phone: str | None = Field(default=None, description="手机号，11 位，1 开头")
    avatar: str | None = Field(default=None, max_length=255, description="头像链接")
    interest_tags: list[str] | None = Field(
        default=None, description="兴趣标签，最多 5 个，单个不超过 12 个字符"
    )

    @field_validator("nickname")
    @classmethod
    def validate_display_name(cls, value: str | None) -> str:
        if not value or not re.fullmatch(r"[一-鿿a-zA-Z0-9_-]{1,32}", value):
            raise ValueError("昵称限1至32个汉字、字母、数字、下划线或短横线")
        return value

    @field_validator("interest_tags")
    @classmethod
    def validate_tags(cls, value: list[str] | None) -> list[str] | None:
        """去空白、去重后再判断上限，避免前端传重复项绕过数量限制。"""

        if value is None:
            return None
        tags: list[str] = []
        for raw in value:
            tag = str(raw).strip()
            if not tag:
                continue
            if len(tag) > TAG_MAX_LENGTH:
                raise ValueError(f"单个兴趣标签不超过 {TAG_MAX_LENGTH} 个字符")
            if tag not in tags:
                tags.append(tag)
        if len(tags) > TAG_LIMIT:
            raise ValueError(f"兴趣标签最多 {TAG_LIMIT} 个")
        return tags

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


class AdminUserUpdate(UserUpdate):
    """管理员修改用户入参：在自助字段基础上追加管理态字段。"""

    is_active: bool | None = Field(default=None, description="是否启用，仅管理员可改")


class UserResponse(BaseModel):
    """用户信息出参：字段与 `models.user.User` 的列一一对应，可直接由 ORM 对象转换。

    额外补三个派生字段供个人中心使用：
    - `interest_tags`：把 `interest_tag` 列拆成列表；
    - `masked_phone`：`138****1234`，页面只允许展示它；
    - `student_id`：学号绑定完成后（#125）才存在，未绑定时为 None。
    """

    id: int
    username: str
    nickname: str | None
    phone: str | None
    avatar: str | None
    create_time: datetime
    update_time: datetime
    interest_tags: list[str] = Field(default_factory=list)
    masked_phone: str | None = None
    student_id: str | None = None

    model_config = {"from_attributes": True}

    @model_validator(mode="before")
    @classmethod
    def fill_derived_fields(cls, data):
        """兼容 ORM 对象与字典两种入参，并容忍尚未存在的 `student_id` 列。"""

        if isinstance(data, dict):
            raw = data.get("interest_tag")
            tags = data.get("interest_tags")
            if tags is None:
                tags = split_tags(raw)
            phone = data.get("phone")
            merged = dict(data)
            merged["interest_tags"] = tags
            if not merged.get("masked_phone"):
                merged["masked_phone"] = mask_phone(phone)
            merged.setdefault("student_id", None)
            return merged

        return {
            "id": getattr(data, "id", None),
            "username": getattr(data, "username", None),
            "nickname": getattr(data, "nickname", None),
            "phone": getattr(data, "phone", None),
            "avatar": getattr(data, "avatar", None),
            "create_time": getattr(data, "create_time", None),
            "update_time": getattr(data, "update_time", None),
            "interest_tags": split_tags(getattr(data, "interest_tag", None)),
            "masked_phone": mask_phone(getattr(data, "phone", None)),
            "student_id": getattr(data, "student_id", None),
        }
