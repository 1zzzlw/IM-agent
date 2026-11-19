from typing import Literal

from pydantic import Field

from imagent.contracts import DomainModel, EntityId, Scope, TimePoint


class Actor(DomainModel):
    """用户空间中的参与者；人物、用户和虚构对象均有明确身份。"""

    actor_id: EntityId
    user_id: str = Field(min_length=1, max_length=64)
    kind: Literal["user", "character", "virtual"]
    display_name: str = Field(min_length=1, max_length=100)


class Character(DomainModel):
    scope: Scope
    status: Literal["active", "archived"] = "active"
    state_version: int = Field(default=0, ge=0)


class IdentityProfile(DomainModel):
    """稳定设定，与当前活动和情绪分开。内容后续随实际用例细化。"""

    scope: Scope
    background: dict = Field(default_factory=dict)
    personality: dict = Field(default_factory=dict)
    values: dict = Field(default_factory=dict)
    preferences: dict = Field(default_factory=dict)
    expression: dict = Field(default_factory=dict)
    version: int = Field(default=0, ge=0)
    updated_at: TimePoint
