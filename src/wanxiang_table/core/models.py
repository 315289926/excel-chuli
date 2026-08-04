from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class Position:
    x: float = 0.0
    y: float = 0.0

    def to_dict(self) -> dict[str, float]:
        return {"x": self.x, "y": self.y}


@dataclass(slots=True)
class NodeSpec:
    id: str
    type: str
    position: Position = field(default_factory=Position)
    config: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "position": self.position.to_dict(),
            "config": self.config,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "NodeSpec":
        position = value.get("position", {})
        return cls(
            id=str(value["id"]),
            type=str(value["type"]),
            position=Position(float(position.get("x", 0)), float(position.get("y", 0))),
            config=dict(value.get("config", {})),
        )


@dataclass(slots=True)
class EdgeSpec:
    id: str
    source: str
    target: str
    source_port: str = "out"
    target_port: str = "in"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": {"node_id": self.source, "port": self.source_port},
            "target": {"node_id": self.target, "port": self.target_port},
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "EdgeSpec":
        source = value["source"]
        target = value["target"]
        return cls(
            id=str(value["id"]),
            source=str(source["node_id"]),
            target=str(target["node_id"]),
            source_port=str(source.get("port", "out")),
            target_port=str(target.get("port", "in")),
        )

