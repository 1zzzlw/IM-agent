"""系统共用的小型数据契约，不依赖服务宿主或数据库驱动。"""

from .base import BEIJING, Clock, DomainModel, EntityId, Scope, SystemClock, TimePoint
from .errors import DependencyUnavailable
from .events import StimulusEvent

__all__ = [
    "BEIJING", "Clock", "DomainModel", "EntityId", "Scope", "SystemClock",
    "TimePoint", "DependencyUnavailable", "StimulusEvent",
]
