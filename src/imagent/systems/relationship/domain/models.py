from pydantic import Field, model_validator

from imagent.contracts import DomainModel, EntityId, Scope, TimePoint


class Relationship(DomainModel):
    """与指定参与者的长期关系；trust_level 不等于情感系统的即时信任。"""

    scope: Scope
    target_actor_id: EntityId
    label: str = Field(default="", max_length=100)
    familiarity: float = Field(default=0, ge=0, le=1)
    trust_level: float = Field(default=0, ge=0, le=1)
    closeness: float = Field(default=0, ge=0, le=1)
    boundaries: dict = Field(default_factory=dict)
    understanding: dict = Field(default_factory=dict)
    source_thought_id: EntityId | None = None
    version: int = Field(default=0, ge=0)
    updated_at: TimePoint

    @model_validator(mode="after")
    def reject_self(self):
        if self.target_actor_id == self.scope.character_id:
            raise ValueError("关系对象不能是人物自身")
        return self
