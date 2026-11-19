from pydantic import Field

from imagent.contracts import DomainModel, EntityId, Scope, TimePoint


class CharacterState(DomainModel):
    """人物当前处境；环境属于人物，不能直接复制用户的处境。"""

    scope: Scope
    energy: float = Field(default=0.7, ge=0, le=1)
    busyness: float = Field(default=0.1, ge=0, le=1)
    activity: str = Field(default="休息", max_length=200)
    attention_focus: str = Field(default="当前对话", max_length=200)
    environment: dict = Field(default_factory=dict)
    current_intent: str = Field(default="自然交流", max_length=500)
    updated_at: TimePoint


class AttentionAppraisal(DomainModel):
    """本次获知内容的注意力评价，供记忆形成使用，不是记忆节点字段。"""

    scope: Scope
    observation_id: EntityId
    attention: float = Field(ge=0, le=1)
    reason: str = ""
