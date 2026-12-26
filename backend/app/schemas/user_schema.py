"""用户模块 Pydantic 模型。"""

import re
from datetime import datetime

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from app.core.user_identity import PHONE_PATTERN, USERNAME_PATTERN, is_student_id


class UserCreate(BaseModel):
    """用户注册入参：长度与格式统一在此校验，避免脏数据入库。

    password 只在本次请求内用于加密，落库一律写 `User.password_hash`，
    任何位置（日志、响应、数据库）都不出现明文密码。
    """

    model_config = ConfigDict(extra="forbid")

    # 兼容显式指定用户名的客户端；未提供时服务层生成不含身份信息的内部别名。
    username: str | None = Field(default=None, min_length=3, max_length=20)
    student_id: str = Field(min_length=8, max_length=20, description="学号字符串")
    password: str = Field(min_length=6, max_length=32, description="密码，6-32 个字符，首尾不能有空格")
    nickname: str = Field(min_length=1, max_length=32, description="昵称")
    phone: str = Field(min_length=11, max_length=11, description="绑定手机号字符串")
    avatar: str | None = Field(default=None, max_length=255, description="头像链接")

    @field_validator("username")
    @classmethod
    def check_username(cls, v: str | None) -> str | None:
        if v is not None and not USERNAME_PATTERN.fullmatch(v):
            raise ValueError("用户名只能包含字母、数字和下划线")
        return v

    @field_validator("student_id")
    @classmethod
    def check_student_id(cls, value: str) -> str:
        if not is_student_id(value):
            raise ValueError("学号须为8至20位数字，且不能与手机号格式相同")
        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        if v != v.strip():
            raise ValueError("密码首尾不能包含空格")
        return v

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str) -> str:
        if not PHONE_PATTERN.fullmatch(v):
            raise ValueError("手机号格式不正确，应为 11 位且以 1 开头")
        return v

    @field_validator("nickname")
    @classmethod
    def check_nickname(cls, v: str) -> str:
        if not re.fullmatch(r"[一-鿿a-zA-Z0-9_-]{1,32}", v):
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

    @model_validator(mode="before")
    @classmethod
    def reject_student_id_change(cls, value):
        # 显式拒绝学号写入，而不是静默丢弃后返回修改成功。
        if isinstance(value, dict) and "student_id" in value:
            raise ValueError("学号绑定后不能通过资料编辑修改")
        return value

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
    student_id: str | None = None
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

    @computed_field
    @property
    def phone_masked(self) -> str | None:
        """个人中心使用脱敏值，旧账号缺少手机号时返回空。"""
        if not self.phone:
            return None
        if not PHONE_PATTERN.fullmatch(self.phone):
            return "****"
        return self.phone[:3] + "****" + self.phone[-4:]

    @computed_field
    @property
    def identity_bound(self) -> bool:
        """表示两个标识已绑定，仅代表登记状态。"""
        return bool(self.student_id and self.phone)

    def masked_dump(self) -> dict:
        """本人资料接口的出参：移除完整手机号，只保留 phone_masked。

        注册/登录响应仍按 UserResponse 原样返回（用户刚提交自己的号码），
        但个人中心这类会被反复读取、可写入缓存的接口不应带完整号码。
        """
        data = self.model_dump()
        data.pop("phone", None)
        return data
