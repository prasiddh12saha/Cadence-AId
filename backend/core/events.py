
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field, ConfigDict


class EventSource(str, Enum):
    CIW = "ciw"
    SIMULATION = "simulation"
    DRC = "drc"
    LVS = "lvs"
    SYSTEM = "system"


class EventSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    FATAL = "fatal"


class CadenceEvent(BaseModel):
    """Standard event format for all Cadence monitors."""

    model_config = ConfigDict(use_enum_values=True)

    event_id: str = Field(default_factory=lambda: str(uuid4()))

    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    source: EventSource
    severity: EventSeverity
    event_type: str

    message: str
    raw_message: str | None = None

    correlation_id: str | None = None

    metadata: dict[str, Any] = Field(default_factory=dict)
