from pydantic import Field, field_validator

from imagent.contracts import DomainModel, EntityId, Scope


class InsightDraft(DomainModel):
    """认知输出的候选认识，由记忆系统校验证据后保存为 thought。"""

    description: str = Field(min_length=1)
    evidence_ids: list[EntityId] = Field(min_length=2)
    confidence: float = Field(ge=0, le=1)

    @field_validator("evidence_ids")
    @classmethod
    def distinct_evidence(cls, value: list[str]) -> list[str]:
        if len(set(value)) < 2:
            raise ValueError("至少需要两条不同证据")
        return value


class ReflectionResult(DomainModel):
    scope: Scope
    insights: list[InsightDraft] = Field(default_factory=list)
