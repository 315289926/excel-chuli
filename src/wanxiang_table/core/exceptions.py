from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


class WorkflowError(Exception):
    """工作流读写或校验失败。"""


class WorkflowValidationError(WorkflowError):
    """工作流结构无效。"""


@dataclass(slots=True)
class NodeExecutionError(WorkflowError):
    node_id: str
    message: str
    occurred_at: str = ""

    def __post_init__(self) -> None:
        if not self.occurred_at:
            self.occurred_at = datetime.now(timezone.utc).isoformat()
        WorkflowError.__init__(self, self.message)

    def to_dict(self) -> dict[str, str]:
        return {
            "node_id": self.node_id,
            "message": self.message,
            "time": self.occurred_at,
        }
