from typing import Literal

from pydantic import Field

from imagent.contracts import DomainModel, EntityId, Scope, TimePoint


class Conversation(DomainModel):
    conversation_id: EntityId
    scope: Scope
    title: str = Field(default="", max_length=200)
    is_archived: bool = False
    created_at: TimePoint


class Message(DomainModel):
    """已实际发送的原话。草稿、内部分析不保存为历史消息。"""

    message_id: EntityId
    scope: Scope
    conversation_id: EntityId
    sender_actor_id: EntityId
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)
    parts: list[dict] = Field(default_factory=list)
    reply_to_message_id: EntityId | None = None
    created_at: TimePoint


class DialogueReply(DomainModel):
    """回复草稿；采用的记忆 ID 经宿主校验后才用于强化。"""

    answer: str = Field(min_length=1)
    used_memory_ids: list[EntityId] = Field(default_factory=list)
