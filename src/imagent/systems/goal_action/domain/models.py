from typing import Literal

from pydantic import Field

from imagent.contracts import DomainModel, EntityId, Scope, TimePoint


class Goal(DomainModel):
    goal_id: EntityId
    scope: Scope
    kind: Literal["goal", "commitment", "unfinished"] = "goal"
    description: str = Field(min_length=1)
    # 邀请和单方意愿不自动变成双方已经确认的承诺。
    status: Literal["proposed", "active", "paused", "completed", "cancelled"] = "proposed"
    priority: float = Field(default=0.5, ge=0, le=1)
    mutually_agreed: bool = False
    due_at: TimePoint | None = None
    source_event_id: EntityId | None = None
    source_thought_id: EntityId | None = None
    version: int = Field(default=0, ge=0)
    created_at: TimePoint
    updated_at: TimePoint


class ScheduledAction(DomainModel):
    action_id: EntityId
    scope: Scope
    conversation_id: EntityId | None = None
    goal_id: EntityId | None = None
    kind: Literal["reminder", "contact", "activity"]
    due_at: TimePoint
    status: Literal["scheduled", "running", "completed", "cancelled", "failed"] = "scheduled"
    preconditions: dict = Field(default_factory=dict)
    result: dict = Field(default_factory=dict)
    action_key: str = Field(min_length=1, max_length=160)
    created_at: TimePoint
    updated_at: TimePoint
