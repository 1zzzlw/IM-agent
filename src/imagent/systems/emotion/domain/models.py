from pydantic import Field

from imagent.contracts import DomainModel, EntityId, Scope, TimePoint


class EmotionVector(DomainModel):
    """六维情感允许共存，不要求总和为 1；trust 表示即时信任感。"""

    joy: float = Field(default=0.1, ge=0, le=1)
    sadness: float = Field(default=0.1, ge=0, le=1)
    anger: float = Field(default=0.1, ge=0, le=1)
    fear: float = Field(default=0.1, ge=0, le=1)
    trust: float = Field(default=0.1, ge=0, le=1)
    curiosity: float = Field(default=0.1, ge=0, le=1)


class EmotionState(DomainModel):
    scope: Scope
    current: EmotionVector = Field(default_factory=EmotionVector)
    baseline: EmotionVector = Field(default_factory=EmotionVector)
    # 恢复计算的基准；读取快照不应反复覆盖这个时间。
    updated_at: TimePoint


class EmotionAppraisal(DomainModel):
    """事件引起的反应；冲击强度与人物原有心情分开。"""

    scope: Scope
    observation_id: EntityId
    emotional_impact: float = Field(ge=0, le=1)
    reaction: EmotionVector
    reason: str = ""
