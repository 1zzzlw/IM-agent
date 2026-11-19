from datetime import datetime, timedelta, timezone
from typing import Annotated, Protocol

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field

# 中国标准时间固定为 UTC+8；不依赖操作系统安装时区数据库。
BEIJING = timezone(timedelta(hours=8), name="Asia/Shanghai")
TimePoint = Annotated[
    AwareDatetime, AfterValidator(lambda value: value.astimezone(BEIJING))
]
EntityId = Annotated[str, Field(min_length=1, max_length=36)]


class DomainModel(BaseModel):
    """拒绝未知字段、无时区时间及 NaN 等无效值。"""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
    )


class Scope(DomainModel):
    """数据始终属于某个用户下的某个人物，不能只按节点 ID 访问。"""

    user_id: str = Field(min_length=1, max_length=64)
    character_id: EntityId


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(BEIJING)
