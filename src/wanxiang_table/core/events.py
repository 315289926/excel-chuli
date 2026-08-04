from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class RunStatus(str, Enum):
    READY = "READY"
    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    DISABLED = "DISABLED"
    STOPPED = "STOPPED"


class EventType(str, Enum):
    NODE_STARTED = "node_started"
    NODE_FINISHED = "node_finished"
    NODE_ERROR = "node_error"
    RUN_STOPPED = "run_stopped"


@dataclass(frozen=True, slots=True)
class ExecutionEvent:
    type: EventType
    node_id: str
    message: str
    progress_percent: int = 0
