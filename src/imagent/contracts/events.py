from typing import Literal, Self

from pydantic import Field, model_validator

from .base import DomainModel, EntityId, Scope, TimePoint


class StimulusEvent(DomainModel):
    """跨系统的一次外部刺激。event_key 在同一人物范围内用于去重。"""

    event_id: EntityId
    scope: Scope
    conversation_id: EntityId | None = None
    message_id: EntityId | None = None
    kind: Literal["message", "environment", "due", "recalled", "action_result"]
    origin: Literal["user", "system", "virtual_event", "admin"]
    event_key: str = Field(min_length=1, max_length=160)
    payload: dict = Field(default_factory=dict)
    occurred_at: TimePoint
    created_at: TimePoint

    @model_validator(mode="after")
    def message_has_source(self) -> Self:
        if self.kind == "message" and (not self.message_id or not self.conversation_id):
            raise ValueError("消息刺激需要引用原消息和会话")
        return self
