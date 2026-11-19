from typing import Literal, Self

from pydantic import Field, model_validator

from imagent.contracts import DomainModel, EntityId, Scope, TimePoint


class Observation(DomainModel):
    """人物实际获知的内容；不是把完整历史默认当成人物已知内容。"""

    observation_id: EntityId
    scope: Scope
    event_id: EntityId
    method: Literal["direct", "reported", "initial_seed"]
    perceived: dict = Field(default_factory=dict)
    obtained_at: TimePoint
    memory_processed_at: TimePoint | None = None


class MemoryNode(DomainModel):
    """长期记忆的聚合视图；来源、证据、普通关联在 MySQL 分表存储。"""

    node_id: EntityId
    scope: Scope
    conversation_id: EntityId | None = None
    type: Literal["event", "thought", "chat"] = "event"
    description: str = Field(min_length=1)
    subject: str = Field(default="", max_length=200)
    predicate: str = Field(default="", max_length=200)
    object_text: str = ""
    importance: float = Field(default=5, ge=1, le=10)
    # 证据可信程度，与记得多清楚、向量相似度分别表达。
    confidence: float = Field(default=1, ge=0, le=1)
    epistemic_type: Literal["observed", "reported", "inferred"] = "reported"
    context: str = ""
    keywords: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    category: str = Field(default="", max_length=100)
    depth: int = Field(default=0, ge=0)
    source_observation_ids: list[EntityId] = Field(default_factory=list)
    evidence_ids: list[EntityId] = Field(default_factory=list)
    links: list[EntityId] = Field(default_factory=list)
    validity: Literal["active", "superseded"] = "active"
    supersedes_id: EntityId | None = None
    valid_from: TimePoint | None = None
    valid_until: TimePoint | None = None
    content_version: int = Field(default=1, ge=1)
    created_at: TimePoint
    updated_at: TimePoint

    @model_validator(mode="after")
    def validate_references(self) -> Self:
        if self.node_id in self.evidence_ids or self.node_id in self.links:
            raise ValueError("记忆不能引用自身作为证据或关联")
        if self.supersedes_id == self.node_id:
            raise ValueError("记忆不能替代自身")
        if self.valid_from and self.valid_until and self.valid_until <= self.valid_from:
            raise ValueError("valid_until 必须晚于 valid_from")
        if self.type == "thought" and len(set(self.evidence_ids)) < 2:
            raise ValueError("反思认识至少需要两条不同证据")
        if self.type != "thought" and self.evidence_ids:
            raise ValueError("只有 thought 使用反思证据，普通关联使用 links")
        return self


class RetentionState(DomainModel):
    """可选保留引擎的数据；不改写记忆正文，不决定事实是否有效。"""

    memory_id: EntityId
    scope: Scope
    initial_strength: float = Field(ge=0, le=1)
    strength_after_recall: float = Field(ge=0, le=1)
    stability_days: float = Field(default=30, gt=0)
    anchor_at: TimePoint
    recall_count: int = Field(default=0, ge=0)
    last_recalled_at: TimePoint | None = None
    algorithm_version: str = "ebbinghaus-v1"


class WorkingMemory(DomainModel):
    """短期结构化检查点；最近聊天原话仍从 message 按窗口读取。"""

    scope: Scope
    conversation_id: EntityId
    topics: list[str] = Field(default_factory=list)
    open_items: list[str] = Field(default_factory=list)
    through_message_id: EntityId | None = None
    version: int = Field(default=0, ge=0)
    updated_at: TimePoint


class RecallItem(DomainModel):
    """本轮回忆视图，两个维度不合并成一个分数；当前强度不回写正文。"""

    memory: MemoryNode
    similarity: float = Field(ge=-1, le=1)
    current_strength: float | None = Field(default=None, ge=0, le=1)
